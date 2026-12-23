# Design: Tema Natalino Reversível da Loja Pública — Estilo GTA VI (Vice City Natal Tropical)

**Data:** 2026-12-22  
**Escopo:** Toda a loja pública (`frontend/store/`), com painel administrativo mantido no visual padrão acrescido do controle de ativação, agendamento, preview e reversão instantânea em 1 clique.

---

## 1. Objetivo e Princípios

1. **Identidade memorável:** aplicar uma ambientação natalina tropical inspirada na estética visual do **GTA VI (Vice City / Leonida)** — pôr do sol cinematográfico violeta → magenta → coral, palmeiras iluminadas com luzes de Natal douradas e turquesa, tipografia condensada dramática + assinatura neon cursiva e artes ilustradas exclusivas.
2. **Reversão instantânea garantida ("visual atual na agulha"):**
   - `frontend/css/store-theme.css` permanece **100% intocado**.
   - Todo o estilo natalino vive isolado sob `[data-store-theme="natal"]` em `frontend/css/store-natal-gta6.css` e parciais dedicados.
   - Padrão **fail-closed**: o tema inicia **desligado (`off`)** para o público até ser ativado manualmente ou agendado no painel admin.
   - Reverter para o visual normal exige **1 clique** no painel admin (sem deploy, sem restart, sem migração de banco).
3. **Preview seguro antes de publicar:** acessar `/store?preview_theme=natal` grava um cookie temporário de sessão (`fp_preview_theme=natal`) apenas naquele navegador, permitindo testar todas as páginas da loja no desktop e no celular antes de ativar para o público. Clicar em **Sair do preview** (ou acessar `?preview_theme=off`) limpa o cookie imediatamente.
4. **Legibilidade e conversão preservadas:** foco absoluto nos produtos reais, preços e checkout; animações mínimas com suporte total a `prefers-reduced-motion`; 100% responsivo (mobile-first).

---

## 2. Sistema de Design (Tokens)

### Paleta Vice City Natal Tropical
| Token | Hex | Papel |
| :--- | :--- | :--- |
| `--vc-night` | `#0D0716` | Fundo principal profundo (noite tropical) |
| `--vc-surface` | `#170D26` | Cards, header, carrinho, modais e footer |
| `--vc-border` | `#3B2160` | Bordas e divisores sutis |
| `--vc-magenta` | `#FF2E93` | Acento neon principal (CTAs, foco, badges) |
| `--vc-sunset` | `#FF6B4A` | Laranja-coral pôr-do-sol Leonida (gradientes, destaque festivo) |
| `--vc-aqua` | `#24E5D9` | Turquesa oceânico (frete, disponibilidade, detalhes positivos) |
| `--vc-gold` | `#FFD466` | Ouro natalino (luzes, estrela, preços em destaque) |
| `--cream` | `#FFF7F2` | Texto principal (alto contraste > 14:1) |
| `--cream-dim` | `#CBBAD8` | Texto secundário (contraste > 7:1) |

### Tipografia
- **Display / Pôster:** `Big Shoulders Display` (800–900, já carregada na loja).
- **Assinatura Neon Vice City:** `Pacifico` (carregada condicionalmente apenas quando o tema Natal está ativo, usada apenas na assinatura cursiva *"Natal"* do pôster e da barra superior).
- **Interface / Preços / Checkout:** `Manrope` (já carregada na loja).

### Artes Exclusivas Geradas (`static/img/natal/`)
- `static/img/natal/poster-vice-natal.webp`: arte principal do pôster editorial GTA VI na Home (pôr do sol Vice City + palmeiras com luzes natalinas, sem texto embutido).
- `static/img/natal/horizonte-vice-natal.webp`: textura atmosférica widescreen para cabeçalhos de páginas internas e rodapé (carregada apenas quando o tema está ativo).

---

## 3. Arquitetura Técnica

### Backend
- **`app/services/christmas_theme_service.py`:**
  - Chaves na tabela `Configuracao` (sem migração de esquema):
    - `STORE_NATAL_MODE`: `'off'` (default) | `'auto'` | `'on'`
    - `STORE_NATAL_START`: `'2026-12-22'` (padrão editável)
    - `STORE_NATAL_END`: `'2026-12-31'` (padrão editável)
  - Fuso horário: `America/Fortaleza` (mesmo padrão dos outros temas).
  - Funções: `resolve_christmas_theme(values, now=None, preview=False)`, `get_christmas_theme_state()`, `safe_get_christmas_theme_state(preview=False)`, `validate_christmas_theme_payload(values)`.
- **`app/routes/store.py`:**
  - `inject_store_theme()` passa a injetar `store_natal` (com prioridade sobre Halloween e Black Week quando ativo/preview).
  - Hook de preview (`?preview_theme=natal` / `?preview_theme=off`) gerenciando o cookie de sessão `fp_preview_theme` (`SameSite=Lax`, `HttpOnly=True`, sem persistência em disco).
- **`app/routes/api/dashboard.py`:**
  - `POST /api/config` valida e normaliza `STORE_NATAL_MODE`, `STORE_NATAL_START`, `STORE_NATAL_END` (admin-only).
  - `GET /api/config/natal-theme` retorna o estado resolvido em tempo real (admin-only).

### Frontend
- **`frontend/store/base.html` e `frontend/store/index.html`:**
  - `<html lang="pt-BR" data-store-theme="natal">` quando `store_natal.active` (prioridade: `natal` > `halloween` > `black-week`).
  - Carregamento condicional da fonte `Pacifico` e de `/frontend/css/store-natal-gta6.css`.
  - Inclusão de `_natal_chrome.html` na barra fixa superior (todas as páginas) e `_natal_editorial.html` na Home.
  - Em modo preview (`store_natal.preview`), exibe barra discreta fixa no rodapé com link direto para sair do preview (`?preview_theme=off`).
- **Admin (`frontend/loja_online.html` + `frontend/js/natal_theme_admin.js`):**
  - Card dedicado **Tema Natal GTA VI** com status ao vivo, controle (`off` / `auto` / `on`), datas, botão **Abrir Preview** e botão **Desligar agora (Reverter visual)** em 1 clique.

---

## 4. Critérios de Aceite e Testes
- `tests/test_natal_theme.py` valida:
  1. Fail-closed por padrão (`active=False`) e em configurações/datas inválidas.
  2. Modos `auto` (inclusive nas bordas de data em Fortaleza), `on` e `off`.
  3. Validação estrita do payload em `POST /api/config` e proteção `admin`-only em `GET /api/config/natal-theme`.
  4. Isolamento total do HTML: quando desligado, zero referência a `store-natal-gta6.css`, `data-store-theme="natal"`, `_natal_chrome` ou `_natal_editorial`.
  5. Fluxo completo de preview: `?preview_theme=natal` ativa o tema + define cookie + exibe aviso de preview; próxima página mantém o preview; `?preview_theme=off` limpa o cookie e reverte ao estado público.
- Verificação visual em navegador real (desktop 1440px e mobile 390px) na Home, Catálogo, Produto, Carrinho e Checkout.
