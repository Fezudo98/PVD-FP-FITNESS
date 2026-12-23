"""Fonte única de verdade para regras e cálculo de parcelamento da loja.

Consulta as opções reais da conta Mercado Pago (sem inventar taxa nem número de
parcelas), faz cache em memória para evitar chamadas redundantes e aplica uma
regra de exibição consistente em todo o site:
- Cards, destaque da página de produto, relacionados e resumo do carrinho exibem
  a maior parcela SEM juros disponível para aquele valor (ou, se a conta não
  oferecer sem juros, a maior parcela elegível declarando explicitamente
  "com juros").
- A página do produto exibe também a tabela completa de parcelas com valor de
  cada parcela, indicador "sem juros" / "com juros" e total de cada opção.
- Letreiro, faixa de benefícios e banners usam exatamente o mesmo texto gerado
  por esta política central.
"""

import os
import time
import requests

from ..models import Configuracao


POLICY_CACHE_TTL_SECONDS = 1800  # 30 minutos
AMOUNT_CACHE_TTL_SECONDS = 900   # 15 minutos
REFERENCE_AMOUNT_FOR_POLICY = 1000.0
DEFAULT_MIN_INSTALLMENT_VALUE = 5.0

_policy_cache = {'expires_at': 0.0, 'data': None}
_amount_cache = {}


def _get_mp_access_token():
    config_mp = Configuracao.query.filter_by(chave='MERCADOPAGO_ACCESS_TOKEN').first()
    if config_mp and config_mp.valor:
        return config_mp.valor.strip()
    return (os.environ.get('MERCADOPAGO_ACCESS_TOKEN') or '').strip()


def _format_brl(value):
    formatted = f'{float(value or 0):,.2f}'
    return formatted.replace(',', 'X').replace('.', ',').replace('X', '.')


def _fetch_mp_payer_costs(amount, mp_access_token):
    resp = requests.get(
        'https://api.mercadopago.com/v1/payment_methods/installments',
        params={
            'access_token': mp_access_token,
            'amount': round(float(amount), 2),
            'payment_method_id': 'master',
            'locale': 'pt-BR',
        },
        timeout=8,
    )
    if not resp.ok:
        return []
    data = resp.json()
    return data[0].get('payer_costs', []) if data else []


def normalize_payer_costs(payer_costs):
    opcoes = []
    for pc in payer_costs or []:
        parcelas = int(pc.get('installments') or 0)
        if parcelas <= 0:
            continue
        valor_parcela = round(float(pc.get('installment_amount') or 0), 2)
        total = round(float(pc.get('total_amount') or 0), 2)
        sem_juros = float(pc.get('installment_rate') or 0) == 0
        min_allowed = pc.get('min_allowed_amount')
        max_allowed = pc.get('max_allowed_amount')
        opcoes.append({
            'parcelas': parcelas,
            'valor_parcela': valor_parcela,
            'total': total,
            'sem_juros': sem_juros,
            'min_allowed_amount': float(min_allowed) if min_allowed is not None else None,
            'max_allowed_amount': float(max_allowed) if max_allowed is not None else None,
        })
    opcoes.sort(key=lambda item: item['parcelas'])
    return opcoes


def select_highlight_option(opcoes):
    """Regra única de destaque: prefere a maior parcela SEM juros (> 1x).
    Se não houver sem juros acima de 1x, escolhe a maior parcela disponível
    (mantendo sem_juros=False para sempre exibir 'com juros')."""
    if not opcoes:
        return None
    sem_juros_parcelado = [o for o in opcoes if o.get('sem_juros') and o.get('parcelas', 0) > 1]
    if sem_juros_parcelado:
        return sem_juros_parcelado[-1]
    if len(opcoes) > 1:
        return opcoes[-1]
    return opcoes[0]


def format_installment_summary(option):
    if not option:
        return None
    parcelas = int(option['parcelas'])
    valor_parcela = round(float(option['valor_parcela']), 2)
    total = round(float(option['total']), 2)
    sem_juros = bool(option['sem_juros'])
    juros_label = 'sem juros' if sem_juros else 'com juros'
    valor_fmt = _format_brl(valor_parcela)

    if parcelas <= 1:
        texto_card = f'1x de R$ {valor_fmt} à vista'
        texto_produto = f'ou 1x de R$ {valor_fmt} à vista no cartão'
    else:
        texto_card = f'{parcelas}x de R$ {valor_fmt} {juros_label}'
        texto_produto = f'ou até {parcelas}x de R$ {valor_fmt} {juros_label} no cartão'

    return {
        'parcelas': parcelas,
        'valor_parcela': valor_parcela,
        'total': total,
        'sem_juros': sem_juros,
        'juros_label': juros_label,
        'texto_card': texto_card,
        'texto_produto': texto_produto,
    }


def build_policy_from_options(opcoes, reference_amount=REFERENCE_AMOUNT_FOR_POLICY):
    if not opcoes:
        return {
            'available': False,
            'max_sem_juros': 0,
            'max_parcelas': 0,
            'parcela_minima': DEFAULT_MIN_INSTALLMENT_VALUE,
            'texto_banner': 'Pagamento facilitado no PIX ou cartão',
            'texto_beneficio': 'Pagamento facilitado',
            'subtexto_beneficio': 'PIX ou cartão de crédito',
            'tabela': [],
        }

    sem_juros_opts = [o for o in opcoes if o.get('sem_juros')]
    max_sem_juros = sem_juros_opts[-1]['parcelas'] if sem_juros_opts else 1
    max_parcelas = opcoes[-1]['parcelas']

    # Infere parcela mínima real a partir de min_allowed_amount quando disponível
    parcela_minima = DEFAULT_MIN_INSTALLMENT_VALUE
    for o in opcoes:
        if o['parcelas'] >= 2 and o.get('min_allowed_amount'):
            inferred = round(o['min_allowed_amount'] / o['parcelas'], 2)
            if inferred >= 1.0:
                parcela_minima = inferred
                break

    if max_sem_juros > 1:
        texto_banner = f'Parcele em até {max_sem_juros}x sem juros no cartão'
        texto_beneficio = texto_banner
        subtexto_beneficio = 'PIX ou cartão de crédito'
    else:
        texto_banner = f'Parcele em até {max_parcelas}x com juros no cartão'
        texto_beneficio = texto_banner
        subtexto_beneficio = 'PIX ou cartão de crédito'

    tabela = []
    for o in opcoes:
        mult = 1.0 if o['sem_juros'] else round(o['total'] / float(reference_amount), 6)
        tabela.append({
            'parcelas': o['parcelas'],
            'sem_juros': o['sem_juros'],
            'multiplicador': mult,
            'min_allowed_amount': o.get('min_allowed_amount'),
        })

    return {
        'available': True,
        'max_sem_juros': max_sem_juros,
        'max_parcelas': max_parcelas,
        'parcela_minima': parcela_minima,
        'texto_banner': texto_banner,
        'texto_beneficio': texto_beneficio,
        'subtexto_beneficio': subtexto_beneficio,
        'tabela': tabela,
    }


def calculate_options_from_policy(amount, policy):
    """Calcula opções coerentes para qualquer preço usando a tabela real da operadora."""
    valor = round(float(amount or 0), 2)
    if valor <= 0 or not policy or not policy.get('available'):
        return []

    parcela_minima = float(policy.get('parcela_minima') or DEFAULT_MIN_INSTALLMENT_VALUE)
    opcoes = []
    for row in policy.get('tabela', []):
        parcelas = int(row['parcelas'])
        sem_juros = bool(row['sem_juros'])
        min_allowed = row.get('min_allowed_amount')
        if parcelas > 1 and min_allowed is not None and valor < float(min_allowed):
            continue
        mult = 1.0 if sem_juros else float(row['multiplicador'])
        total = valor if sem_juros else round(valor * mult, 2)
        valor_parcela = round(total / parcelas, 2)
        if parcelas > 1 and min_allowed is None and valor_parcela < parcela_minima:
            continue
        opcoes.append({
            'parcelas': parcelas,
            'valor_parcela': valor_parcela,
            'total': total,
            'sem_juros': sem_juros,
        })
    return opcoes


def get_installment_policy(force_refresh=False):
    now = time.monotonic()
    if not force_refresh and _policy_cache['data'] is not None and now < _policy_cache['expires_at']:
        return _policy_cache['data']

    mp_access_token = _get_mp_access_token()
    if not mp_access_token:
        return build_policy_from_options([])

    try:
        payer_costs = _fetch_mp_payer_costs(REFERENCE_AMOUNT_FOR_POLICY, mp_access_token)
        opcoes = normalize_payer_costs(payer_costs)
        policy = build_policy_from_options(opcoes, REFERENCE_AMOUNT_FOR_POLICY)
        if policy['available']:
            _policy_cache['data'] = policy
            _policy_cache['expires_at'] = now + POLICY_CACHE_TTL_SECONDS
        return policy
    except Exception as exc:
        print(f'Erro ao carregar política de parcelamento no Mercado Pago: {exc}')
        return _policy_cache['data'] or build_policy_from_options([])


def safe_get_installment_policy():
    try:
        return get_installment_policy()
    except Exception as exc:
        print(f'Erro seguro ao resolver política de parcelamento: {exc}')
        return build_policy_from_options([])


def get_installments_for_amount(amount):
    """Retorna as opções reais do Mercado Pago para o valor exato (com cache de 15 min)
    mais o destaque unificado e a política global."""
    valor = round(float(amount or 0), 2)
    policy = safe_get_installment_policy()
    if valor <= 0:
        return {'opcoes': [], 'destaque': None, 'politica': policy}

    now = time.monotonic()
    cached = _amount_cache.get(valor)
    if cached and now < cached['expires_at']:
        opcoes = cached['opcoes']
    else:
        mp_access_token = _get_mp_access_token()
        opcoes = []
        if mp_access_token:
            try:
                payer_costs = _fetch_mp_payer_costs(valor, mp_access_token)
                raw_opcoes = normalize_payer_costs(payer_costs)
                opcoes = [{
                    'parcelas': o['parcelas'],
                    'valor_parcela': o['valor_parcela'],
                    'total': o['total'],
                    'sem_juros': o['sem_juros'],
                } for o in raw_opcoes]
            except Exception as exc:
                print(f'Erro ao consultar parcelamento no Mercado Pago para R$ {valor}: {exc}')
                opcoes = calculate_options_from_policy(valor, policy)
        if opcoes:
            _amount_cache[valor] = {'opcoes': opcoes, 'expires_at': now + AMOUNT_CACHE_TTL_SECONDS}
            if len(_amount_cache) > 250:
                _amount_cache.clear()

    destaque = format_installment_summary(select_highlight_option(opcoes))
    return {
        'opcoes': opcoes,
        'destaque': destaque,
        'politica': policy,
    }


def clear_installment_cache():
    _policy_cache['expires_at'] = 0.0
    _policy_cache['data'] = None
    _amount_cache.clear()
