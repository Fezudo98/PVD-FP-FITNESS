import pytest

from app import create_app
from app.extensions import db
from app.models import Produto
from app.services import installment_service as svc


REAL_MP_PAYER_COSTS_1000 = [
    {'installments': 1, 'installment_amount': 1000.0, 'total_amount': 1000.0, 'installment_rate': 0, 'min_allowed_amount': 0.5},
    {'installments': 2, 'installment_amount': 500.0, 'total_amount': 1000.0, 'installment_rate': 0, 'min_allowed_amount': 10.0},
    {'installments': 3, 'installment_amount': 333.33, 'total_amount': 1000.0, 'installment_rate': 0, 'min_allowed_amount': 15.0},
    {'installments': 4, 'installment_amount': 278.40, 'total_amount': 1113.60, 'installment_rate': 11.36, 'min_allowed_amount': 20.0},
    {'installments': 5, 'installment_amount': 228.62, 'total_amount': 1143.10, 'installment_rate': 14.31, 'min_allowed_amount': 25.0},
    {'installments': 6, 'installment_amount': 190.53, 'total_amount': 1143.20, 'installment_rate': 14.32, 'min_allowed_amount': 30.0},
    {'installments': 7, 'installment_amount': 166.74, 'total_amount': 1167.20, 'installment_rate': 16.72, 'min_allowed_amount': 35.0},
    {'installments': 8, 'installment_amount': 145.91, 'total_amount': 1167.30, 'installment_rate': 16.73, 'min_allowed_amount': 40.0},
    {'installments': 9, 'installment_amount': 132.99, 'total_amount': 1196.90, 'installment_rate': 19.69, 'min_allowed_amount': 45.0},
    {'installments': 10, 'installment_amount': 120.65, 'total_amount': 1206.50, 'installment_rate': 20.65, 'min_allowed_amount': 50.0},
    {'installments': 11, 'installment_amount': 109.69, 'total_amount': 1206.60, 'installment_rate': 20.66, 'min_allowed_amount': 55.0},
    {'installments': 12, 'installment_amount': 101.76, 'total_amount': 1221.10, 'installment_rate': 22.11, 'min_allowed_amount': 60.0},
    {'installments': 18, 'installment_amount': 72.22, 'total_amount': 1299.90, 'installment_rate': 29.99, 'min_allowed_amount': 90.0},
]

REAL_MP_PAYER_COSTS_60 = [
    {'installments': 1, 'installment_amount': 60.0, 'total_amount': 60.0, 'installment_rate': 0},
    {'installments': 2, 'installment_amount': 30.0, 'total_amount': 60.0, 'installment_rate': 0},
    {'installments': 3, 'installment_amount': 20.0, 'total_amount': 60.0, 'installment_rate': 0},
    {'installments': 4, 'installment_amount': 16.7, 'total_amount': 66.82, 'installment_rate': 11.36},
    {'installments': 6, 'installment_amount': 11.43, 'total_amount': 68.59, 'installment_rate': 14.32},
    {'installments': 12, 'installment_amount': 6.11, 'total_amount': 73.27, 'installment_rate': 22.11},
]


def test_short_pushup_60_coherence_across_policy_and_api():
    opcoes_policy = svc.normalize_payer_costs(REAL_MP_PAYER_COSTS_1000)
    policy = svc.build_policy_from_options(opcoes_policy, reference_amount=1000.0)

    assert policy['available'] is True
    assert policy['max_sem_juros'] == 3
    assert policy['texto_banner'] == 'Parcele em até 3x sem juros no cartão'
    assert policy['texto_beneficio'] == 'Parcele em até 3x sem juros no cartão'

    # Short Push-Up R$ 60,00 calculado via política central (usado nos cards/carrinho)
    card_options = svc.calculate_options_from_policy(60.0, policy)
    assert [o['parcelas'] for o in card_options][-1] == 12  # 18x não entra para R$ 60!
    card_highlight = svc.format_installment_summary(svc.select_highlight_option(card_options))

    # Short Push-Up R$ 60,00 vindo da resposta direta da API para valor=60 (página do produto)
    product_options = svc.normalize_payer_costs(REAL_MP_PAYER_COSTS_60)
    product_highlight = svc.format_installment_summary(svc.select_highlight_option(product_options))

    assert card_highlight['parcelas'] == product_highlight['parcelas'] == 3
    assert card_highlight['valor_parcela'] == product_highlight['valor_parcela'] == 20.0
    assert card_highlight['total'] == product_highlight['total'] == 60.0
    assert round(card_highlight['parcelas'] * card_highlight['valor_parcela'], 2) == card_highlight['total']
    assert card_highlight['texto_card'] == '3x de R$ 20,00 sem juros'
    assert product_highlight['texto_produto'] == 'ou até 3x de R$ 20,00 sem juros no cartão'


def test_interest_only_account_always_declares_com_juros():
    interest_only = [
        {'installments': 1, 'installment_amount': 100.0, 'total_amount': 100.0, 'installment_rate': 0},
        {'installments': 6, 'installment_amount': 19.05, 'total_amount': 114.32, 'installment_rate': 14.32},
    ]
    opcoes = svc.normalize_payer_costs(interest_only)
    policy = svc.build_policy_from_options(opcoes, reference_amount=100.0)
    destaque = svc.format_installment_summary(svc.select_highlight_option(opcoes))

    assert 'com juros' in policy['texto_banner']
    assert 'com juros' in destaque['texto_card']
    assert 'com juros' in destaque['texto_produto']


@pytest.fixture
def store_app(tmp_path, monkeypatch):
    svc.clear_installment_cache()

    def fake_mp_fetch(amount, token):
        if round(float(amount), 2) == 60.0:
            return REAL_MP_PAYER_COSTS_60
        return REAL_MP_PAYER_COSTS_1000

    monkeypatch.setattr(svc, '_get_mp_access_token', lambda: 'fake-token')
    monkeypatch.setattr(svc, '_fetch_mp_payer_costs', fake_mp_fetch)

    class Config:
        TESTING = True
        DEBUG = True
        SECRET_KEY = 'store-imp-secret'
        SQLALCHEMY_DATABASE_URI = 'sqlite:///' + str(tmp_path / 'store_imp.db')
        SQLALCHEMY_TRACK_MODIFICATIONS = False
        RATELIMIT_ENABLED = False
        CORS_ORIGINS = []

    app = create_app(Config)
    with app.app_context():
        db.create_all()
        p = Produto(
            sku='SPU-60',
            nome='Short Push-Up',
            categoria='Shorts',
            tamanho='M',
            preco_custo=25.0,
            preco_venda=60.0,
            quantidade=10,
            online_ativo=True,
            deletado=False,
        )
        db.session.add(p)
        db.session.commit()
        app.config['SHORT_ID'] = p.id
        yield app
        svc.clear_installment_cache()
        db.session.remove()
        db.drop_all()


def test_etapas_1_2_3_html_contracts(store_app):
    client = store_app.test_client()
    short_id = store_app.config['SHORT_ID']

    # API /api/public/parcelamento?valor=60
    r_api = client.get('/api/public/parcelamento?valor=60')
    assert r_api.status_code == 200
    payload = r_api.get_json()
    assert payload['destaque']['texto_card'] == '3x de R$ 20,00 sem juros'
    assert payload['destaque']['total'] == 60.0
    assert payload['politica']['texto_banner'] == 'Parcele em até 3x sem juros no cartão'

    # Home (/store?preview_theme=natal)
    r_home = client.get('/store?preview_theme=natal')
    assert r_home.status_code == 200
    html_home = r_home.get_data(as_text=True)
    assert 'Parcele em até 3x sem juros no cartão' in html_home
    assert '18x' not in html_home
    assert 'Black Week FitPro' not in html_home
    assert 'class="header-nav d-none d-lg-flex"' in html_home
    assert 'data-bs-target="#siteSidebar"' in html_home
    assert 'class="store-top-banners"' in html_home
    assert 'class="store-top-fixed"' not in html_home
    assert 'rel="preload" as="image" href="/static/img/home_hero.webp"' in html_home
    assert 'width="1200" height="1600"' in html_home

    # Página de Produtos (/store/produtos)
    r_prod = client.get('/store/produtos')
    assert r_prod.status_code == 200
    html_prod = r_prod.get_data(as_text=True)
    assert 'Parcele em até 3x sem juros no cartão' in html_prod
    assert 'class="header-nav d-none d-lg-flex"' in html_prod
    assert 'class="store-top-banners"' in html_prod
    assert 'class="store-top-fixed"' not in html_prod
    assert 'product-skeleton-card' in html_prod
    assert 'Shorts' in html_prod
    assert '>M <' in html_prod
    size_section = html_prod.split('id="sizeFilterList"', 1)[1].split('</div>', 1)[0]
    assert 'Carregando...' not in size_section
    assert 'spinner-border' not in html_prod
    assert 'id="welcomeModal"' in html_prod

    # Página do Produto (/store/produto/<id>) e Carrinho (/store/carrinho)
    r_detail = client.get(f'/store/produto/{short_id}')
    assert r_detail.status_code == 200
    assert 'id="welcomeModal"' in r_detail.get_data(as_text=True)
    r_cart = client.get('/store/carrinho')
    assert r_cart.status_code == 200
    assert 'id="cartParcelamento"' in r_cart.get_data(as_text=True)
