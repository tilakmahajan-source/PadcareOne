/* PadCareOne ERP — mail.thread chatter: activity feed, notes, stakeholder messages, followers. */
(function (PC) {
  'use strict';

  var KIND_ICON = { good: '✓', warn: '⚠', bad: '✕', info: 'ℹ' };
  var FILTERS = [
    { key: 'all', label: 'All' }, { key: 'log', label: 'Logs' }, { key: 'note', label: 'Notes' },
    { key: 'message', label: 'Messages' }, { key: 'external', label: 'External' },
  ];

  function matches(msg, filter) {
    if (filter === 'all') return true;
    if (filter === 'log') return msg.subtype === 'log' || msg.subtype === 'tracking';
    if (filter === 'note') return msg.subtype === 'note';
    if (filter === 'message') return msg.subtype === 'message';
    if (filter === 'external') return msg.subtype === 'message' && msg.audience === 'external';
    return true;
  }

  function authorName(msg) {
    var a = msg.author_id;
    if (Array.isArray(a)) return a[1] || ('User #' + a[0]);
    return 'System';
  }
  function escLines(s) { return PC.escape(s || '').replace(/\n/g, '<br>'); }

  function renderMessage(msg) {
    var wrap = PC.h('div');
    if (msg.subtype === 'tracking') {
      var rows = (msg.tracking_ids || []).map(function (t) {
        return '<div class="o_tracking_row"><span class="fld">' + PC.escape(t.field_desc || t.field_name) + '</span>' +
          '<span class="muted">:</span> <span class="old">' + (PC.escape(t.old_value_char || '') || '<i>(empty)</i>') + '</span>' +
          '<span class="muted">→</span> <span class="new">' + (PC.escape(t.new_value_char || '') || '<i>(empty)</i>') + '</span></div>';
      }).join('');
      wrap.className = 'o_message system tracking kind-info';
      wrap.innerHTML = '<span class="sys_ic">✎</span><div class="o_message_body">' +
        '<div class="o_message_meta"><b>Field changes</b><span class="role">' + PC.escape(authorName(msg)) + '</span>' +
        '<span class="date">' + PC.escape(PC.fmtDateTime(msg.date)) + '</span></div>' +
        '<div class="o_tracking_box">' + (rows || '<span class="muted">No tracked values.</span>') + '</div></div>';
      return wrap;
    }
    if (msg.subtype === 'log') {
      var kind = msg.kind && KIND_ICON[msg.kind] ? msg.kind : 'info';
      wrap.className = 'o_message system kind-' + kind;
      wrap.innerHTML = '<span class="sys_ic">' + KIND_ICON[kind] + '</span><div class="o_message_body">' +
        '<div class="o_message_meta"><span class="sys_title">' + PC.escape(msg.title || 'Record update') + '</span>' +
        '<span class="role">' + PC.escape(msg.author_role || '') + '</span>' +
        '<span class="date">' + PC.escape(PC.fmtDateTime(msg.date)) + '</span></div>' +
        (msg.detail ? '<div class="sys_detail">' + escLines(msg.detail) + '</div>' : '') + '</div>';
      return wrap;
    }
    var isMsg = msg.subtype === 'message';
    var external = isMsg && msg.audience === 'external';
    wrap.className = 'o_message' + (isMsg ? ' is_message' : ' is_note');
    var recipientLine = '';
    if (isMsg) {
      recipientLine = '<div class="small" style="margin-bottom:3px;color:' + (external ? '#9a5b12' : '#4f5d75') + '">' +
        (external ? '✉ External message to ' : '→ Message to ') + '<b>' + PC.escape(msg.recipient_name || 'recipient') + '</b>' +
        (msg.recipient_role ? ' · ' + PC.escape(msg.recipient_role) : '') +
        (msg.recipient_email ? ' · ' + PC.escape(msg.recipient_email) : '') + '</div>';
    }
    wrap.innerHTML = PC.avatar(authorName(msg)) + '<div class="o_message_body">' +
      '<div class="o_message_meta"><b>' + PC.escape(authorName(msg)) + '</b>' +
      '<span class="role">' + PC.escape(msg.author_role || '') + '</span>' +
      '<span class="badge ' + (isMsg ? (external ? 'badge-warn' : 'badge-info') : 'badge-neutral') + '">' + (isMsg ? (external ? 'External' : 'Message') : 'Internal note') + '</span>' +
      '<span class="date">' + PC.escape(PC.fmtDateTime(msg.date)) + '</span></div>' + recipientLine +
      '<div class="o_message_bubble">' + escLines(msg.body) + '</div></div>';
    return wrap;
  }

  PC.Chatter = {
    mount: function (container, model, resId, opts) {
      opts = opts || {};
      var state = { data: null, filter: 'all', users: null, loading: false, destroyed: false };
      container.innerHTML = '';
      var root = PC.h('div', 'o_chatter');
      root.innerHTML =
        '<div class="o_chatter_header"><div class="o_chatter_title">💬 Chatter <span class="small muted">Activity &amp; audit trail</span></div>' +
        '<button type="button" class="btn btn-sm btn-secondary" id="pc_follow_btn" title="Follow this record">☆ Follow</button></div>' +
        '<div class="o_chatter_followers" id="pc_followers"></div>' +
        '<div class="o_chatter_filters" id="pc_chatter_filters"></div>' +
        '<div class="o_chatter_messages" id="pc_chatter_messages"></div>' +
        '<div class="o_chatter_composer">' +
          '<textarea id="pc_chatter_input" rows="3" placeholder="Write an internal note or a message to a stakeholder…" aria-label="Chatter message"></textarea>' +
          '<div class="composer_row">' +
            '<select class="recipient" id="pc_chatter_recipient" aria-label="Message recipient"><option value="">To: choose recipient…</option></select>' +
            '<button type="button" class="btn btn-secondary btn-sm" id="pc_post_note">Log Note</button>' +
            '<button type="button" class="btn btn-primary btn-sm" id="pc_post_message">Send Message</button>' +
          '</div>' +
        '</div>';
      container.appendChild(root);
      var followBtn = root.querySelector('#pc_follow_btn');
      var followersEl = root.querySelector('#pc_followers');
      var filtersEl = root.querySelector('#pc_chatter_filters');
      var msgsEl = root.querySelector('#pc_chatter_messages');
      var inputEl = root.querySelector('#pc_chatter_input');
      var recipientEl = root.querySelector('#pc_chatter_recipient');
      var noteBtn = root.querySelector('#pc_post_note');
      var msgBtn = root.querySelector('#pc_post_message');

      function renderFilters() {
        var counts = (state.data && state.data.counts) || {};
        filtersEl.innerHTML = FILTERS.map(function (f) {
          var n = counts[f.key === 'log' ? 'log' : f.key] || 0;
          return '<button type="button" class="o_chatter_filter' + (state.filter === f.key ? ' active' : '') + '" data-filter="' + f.key + '">' +
            PC.escape(f.label) + ' <span class="cnt">' + n + '</span></button>';
        }).join('');
        Array.prototype.forEach.call(filtersEl.querySelectorAll('.o_chatter_filter'), function (b) {
          b.addEventListener('click', function () { state.filter = b.getAttribute('data-filter'); renderFilters(); renderMessages(); });
        });
      }
      function renderMessages() {
        var all = (state.data && state.data.messages) || [];
        var list = all.filter(function (m) { return matches(m, state.filter); });
        if (!list.length) {
          msgsEl.innerHTML = '<div class="o_chatter_empty">' + (all.length ? 'No ' + PC.escape(state.filter) + ' entries yet.' : 'No activity yet. Post a note or send a message to get started.') + '</div>';
          return;
        }
        msgsEl.innerHTML = '';
        list.forEach(function (m) { msgsEl.appendChild(renderMessage(m)); });
      }
      function renderFollowers() {
        var d = state.data || {};
        var f = d.followers || [];
        followersEl.innerHTML = f.length
          ? '<b>Followers</b> · ' + f.map(function (u) { return PC.avatar(u[1]) + ' ' + PC.escape(u[1]); }).join(' · ')
          : 'No followers yet.';
        followBtn.textContent = d.following ? '★ Following' : '☆ Follow';
        followBtn.classList.toggle('btn-primary', !!d.following);
        followBtn.classList.toggle('btn-secondary', !d.following);
        followBtn.title = d.following ? 'Click to unfollow this record' : 'Click to follow this record';
      }
      function renderAll() { renderFilters(); renderMessages(); renderFollowers(); }

      async function loadRecipients() {
        var d = state.data || {};
        var st = d.stakeholders || [];
        var html = '<option value="">To: choose recipient…</option>';
        var internal = st.filter(function (s) { return s.audience === 'internal'; });
        var external = st.filter(function (s) { return s.audience === 'external'; });
        if (internal.length) {
          html += '<optgroup label="Internal teams">' + internal.map(function (s) {
            return '<option value="' + PC.escape(JSON.stringify({ type: 'team', key: s.key })) + '">' + PC.escape(s.name) + ' · ' + PC.escape(s.role) + '</option>';
          }).join('') + '</optgroup>';
        }
        if (external.length) {
          html += '<optgroup label="External stakeholders">' + external.map(function (s) {
            return '<option value="' + PC.escape(JSON.stringify({ type: 'external', key: s.key })) + '">' + PC.escape(s.name) + (s.email ? ' · ' + PC.escape(s.email) : '') + '</option>';
          }).join('') + '</optgroup>';
        }
        if (state.users === null) {
          state.users = [];
          try {
            state.users = await PC.api.searchRead('res.users', [['active', '=', true]], ['id', 'name', 'job_title'], { order: 'name', limit: 100 }) || [];
          } catch (e) { state.users = []; }
        }
        if (state.users.length) {
          html += '<optgroup label="Users">' + state.users.map(function (u) {
            return '<option value="' + PC.escape(JSON.stringify({ type: 'user', id: u.id })) + '">' + PC.escape(u.name) + (u.job_title ? ' · ' + PC.escape(u.job_title) : '') + '</option>';
          }).join('') + '</optgroup>';
        }
        recipientEl.innerHTML = html;
      }

      async function reload() {
        if (state.destroyed) return;
        if (state.loading) return;
        state.loading = true;
        try {
          var data = await PC.callKw(model, 'get_chatter', [[resId]], { limit: 200 });
          if (state.destroyed) return;
          var prevRecipient = recipientEl.value;
          state.data = data || { messages: [], counts: {}, followers: [], stakeholders: [] };
          await loadRecipients();
          if (prevRecipient) { recipientEl.value = prevRecipient; if (recipientEl.value !== prevRecipient) recipientEl.value = ''; }
          renderAll();
        } catch (e) {
          if (!state.destroyed) msgsEl.innerHTML = '<div class="o_chatter_empty">Unable to load chatter: ' + PC.escape(PC.errText(e)) + '</div>';
        } finally { state.loading = false; }
      }

      followBtn.addEventListener('click', async function () {
        var following = !!(state.data && state.data.following);
        followBtn.disabled = true;
        try {
          await PC.callKw(model, following ? 'action_unfollow' : 'action_follow', [[resId]]);
          PC.toast(following ? 'You stopped following this record.' : 'You are now following this record.', 'info', 2200);
          await reload();
        } catch (e) { PC.showError(e); } finally { followBtn.disabled = false; }
      });

      async function post(kind) {
        var text = inputEl.value.trim();
        if (!text) { PC.toast('Write a note or message before posting it to the chatter.', 'warn'); inputEl.focus(); return; }
        var kwargs = { body: text };
        if (kind === 'note') { kwargs.message_type = 'note'; }
        else {
          var raw = recipientEl.value;
          if (!raw) { PC.toast('Choose who the message should go to.', 'warn'); recipientEl.focus(); return; }
          var recipient;
          try { recipient = JSON.parse(raw); } catch (e) { recipient = null; }
          if (!recipient) { PC.toast('Choose who the message should go to.', 'warn'); return; }
          kwargs.message_type = 'comment'; kwargs.recipient = recipient;
        }
        noteBtn.disabled = true; msgBtn.disabled = true;
        try {
          await PC.callKw(model, 'message_post', [[resId]], kwargs);
          inputEl.value = '';
          PC.toast(kind === 'note' ? 'Internal note logged.' : 'Message sent.', 'good', 2200);
          await reload();
          if (opts.onPost) { try { opts.onPost(); } catch (e) { /* ignore */ } }
        } catch (e) { PC.showError(e); } finally { noteBtn.disabled = false; msgBtn.disabled = false; }
      }
      noteBtn.addEventListener('click', function () { post('note'); });
      msgBtn.addEventListener('click', function () { post('message'); });

      reload();
      return {
        reload: reload,
        el: root,
        destroy: function () { state.destroyed = true; },
      };
    },
  };
})(window.PC);
