from datetime import date, datetime
from zoneinfo import ZoneInfo

from ..models import Configuracao


FORTALEZA_TZ = ZoneInfo('America/Fortaleza')
NATAL_THEME_KEYS = (
    'STORE_NATAL_MODE',
    'STORE_NATAL_START',
    'STORE_NATAL_END',
)
VALID_MODES = {'auto', 'on', 'off'}
PREVIEW_COOKIE_NAME = 'fp_preview_theme'
PREVIEW_THEME_VALUE = 'natal'
DEFAULT_NATAL_START = '2026-12-22'
DEFAULT_NATAL_END = '2026-12-31'


def _parse_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(str(value).strip())
    except (TypeError, ValueError):
        return None


def _today_in_fortaleza(now=None):
    moment = now or datetime.now(FORTALEZA_TZ)
    if moment.tzinfo is not None:
        moment = moment.astimezone(FORTALEZA_TZ)
    return moment.date()


def _format_date(value):
    return value.isoformat() if value else None


def _end_label(value):
    if not value:
        return None
    months = (
        'janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho',
        'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro',
    )
    return f'{value.day} de {months[value.month - 1]}'


def resolve_christmas_theme(values, now=None, preview=False):
    mode = str(values.get('STORE_NATAL_MODE') or '').strip().lower()
    start = _parse_date(values.get('STORE_NATAL_START'))
    end = _parse_date(values.get('STORE_NATAL_END'))

    base = {
        'active': False,
        'preview': False,
        'mode': mode if mode in VALID_MODES else 'off',
        'start': _format_date(start),
        'end': _format_date(end),
        'end_label': _end_label(end),
        'reason': 'not_configured',
    }

    if preview:
        return dict(
            base,
            active=True,
            preview=True,
            start=base['start'] or DEFAULT_NATAL_START,
            end=base['end'] or DEFAULT_NATAL_END,
            end_label=base['end_label'] or _end_label(_parse_date(DEFAULT_NATAL_END)),
            reason='preview',
        )

    if not mode:
        return base
    if mode not in VALID_MODES:
        return dict(base, reason='invalid_mode')
    if mode == 'on':
        return dict(base, active=True, reason='forced_on')
    if mode == 'off':
        return dict(base, reason='forced_off')
    if not start or not end or start > end:
        return dict(base, reason='invalid_dates')

    today = _today_in_fortaleza(now)
    active = start <= today <= end
    return dict(base, active=active, reason='scheduled_active' if active else 'scheduled_inactive')


def get_christmas_theme_state(now=None, preview=False):
    rows = Configuracao.query.filter(Configuracao.chave.in_(NATAL_THEME_KEYS)).all()
    values = {row.chave: row.valor for row in rows}
    return resolve_christmas_theme(values, now=now, preview=preview)


def safe_get_christmas_theme_state(now=None, preview=False):
    try:
        return get_christmas_theme_state(now=now, preview=preview)
    except Exception as error:
        print(f'Erro ao resolver tema Natal GTA VI da loja: {error}')
        return resolve_christmas_theme({}, preview=preview)


def validate_christmas_theme_payload(values):
    mode = str(values.get('STORE_NATAL_MODE') or '').strip().lower()
    if mode not in VALID_MODES:
        return 'Modo do tema Natal GTA VI inválido.'

    # Desligar em 1 clique sempre funciona, mesmo se datas ainda não foram preenchidas
    if mode == 'off' and not (values.get('STORE_NATAL_START') or values.get('STORE_NATAL_END')):
        return None

    if not all(key in values for key in NATAL_THEME_KEYS):
        return 'Informe modo, data inicial e data final do tema Natal GTA VI.'

    start = _parse_date(values.get('STORE_NATAL_START'))
    end = _parse_date(values.get('STORE_NATAL_END'))
    if not start or not end:
        return 'Use datas válidas no formato AAAA-MM-DD.'
    if start > end:
        return 'A data inicial não pode ser posterior à data final.'
    return None
