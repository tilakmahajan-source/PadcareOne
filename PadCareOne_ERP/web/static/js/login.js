/* PadCareOne ERP — login page */
(function () {
  'use strict';
  var form = document.getElementById('login_form');
  var errBox = document.getElementById('login_error');
  var btn = document.getElementById('login_btn');
  var btnLabel = btn ? btn.querySelector('.pc_login_btn_label') : null;
  var userEl = document.getElementById('login_user');
  var passEl = document.getElementById('login_pass');
  var pwToggle = document.getElementById('login_pw_toggle');
  var chips = Array.prototype.slice.call(document.querySelectorAll('.pc_demo_chip'));
  var DEMO_PASSWORD = 'padcare@123';
  var DEFAULT_LABEL = 'Log in';

  function showError(msg) {
    errBox.textContent = msg || 'Login failed. Please try again.';
    errBox.style.display = 'block';
  }
  function clearError() {
    if (errBox.style.display !== 'none') {
      errBox.style.display = 'none';
      errBox.textContent = '';
    }
  }
  function setBusy(busy, label) {
    btn.disabled = !!busy;
    btn.classList.toggle('is-loading', !!busy);
    if (btnLabel && label !== undefined) btnLabel.textContent = label;
    chips.forEach(function (chip) {
      chip.disabled = !!busy;
      if (!busy) chip.classList.remove('is-busy');
    });
  }

  async function login(loginName, password) {
    clearError();
    if (!loginName || !password) { showError('Enter your username and password.'); return; }
    setBusy(true, 'Signing in…');
    try {
      var res = await fetch('/web/session/authenticate', {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ jsonrpc: '2.0', method: 'call', id: 1, params: { login: loginName, password: password } }),
      });
      var json = null;
      try { json = await res.json(); } catch (e) { json = null; }
      if (!json) {
        showError('Unexpected server response (' + res.status + ').');
        setBusy(false, DEFAULT_LABEL);
        return;
      }
      if (json.error) {
        var d = json.error.data || {};
        showError(d.message || json.error.message || 'Invalid username or password.');
        setBusy(false, DEFAULT_LABEL);
        return;
      }
      if (json.result && json.result.uid) {
        if (btnLabel) btnLabel.textContent = 'Opening workspace…';
        window.location.href = '/odoo';
        return;
      }
      showError('Invalid username or password.');
      setBusy(false, DEFAULT_LABEL);
    } catch (e) {
      showError('Cannot reach the PadCareOne server. Make sure it is running.');
      setBusy(false, DEFAULT_LABEL);
    }
  }

  form.addEventListener('submit', function (ev) {
    ev.preventDefault();
    login(userEl.value.trim(), passEl.value);
  });
  [userEl, passEl].forEach(function (el) { el.addEventListener('input', clearError); });

  if (pwToggle && passEl) {
    pwToggle.addEventListener('click', function () {
      var revealing = passEl.type === 'password';
      passEl.type = revealing ? 'text' : 'password';
      pwToggle.textContent = revealing ? 'Hide' : 'Show';
      pwToggle.setAttribute('aria-pressed', revealing ? 'true' : 'false');
      pwToggle.setAttribute('aria-label', revealing ? 'Hide password' : 'Show password');
      passEl.focus();
      try { var end = passEl.value.length; passEl.setSelectionRange(end, end); } catch (e) { /* ignore */ }
    });
  }

  chips.forEach(function (chip) {
    chip.addEventListener('click', function () {
      if (chip.disabled) return;
      var loginName = chip.getAttribute('data-login');
      userEl.value = loginName;
      passEl.value = DEMO_PASSWORD;
      chips.forEach(function (c) { c.classList.toggle('is-busy', c === chip); });
      login(loginName, DEMO_PASSWORD);
    });
  });
})();
