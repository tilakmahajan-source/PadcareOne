/* PadCareOne ERP — profile, password and API key dialog (user menu). */
(function (PC) {
  'use strict';

  function curlSnippet(origin, key) {
    return [
      'curl -X POST "' + origin + '/json/2/padcare.logo/search_read" \\',
      '  -H "Authorization: bearer ' + key + '" \\',
      '  -H "Content-Type: application/json" \\',
      '  -d \'{"domain": [], "fields": ["name", "code", "status"]}\'',
    ].join('\n');
  }

  PC.openProfileDialog = function (opts) {
    opts = opts || {};
    var s = PC.session || {};
    var uid = s.uid;
    var body = document.createElement('div');
    body.innerHTML = '<div class="pc_tabs_line" id="pc_prof_tabs">' +
      '<button type="button" data-tab="profile" class="active">👤 Profile</button>' +
      '<button type="button" data-tab="security">🔒 Security</button>' +
      '<button type="button" data-tab="apikeys">🔑 API Keys</button></div>' +
      '<div id="pc_prof_panel"><div class="pc_attach_empty">Loading…</div></div>';
    PC.modal({ title: 'My Profile & API Keys', body: body, width: '760px' });
    var panel = body.querySelector('#pc_prof_panel');
    var tabs = body.querySelectorAll('#pc_prof_tabs [data-tab]');
    var current = 'profile';
    var state = { keys: null, keysErr: '', generated: null };

    function setTab(tab) {
      current = tab;
      Array.prototype.forEach.call(tabs, function (b) { b.classList.toggle('active', b.getAttribute('data-tab') === tab); });
      renderTab();
    }
    Array.prototype.forEach.call(tabs, function (b) {
      b.addEventListener('click', function () { if (current !== b.getAttribute('data-tab')) setTab(b.getAttribute('data-tab')); });
    });

    function errHtml(msg) {
      return msg ? '<div class="pc_note pc_note_danger pc_panel_err" style="margin:8px 0"><span>✕</span><div>' + PC.escape(msg) + '</div></div>'
        : '<div class="pc_panel_err"></div>';
    }
    function fieldRow(id, label, value, type, placeholder, hint) {
      return '<div class="o_field_row"><label class="o_form_label" for="' + id + '">' + PC.escape(label) + '</label>' +
        '<div style="flex:1;min-width:0"><input id="' + id + '" class="o_input" type="' + (type || 'text') + '" value="' + PC.escape(value || '') + '" placeholder="' + PC.escape(placeholder || '') + '" autocomplete="off">' +
        (hint ? '<div class="o_field_help">' + PC.escape(hint) + '</div>' : '') + '</div></div>';
    }

    /* ------------------------------------------------ profile tab */
    async function loadProfile() {
      panel.innerHTML = '<div class="pc_attach_empty">Loading profile…</div>';
      try {
        var rows = await PC.callKw('res.users', 'read', [[uid], ['login', 'name', 'email', 'job_title', 'phone']]);
        if (current !== 'profile') return;
        renderProfile((rows && rows[0]) || {});
      } catch (e) {
        if (current !== 'profile') return;
        panel.innerHTML = errHtml(PC.errText(e)) + '<button type="button" class="btn btn-secondary btn-sm" id="pc_prof_retry">Try again</button>';
        var r = panel.querySelector('#pc_prof_retry'); if (r) r.addEventListener('click', loadProfile);
      }
    }
    function renderProfile(u) {
      panel.innerHTML = errHtml('') +
        '<div class="o_field_row"><label class="o_form_label">Login</label><div style="flex:1"><div class="o_readonly_val">' + PC.escape(u.login || s.login || '') + '</div>' +
        '<div class="o_field_help">Your login name is managed by the administrator in Users &amp; Roles.</div></div></div>' +
        fieldRow('pc_pf_name', 'Full name', u.name, 'text', 'Your display name') +
        fieldRow('pc_pf_email', 'Email', u.email, 'email', 'name@padcareone.example') +
        fieldRow('pc_pf_job', 'Job title', u.job_title, 'text', 'e.g. Onboarding Executive') +
        fieldRow('pc_pf_phone', 'Phone', u.phone, 'tel', 'Contact number') +
        '<div class="o_inline_actions"><button type="button" class="btn btn-primary" id="pc_prof_save">Save profile</button>' +
        '<button type="button" class="btn btn-secondary" id="pc_prof_reload">Reload</button></div>';
      panel.querySelector('#pc_prof_reload').addEventListener('click', loadProfile);
      var btn = panel.querySelector('#pc_prof_save');
      btn.addEventListener('click', async function () {
        var name = panel.querySelector('#pc_pf_name').value.trim();
        var vals = {
          name: name,
          email: panel.querySelector('#pc_pf_email').value.trim(),
          job_title: panel.querySelector('#pc_pf_job').value.trim(),
          phone: panel.querySelector('#pc_pf_phone').value.trim(),
        };
        var errEl = panel.querySelector('.pc_panel_err');
        if (!name) { errEl.outerHTML = errHtml('Name cannot be empty.'); return; }
        btn.disabled = true; btn.textContent = 'Saving…';
        try {
          var info = await PC.callKw('res.users', 'action_update_profile', [[uid]], { vals: vals });
          if (info) { PC.session.name = info.name; PC.session.email = info.email; PC.session.job_title = info.job_title; }
          if (PC.onSessionChange) { try { PC.onSessionChange(info || PC.session); } catch (e) { /* ignore */ } }
          PC.toast('Profile updated.', 'good', 2200);
          await loadProfile();
        } catch (e) {
          var err2 = panel.querySelector('.pc_panel_err');
          if (err2) err2.outerHTML = errHtml(PC.errText(e));
          else panel.insertAdjacentHTML('afterbegin', errHtml(PC.errText(e)));
          btn.disabled = false; btn.textContent = 'Save profile';
        }
      });
    }

    /* ------------------------------------------------ security tab */
    function renderSecurity() {
      panel.innerHTML = errHtml('') +
        '<div class="pc_note pc_note_info"><span>ℹ</span><div>Choose a new password of at least 6 characters. You will stay signed in on this device after changing it; use the new password the next time you log in.</div></div>' +
        fieldRow('pc_pw_old', 'Current password', '', 'password', 'Enter your current password') +
        fieldRow('pc_pw_new', 'New password', '', 'password', 'At least 6 characters') +
        fieldRow('pc_pw_new2', 'Confirm new password', '', 'password', 'Repeat the new password') +
        '<div class="o_inline_actions"><button type="button" class="btn btn-primary" id="pc_pw_save">Change password</button>' +
        '<button type="button" class="btn btn-secondary" id="pc_pw_clear">Clear</button></div>';
      var showErr = function (msg) {
        var e = panel.querySelector('.pc_panel_err');
        if (e) e.outerHTML = errHtml(msg); else panel.insertAdjacentHTML('afterbegin', errHtml(msg));
      };
      panel.querySelector('#pc_pw_clear').addEventListener('click', renderSecurity);
      var btn = panel.querySelector('#pc_pw_save');
      btn.addEventListener('click', async function () {
        var oldPw = panel.querySelector('#pc_pw_old').value;
        var newPw = panel.querySelector('#pc_pw_new').value;
        var newPw2 = panel.querySelector('#pc_pw_new2').value;
        if (!oldPw) { showErr('Enter your current password.'); return; }
        if (!newPw || newPw.length < 6) { showErr('The new password must be at least 6 characters long.'); return; }
        if (newPw !== newPw2) { showErr('The new password and confirmation do not match.'); return; }
        if (newPw === oldPw) { showErr('The new password must be different from the current password.'); return; }
        btn.disabled = true; btn.textContent = 'Changing…';
        try {
          await PC.callKw('res.users', 'action_change_password', [[uid]], { old_password: oldPw, new_password: newPw });
          PC.toast('Password changed. Use it the next time you sign in.', 'good', 3200);
          renderSecurity();
        } catch (e) { showErr(PC.errText(e)); btn.disabled = false; btn.textContent = 'Change password'; }
      });
    }

    /* ------------------------------------------------ API keys tab */
    async function loadKeys(force) {
      if (state.keys !== null && !force) { renderKeys(); return; }
      panel.innerHTML = '<div class="pc_attach_empty">Loading API keys…</div>';
      try {
        var res = await PC.callKw('res.users', 'get_my_api_keys', [[uid]], {});
        state.keys = Array.isArray(res) ? res : [];
        state.keysErr = '';
      } catch (e) {
        state.keys = []; state.keysErr = PC.errText(e);
      }
      if (current !== 'apikeys') return;
      renderKeys();
    }
    function renderKeys() {
      var keys = state.keys || [];
      var html = errHtml(state.keysErr ? 'Could not load API keys: ' + state.keysErr : '') +
        '<div class="pc_note pc_note_info"><span>ℹ</span><div>API keys authenticate external systems against the PadCareOne <b>JSON-2 API</b> (<code>/json/2/&lt;model&gt;/&lt;method&gt;</code>) as you. ' +
        'The full key is shown <b>only once</b> at creation — store it safely.</div></div>';
      if (state.generated) {
        html += '<div class="pc_note pc_note_success" style="margin-top:10px"><span>✓</span><div><b>New API key “' + PC.escape(state.generated.name || 'API key') + '” generated — copy it now. It will not be shown again.</b>' +
          (state.generated.expiration_date ? ' Valid until ' + PC.escape(PC.fmtDate(state.generated.expiration_date)) + '.' : '') + '</div></div>' +
          '<div class="pc_apikey_key" id="pc_new_key">' + PC.escape(state.generated.key) + '</div>' +
          '<div class="o_inline_actions"><button type="button" class="btn btn-primary btn-sm" id="pc_key_copy">📋 Copy key</button>' +
          '<button type="button" class="btn btn-secondary btn-sm" id="pc_key_dismiss">Hide key</button></div>' +
          '<div class="small muted" style="margin:8px 0 3px">Example — call the JSON-2 API with this key:</div>' +
          '<pre class="pc_pre" id="pc_key_curl">' + PC.escape(curlSnippet(location.origin, state.generated.key)) + '</pre>';
      }
      html += '<h4 style="margin:16px 0 6px;font-size:13.5px">Generate a new key</h4>' +
        '<div class="pc_attach_add" style="align-items:center">' +
          '<input type="text" id="pc_key_name" placeholder="Key name, e.g. Zoho CRM sync" aria-label="API key name" style="flex:1;min-width:170px;width:auto">' +
          '<select id="pc_key_days" aria-label="Key validity"><option value="7">Valid 7 days</option><option value="30" selected>Valid 30 days</option><option value="60">Valid 60 days</option><option value="90">Valid 90 days</option></select>' +
          '<button type="button" class="btn btn-primary btn-sm" id="pc_key_gen">+ Generate key</button>' +
        '</div>' +
        '<div class="o_field_help">Validity must be between 1 and 90 days. Keys are hashed on the server — only a prefix is stored for display.</div>';
      html += '<h4 style="margin:18px 0 6px;font-size:13.5px">My API keys <span class="badge badge-neutral">' + keys.length + '</span></h4>';
      if (!keys.length) html += '<div class="pc_attach_empty">No API keys yet. Generate one above for external API access.</div>';
      keys.forEach(function (k) {
        html += '<div class="pc_apikey_row" data-key="' + k.id + '">' +
          '<div style="flex:1;min-width:0"><b>' + PC.escape(k.name || 'API key') + '</b>' +
          '<div class="small muted">' + PC.escape(k.key_prefix || '') + '… · scope ' + PC.escape(k.scope || 'all') + ' · expires ' + PC.escape(k.expiration_date ? PC.fmtDate(k.expiration_date) : '—') + ' · created ' + PC.escape(PC.fmtDateTime(k.created_at)) + '</div></div>' +
          (k.expired ? '<span class="badge badge-bad">Expired</span>' : '<span class="badge badge-good">Active</span>') +
          '<button type="button" class="btn btn-sm btn-danger" data-revoke="' + k.id + '">Revoke</button></div>';
      });
      panel.innerHTML = html;

      var copyBtn = panel.querySelector('#pc_key_copy');
      if (copyBtn) copyBtn.addEventListener('click', function () {
        var key = state.generated.key;
        function fallback() {
          try {
            var range = document.createRange(); range.selectNodeContents(panel.querySelector('#pc_new_key'));
            var sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(range);
            var ok = document.execCommand('copy');
            PC.toast(ok ? 'API key copied to clipboard.' : 'Select the highlighted key and copy it manually.', ok ? 'good' : 'info', 2600);
          } catch (e) { PC.toast('Select the highlighted key and copy it manually.', 'info', 2600); }
        }
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(key).then(function () { PC.toast('API key copied to clipboard.', 'good', 2200); }, fallback);
        } else fallback();
      });
      var disBtn = panel.querySelector('#pc_key_dismiss');
      if (disBtn) disBtn.addEventListener('click', function () { state.generated = null; renderKeys(); });
      var genBtn = panel.querySelector('#pc_key_gen');
      if (genBtn) genBtn.addEventListener('click', async function () {
        var name = (panel.querySelector('#pc_key_name').value || '').trim() || 'API key';
        var days = parseInt(panel.querySelector('#pc_key_days').value, 10) || 30;
        genBtn.disabled = true; genBtn.textContent = 'Generating…';
        try {
          var res = await PC.callKw('res.users', 'action_generate_api_key', [[uid]], { name: name, duration_days: days });
          state.generated = res || null;
          state.keys = null;
          PC.toast('API key generated. Copy it now — it is shown only once.', 'good', 3600);
          await loadKeys(true);
        } catch (e) {
          var errEl = panel.querySelector('.pc_panel_err');
          if (errEl) errEl.outerHTML = errHtml(PC.errText(e)); else panel.insertAdjacentHTML('afterbegin', errHtml(PC.errText(e)));
          genBtn.disabled = false; genBtn.textContent = '+ Generate key';
        }
      });
      Array.prototype.forEach.call(panel.querySelectorAll('[data-revoke]'), function (b) {
        b.addEventListener('click', async function () {
          var kid = parseInt(b.getAttribute('data-revoke'), 10);
          var ok = await PC.confirm('Revoke API key?', 'Any external system using this key will immediately lose access. This cannot be undone.', 'Revoke key', { danger: true });
          if (!ok) return;
          b.disabled = true;
          try {
            await PC.callKw('res.users', 'action_revoke_api_key', [[uid]], { key_id: kid });
            PC.toast('API key revoked.', 'info', 2400);
            await loadKeys(true);
          } catch (e) {
            var errEl = panel.querySelector('.pc_panel_err');
            if (errEl) errEl.outerHTML = errHtml(PC.errText(e)); else panel.insertAdjacentHTML('afterbegin', errHtml(PC.errText(e)));
            b.disabled = false;
          }
        });
      });
    }

    function renderTab() {
      if (current === 'profile') loadProfile();
      else if (current === 'security') renderSecurity();
      else if (current === 'apikeys') loadKeys(false);
    }
    setTab(opts.tab || 'profile');
  };
})(window.PC);
