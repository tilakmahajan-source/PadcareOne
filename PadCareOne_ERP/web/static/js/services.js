/* PadCareOne ERP — UI services: toasts, dialogs, confirmations, error handling. */
(function (PC) {
  'use strict';

  PC.toast = function (message, type, ms) {
    let host = document.getElementById('pc_toasts');
    if (!host) {
      host = document.createElement('div');
      host.id = 'pc_toasts';
      document.body.appendChild(host);
    }
    const el = document.createElement('div');
    el.className = 'pc_toast ' + (type || 'info');
    el.setAttribute('role', 'status');
    const icons = { good: '✓', info: 'ℹ', warn: '⚠', bad: '✕' };
    el.innerHTML = '<span>' + (icons[type] || 'ℹ') + '</span><div>' + PC.escape(message).replace(/\n/g, '<br>') + '</div>';
    host.appendChild(el);
    setTimeout(function () { el.style.opacity = '0'; el.style.transition = 'opacity .25s'; setTimeout(function () { el.remove(); }, 280); }, ms || (type === 'bad' ? 6500 : 3800));
  };
  PC.notify = PC.toast;

  /**
   * PC.modal({title, body (HTML string or Node), buttons:[{label, class, onClick(close, modalEl), keepOpen}], width, onClose})
   * Returns {close, el, body}
   */
  PC.modal = function (opts) {
    const back = document.createElement('div');
    back.className = 'o_modal_backdrop';
    const modal = document.createElement('div');
    modal.className = 'o_modal';
    if (opts.width) modal.style.width = typeof opts.width === 'number' ? opts.width + 'px' : opts.width;
    modal.innerHTML = '<div class="o_modal_header"><h3>' + PC.escape(opts.title || '') + '</h3><button class="o_modal_close" type="button" aria-label="Close">×</button></div>' +
      '<div class="o_modal_body"></div><div class="o_modal_footer"></div>';
    const body = modal.querySelector('.o_modal_body');
    if (typeof opts.body === 'string') body.innerHTML = opts.body; else if (opts.body) body.appendChild(opts.body);
    const footer = modal.querySelector('.o_modal_footer');
    let closed = false;
    function close() {
      if (closed) return; closed = true;
      document.removeEventListener('keydown', onKey);
      back.remove();
      if (opts.onClose) try { opts.onClose(); } catch (e) { /* ignore */ }
    }
    function onKey(ev) { if (ev.key === 'Escape' && opts.closeOnEsc !== false) close(); }
    modal.querySelector('.o_modal_close').addEventListener('click', close);
    back.addEventListener('mousedown', function (ev) { if (ev.target === back && opts.closeOnBackdrop !== false) close(); });
    (opts.buttons || []).forEach(function (b) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn ' + (b.class || '');
      btn.innerHTML = b.label;
      if (b.id) btn.id = b.id;
      btn.addEventListener('click', async function () {
        if (!b.onClick) { close(); return; }
        try {
          btn.disabled = true;
          const res = await b.onClick(close, modal);
          if (res !== false && !b.keepOpen) close();
        } catch (e) {
          PC.showError(e, opts.title);
        } finally { btn.disabled = false; }
      });
      footer.appendChild(btn);
    });
    if (!(opts.buttons || []).length) footer.style.display = 'none';
    document.body.appendChild(back);
    back.appendChild(modal);
    document.addEventListener('keydown', onKey);
    return { close: close, el: modal, body: body };
  };

  PC.showError = function (err, title) {
    const msg = (err && (err.message || err.data && err.data.message)) || String(err);
    const name = (err && (err.name || (err.data && err.data.name))) || 'Error';
    const friendly = name === 'odoo.exceptions.AccessError' ? 'Access error' : name === 'odoo.exceptions.ValidationError' ? 'Validation error' : name === 'odoo.exceptions.UserError' ? 'Action not possible' : 'Something went wrong';
    const lines = String(msg).split('\n').map(function (l) { return PC.escape(l); }).join('<br>');
    PC.toast(msg, 'bad');
    PC.modal({
      title: title || friendly,
      width: 560,
      body: '<div class="pc_note pc_note_danger"><div>' + lines + '</div></div><div class="small muted">' + PC.escape(name) + '</div>',
      buttons: [{ label: 'Close', class: 'btn-primary' }],
    });
  };

  PC.confirm = function (title, message, okLabel, opts) {
    opts = opts || {};
    return new Promise(function (resolve) {
      let done = false;
      const m = PC.modal({
        title: title,
        width: 480,
        body: '<div style="white-space:pre-wrap;line-height:1.55">' + PC.escape(message) + '</div>',
        buttons: [
          { label: 'Cancel', class: 'btn-secondary', onClick: function () { done = true; resolve(false); } },
          { label: okLabel || 'Confirm', class: opts.danger ? 'btn-danger' : 'btn-primary', onClick: function () { done = true; resolve(true); } },
        ],
        onClose: function () { if (!done) resolve(false); },
      });
      return m;
    });
  };

  PC.prompt = function (title, label, opts) {
    opts = opts || {};
    return new Promise(function (resolve) {
      let done = false;
      const wrap = document.createElement('div');
      wrap.innerHTML = '<label class="o_form_label" style="padding-top:0">' + PC.escape(label || '') + '</label>' +
        '<textarea id="pc_prompt_input" rows="4" placeholder="' + PC.escape(opts.placeholder || '') + '">' + PC.escape(opts.value || '') + '</textarea>' +
        (opts.hint ? '<div class="o_field_help">' + PC.escape(opts.hint) + '</div>' : '');
      PC.modal({
        title: title, body: wrap, width: 520,
        buttons: [
          { label: 'Cancel', class: 'btn-secondary', onClick: function () { done = true; resolve(null); } },
          { label: opts.okLabel || 'Submit', class: opts.danger ? 'btn-danger' : 'btn-primary', onClick: function (close, modal) {
            const val = modal.querySelector('#pc_prompt_input').value;
            done = true; resolve(val);
          } },
        ],
        onClose: function () { if (!done) resolve(null); },
      });
      setTimeout(function () { const t = document.getElementById('pc_prompt_input'); if (t) t.focus(); }, 30);
    });
  };

  /* Small helper: format a readable error text without throwing */
  PC.errText = function (e) {
    return (e && (e.message || (e.data && e.data.message))) || String(e);
  };

  /* Rendering helpers shared across views */
  PC.badge = function (text, cls) {
    if (text === false || text === null || text === undefined || text === '') return '';
    return '<span class="badge ' + (cls || '') + '">' + PC.escape(text) + '</span>';
  };

  const BADGE_MAP = {
    active: 'badge-good', done: 'badge-good', completed: 'badge-good', onboarded: 'badge-good', approved: 'badge-good',
    settled: 'badge-good', paid: 'badge-good',
    new: 'badge-info', draft: 'badge-info', prospect: 'badge-info', open: 'badge-info',
    submitted: 'badge-info', in_progress: 'badge-warn', onboarding: 'badge-warn', legal: 'badge-info',
    cs: 'badge-warn', finance: 'badge-info', pending: 'badge-warn', 'in progress': 'badge-warn',
    inactive: 'badge-neutral', expired: 'badge-neutral', cancelled: 'badge-neutral', rejected: 'badge-bad',
    amendment: 'badge-warn', master: 'badge-good', 'not received': 'badge-neutral',
    'pending ceo decision': 'badge-warn', withdrawn: 'badge-neutral',
    'po received': 'badge-good', 'draft order': 'badge-neutral', 'po not received': 'badge-neutral',
    'active': 'badge-good', 'in progress': 'badge-warn', 'not received': 'badge-neutral',
    'pending clarification': 'badge-warn', 'pending gst document': 'badge-warn', 'ready for invoicing': 'badge-good',
    cancelled: 'badge-neutral', complete: 'badge-good', 'completed': 'badge-good',
  };
  PC.badgeClass = function (value) {
    const k = String(value || '').toLowerCase();
    return BADGE_MAP[k] || 'badge-neutral';
  };
  PC.selectionBadge = function (value, meta) {
    if (value === false || value === null || value === undefined || value === '') return '';
    let label = value;
    const sel = meta && meta.selection;
    if (Array.isArray(sel)) {
      const f = sel.find(function (o) { return String(o[0]) === String(value); });
      if (f) label = f[1];
    }
    return PC.badge(label, PC.badgeClass(value));
  };
  PC.selectionLabel = function (value, meta) {
    if (value === false || value === null || value === undefined || value === '') return '';
    const sel = meta && meta.selection;
    if (Array.isArray(sel)) {
      const f = sel.find(function (o) { return String(o[0]) === String(value); });
      if (f) return f[1];
    }
    return String(value);
  };
})(window.PC);
