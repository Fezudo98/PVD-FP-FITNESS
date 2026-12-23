from datetime import datetime

import jwt
import pytest

from app import create_app
from app.extensions import db
from app.models import Produto, Usuario
from app.services.christmas_theme_service import resolve_christmas_theme


@pytest.mark.parametrize(
    'mode,moment,expected',
    [
        ('on', datetime(2026, 1, 1, 12), True),
        ('off', datetime(2026, 12, 24, 12), False),
        ('auto', datetime(2026, 12, 21, 23, 59, 59), False),
        ('auto', datetime(2026, 12, 22, 0, 0), True),
        ('auto', datetime(2026, 12, 25, 18, 0), True),
        ('auto', datetime(2026, 12, 31, 23, 59, 59), True),
        ('auto', datetime(2027, 1, 1, 0, 0), False),
    ],
)
def test_resolve_christmas_theme_modes_and_inclusive_dates(mode, moment, expected):
    state = resolve_christmas_theme(
        {
            'STORE_NATAL_MODE': mode,
            'STORE_NATAL_START': '2026-12-22',
            'STORE_NATAL_END': '2026-12-31',
        },
        now=moment,
    )
    assert state['active'] is expected
    assert state['preview'] is False


@pytest.mark.parametrize(
    'values',
    [
        {},
        {'STORE_NATAL_MODE': 'auto'},
        {
            'STORE_NATAL_MODE': 'auto',
            'STORE_NATAL_START': '22/12/2026',
            'STORE_NATAL_END': '2026-12-31',
        },
        {
            'STORE_NATAL_MODE': 'auto',
            'STORE_NATAL_START': '2026-12-31',
            'STORE_NATAL_END': '2026-12-22',
        },
        {
            'STORE_NATAL_MODE': 'invalid',
            'STORE_NATAL_START': '2026-12-22',
            'STORE_NATAL_END': '2026-12-31',
        },
    ],
)
def test_christmas_theme_fails_closed_when_missing_or_invalid(values):
    state = resolve_christmas_theme(values, now=datetime(2026, 12, 24, 12))
    assert state['active'] is False


def test_preview_overrides_off_without_persisting():
    state = resolve_christmas_theme(
        {'STORE_NATAL_MODE': 'off'},
        now=datetime(2026, 12, 24, 12),
        preview=True,
    )
    assert state['active'] is True
    assert state['preview'] is True
    assert state['reason'] == 'preview'


@pytest.fixture
def natal_app(tmp_path):
    class Config:
        TESTING = True
        DEBUG = True
        SECRET_KEY = 'natal-test-secret'
        SQLALCHEMY_DATABASE_URI = 'sqlite:///' + str(tmp_path / 'natal.db')
        SQLALCHEMY_TRACK_MODIFICATIONS = False
        RATELIMIT_ENABLED = False
        CORS_ORIGINS = []

    app = create_app(Config)
    with app.app_context():
        db.create_all()
        admin = Usuario(nome='Admin', email='admin@example.com', senha_hash='test', role='admin')
        seller = Usuario(nome='Vendedor', email='seller@example.com', senha_hash='test', role='vendedor')
        product = Produto(
            sku='natal-prod',
            nome='Conjunto Vice Verão',
            preco_custo=40,
            preco_venda=159.9,
            quantidade=5,
            online_ativo=True,
            deletado=False,
        )
        db.session.add_all([admin, seller, product])
        db.session.commit()
        app.config['TEST_PRODUCT_ID'] = product.id
        tokens = {
            'admin': jwt.encode({'id': admin.id, 'type': 'admin'}, 'natal-test-secret', algorithm='HS256'),
            'seller': jwt.encode({'id': seller.id, 'type': 'admin'}, 'natal-test-secret', algorithm='HS256'),
        }
        yield app, tokens
        db.session.remove()
        db.drop_all()


def _headers(token):
    return {'x-access-token': token}


def _save_natal(client, token, **overrides):
    payload = {
        'STORE_NATAL_MODE': 'off',
        'STORE_NATAL_START': '2026-12-22',
        'STORE_NATAL_END': '2026-12-31',
    }
    payload.update(overrides)
    return client.post('/api/config', json=payload, headers=_headers(token))


def test_default_off_leaves_public_html_completely_untouched(natal_app):
    app, _ = natal_app
    client = app.test_client()
    product_id = app.config['TEST_PRODUCT_ID']

    for path in ['/store', '/store/produtos', f'/store/produto/{product_id}', '/store/carrinho', '/store/checkout', '/store/login']:
        resp = client.get(path)
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert 'data-store-theme="natal"' not in html
        assert 'store-natal-gta6.css' not in html
        assert 'natal-vice-bar' not in html
        assert 'natal-vice-editorial' not in html


def test_preview_query_sets_session_cookie_propagates_and_exits_cleanly(natal_app):
    app, _ = natal_app
    client = app.test_client()
    product_id = app.config['TEST_PRODUCT_ID']

    # Entra em preview pela Home
    r_home = client.get('/store?preview_theme=natal')
    assert r_home.status_code == 200
    html_home = r_home.get_data(as_text=True)
    assert 'data-store-theme="natal"' in html_home
    assert 'store-natal-gta6.css' in html_home
    assert 'natal-vice-editorial' in html_home
    assert 'poster-vice-natal.webp' in html_home
    assert 'Preview Natal GTA VI' in html_home

    # Navega para catálogo e produto SEM query string -> cookie mantém o preview
    for path in ['/store/produtos', f'/store/produto/{product_id}', '/store/carrinho', '/store/checkout']:
        resp = client.get(path)
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert 'data-store-theme="natal"' in html
        assert 'store-natal-gta6.css' in html
        assert 'natal-vice-bar' in html
        assert 'Sair do preview' in html

    # Outro cliente (sem cookie) continua vendo o visual normal!
    other_client = app.test_client()
    r_other = other_client.get('/store')
    assert 'data-store-theme="natal"' not in r_other.get_data(as_text=True)

    # Sai do preview -> cookie removido e visual volta ao normal imediatamente
    r_exit = client.get('/store?preview_theme=off')
    assert r_exit.status_code == 200
    assert 'data-store-theme="natal"' not in r_exit.get_data(as_text=True)

    r_after = client.get('/store/produtos')
    assert 'data-store-theme="natal"' not in r_after.get_data(as_text=True)


def test_admin_toggle_on_and_instant_one_click_revert(natal_app):
    app, tokens = natal_app
    client = app.test_client()

    # Seller não pode acessar nem alterar
    assert client.get('/api/config/natal-theme', headers=_headers(tokens['seller'])).status_code == 403
    assert _save_natal(client, tokens['seller'], STORE_NATAL_MODE='on').status_code == 403

    # Datas inválidas são rejeitadas
    bad = _save_natal(client, tokens['admin'], STORE_NATAL_MODE='auto', STORE_NATAL_START='2026-12-31', STORE_NATAL_END='2026-12-22')
    assert bad.status_code == 400

    # Admin liga o tema
    ok_on = _save_natal(client, tokens['admin'], STORE_NATAL_MODE='on')
    assert ok_on.status_code == 200
    state_on = client.get('/api/config/natal-theme', headers=_headers(tokens['admin'])).get_json()
    assert state_on['active'] is True
    assert state_on['reason'] == 'forced_on'

    # Público vê o tema Natal (sem a pílula de preview)
    public_html = client.get('/store').get_data(as_text=True)
    assert 'data-store-theme="natal"' in public_html
    assert 'natal-vice-editorial' in public_html
    assert 'Preview Natal GTA VI' not in public_html

    # Reversão em 1 clique enviando apenas STORE_NATAL_MODE='off'
    ok_off = client.post('/api/config', json={'STORE_NATAL_MODE': 'off'}, headers=_headers(tokens['admin']))
    assert ok_off.status_code == 200
    state_off = client.get('/api/config/natal-theme', headers=_headers(tokens['admin'])).get_json()
    assert state_off['active'] is False
    assert state_off['reason'] == 'forced_off'

    reverted_html = client.get('/store').get_data(as_text=True)
    assert 'data-store-theme="natal"' not in reverted_html
    assert 'store-natal-gta6.css' not in reverted_html


def test_natal_takes_priority_over_halloween_without_stacking(natal_app):
    app, tokens = natal_app
    client = app.test_client()

    # Ativa Halloween e Natal ao mesmo tempo
    assert client.post(
        '/api/config',
        json={
            'STORE_HALLOWEEN_MODE': 'on',
            'STORE_HALLOWEEN_START': '2026-10-13',
            'STORE_HALLOWEEN_END': '2026-10-31',
        },
        headers=_headers(tokens['admin']),
    ).status_code == 200
    assert _save_natal(client, tokens['admin'], STORE_NATAL_MODE='on').status_code == 200

    html = client.get('/store').get_data(as_text=True)
    assert 'data-store-theme="natal"' in html
    assert 'store-natal-gta6.css' in html
    assert 'store-halloween.css' not in html
    assert 'halloween-editorial' not in html
