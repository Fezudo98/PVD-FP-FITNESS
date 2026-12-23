(function (global) {
    'use strict';

    const DEFAULTS = {
        mode: 'off',
        start: '2026-12-22',
        end: '2026-12-31'
    };

    const REASONS = {
        forced_on: 'Ativado manualmente para todos os visitantes da loja pública.',
        forced_off: 'Desativado manualmente. A loja está usando o visual normal.',
        scheduled_active: 'Ativo automaticamente dentro do período de Natal configurado.',
        scheduled_inactive: 'Aguardando o período configurado. A loja usa o visual normal.',
        invalid_dates: 'As datas salvas são inválidas. O visual normal foi mantido.',
        invalid_mode: 'O modo salvo é inválido. O visual normal foi mantido.',
        not_configured: 'Desativado por padrão (visual normal ativo). Use o Preview para testar antes de ligar.'
    };

    function validate(values) {
        if (!['auto', 'on', 'off'].includes(values.mode)) return 'Selecione um modo válido.';
        if (values.mode === 'off' && !values.start && !values.end) return '';
        if (!/^\d{4}-\d{2}-\d{2}$/.test(values.start || '') || !/^\d{4}-\d{2}-\d{2}$/.test(values.end || '')) {
            return 'Informe as datas de início e fim.';
        }
        if (values.start > values.end) return 'A data inicial não pode ser posterior à data final.';
        return '';
    }

    function buildPayload(values) {
        return {
            STORE_NATAL_MODE: values.mode,
            STORE_NATAL_START: values.start || DEFAULTS.start,
            STORE_NATAL_END: values.end || DEFAULTS.end
        };
    }

    function elements() {
        return {
            form: document.getElementById('natalThemeForm'),
            mode: document.getElementById('natalThemeMode'),
            start: document.getElementById('natalThemeStart'),
            end: document.getElementById('natalThemeEnd'),
            save: document.getElementById('natalThemeSave'),
            revert: document.getElementById('natalThemeRevert'),
            status: document.getElementById('natalThemeStatus'),
            reason: document.getElementById('natalThemeReason'),
            error: document.getElementById('natalThemeError')
        };
    }

    function readForm(els) {
        return { mode: els.mode.value, start: els.start.value, end: els.end.value };
    }

    function showError(els, message) {
        els.error.textContent = message || '';
        els.error.classList.toggle('d-none', !message);
    }

    function renderState(els, state) {
        const isActive = Boolean(state.active);
        els.status.classList.toggle('is-active', isActive);
        els.status.classList.toggle('is-inactive', !isActive);
        els.status.querySelector('span').textContent = isActive
            ? 'Natal GTA VI ativo'
            : 'Desativado (visual normal)';
        els.reason.textContent = REASONS[state.reason] || 'Estado do tema Natal atualizado.';
    }

    async function requestJson(url, options) {
        const response = await fetch(url, options);
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.message || `Erro ao acessar configuração (${response.status}).`);
        return data;
    }

    async function load() {
        const els = elements();
        if (!els.form) return;
        const token = localStorage.getItem('authToken');
        try {
            showError(els, '');
            const [config, state] = await Promise.all([
                requestJson('/api/config', { headers: { 'x-access-token': token } }),
                requestJson('/api/config/natal-theme', { headers: { 'x-access-token': token } })
            ]);
            els.mode.value = config.STORE_NATAL_MODE || DEFAULTS.mode;
            els.start.value = config.STORE_NATAL_START || DEFAULTS.start;
            els.end.value = config.STORE_NATAL_END || DEFAULTS.end;
            renderState(els, state);
        } catch (error) {
            showError(els, error.message);
        }
    }

    async function persist(els, payload, successTitle) {
        showError(els, '');
        els.save.disabled = true;
        if (els.revert) els.revert.disabled = true;
        const prevSaveText = els.save.textContent;
        els.save.textContent = 'Salvando...';
        try {
            await requestJson('/api/config', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'x-access-token': localStorage.getItem('authToken')
                },
                body: JSON.stringify(payload)
            });
            await load();
            if (global.Swal) {
                global.Swal.fire({ icon: 'success', title: successTitle, timer: 1600, showConfirmButton: false });
            }
        } catch (error) {
            showError(els, error.message);
        } finally {
            els.save.disabled = false;
            if (els.revert) els.revert.disabled = false;
            els.save.textContent = prevSaveText;
        }
    }

    async function save(event) {
        event.preventDefault();
        const els = elements();
        const values = readForm(els);
        const validationError = validate(values);
        if (validationError) {
            showError(els, validationError);
            return;
        }
        await persist(els, buildPayload(values), 'Tema Natal GTA VI atualizado');
    }

    async function quickRevert() {
        const els = elements();
        els.mode.value = 'off';
        await persist(
            els,
            {
                STORE_NATAL_MODE: 'off',
                STORE_NATAL_START: els.start.value || DEFAULTS.start,
                STORE_NATAL_END: els.end.value || DEFAULTS.end
            },
            'Visual normal restaurado!'
        );
    }

    function init() {
        const els = elements();
        if (!els.form) return;
        els.form.addEventListener('submit', save);
        if (els.revert) els.revert.addEventListener('click', quickRevert);
        load();
    }

    global.NatalThemeAdmin = { validate, buildPayload, init, load, quickRevert };
    if (typeof document !== 'undefined') {
        document.addEventListener('DOMContentLoaded', init);
    }
}(typeof window !== 'undefined' ? window : globalThis));
