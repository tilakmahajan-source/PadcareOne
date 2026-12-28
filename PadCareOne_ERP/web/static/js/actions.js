/* PadCareOne ERP — client actions: dashboard, CEO exception inbox, activity feed, demo data. */
(function (PC) {
  'use strict';
  PC.clientActions = PC.clientActions || {};

  var STAGE_LABEL = { legal: 'Legal', cs: 'CS Team', finance: 'Finance Team', done: 'Completed' };
  var STAGE_CLS = { legal: 'c_legal', cs: 'c_cs', finance: 'c_fin', done: 'c_done' };

  function m2oName(v, dflt) { return (Array.isArray(v) && v[1]) ? v[1] : (dflt || '—'); }
  function snippet(s, n) { s = String(s || '').replace(/\s+/g, ' ').trim(); return s.length > n ? s.slice(0, n - 1) + '…' : s; }
  function openRecordSafe(model, id) {
    if (!model || !id) return;
    if (model === 'padcare.exception') {
      if (PC.session && PC.session.actions && PC.session.actions['padcareone.action_ceo_inbox']) { PC.openAction('padcareone.action_ceo_inbox'); return; }
    }
    if (!PC.modelActionMap[model]) { PC.toast('This record type has no screen in the app.', 'info', 2200); return; }
    PC.openRecord(model, id);
  }
  PC.openRecordSafe = openRecordSafe;

  function errorCard(container, e, retry) {
    container.innerHTML = '';
    var box = PC.h('div', 'pc_card');
    box.innerHTML = '<h3>Unable to load this screen</h3><div class="pc_note pc_note_danger"><span>✕</span><div>' + PC.escape(PC.errText(e)) + '</div></div>';
    var b = PC.h('button', 'btn btn-secondary btn-sm', '↻ Try again'); b.type = 'button';
    b.addEventListener('click', retry); box.appendChild(b);
    container.appendChild(box);
  }

  /* ================================================= Dashboard */
  PC.clientActions['pc_dashboard'] = async function (root, params, action) {
    root.innerHTML = '';
    var wrap = PC.h('div', 'pc_dash o_content_anim');
    root.appendChild(wrap);
    var s = PC.session || {};
    wrap.innerHTML =
      '<div class="pc_page_head"><div><h2>Welcome back, ' + PC.escape(s.name || 'there') + ' 👋</h2>' +
      '<p>Signed in as <b>' + PC.escape(s.role_label || 'User') + '</b> · Onboarding &amp; customer acquisition control centre. ' +
      'Track every onboarding through Legal, CS and Finance, monitor the pipeline and jump into your most-used actions.</p></div>' +
      '<div><button type="button" class="btn btn-secondary btn-sm" id="pc_dash_refresh">↻ Refresh</button></div></div>' +
      '<div class="pc_kpi_grid" id="pc_dash_kpis">' + ['Loading pipeline…'].map(function (t) { return '<div class="pc_kpi"><span class="k_label">Loading</span><span class="k_value">…</span><span class="k_sub">Fetching KPIs</span></div>'; }).join('') + '</div>' +
      '<div class="pc_dash_grid"><div id="pc_dash_left"><div class="pc_card"><h3>Onboarding Pipeline</h3><div id="pc_dash_pipeline" class="muted">Loading pipeline…</div></div></div>' +
      '<div id="pc_dash_right"><div class="pc_card"><h3>Recent Activity</h3><div id="pc_dash_activity" class="pc_activity_mini muted">Loading activity…</div></div>' +
      '<div class="pc_card"><h3>Quick Actions</h3><div class="pc_quick_actions" id="pc_dash_quick"></div></div></div></div>';

    var kpisEl = wrap.querySelector('#pc_dash_kpis');
    var pipeEl = wrap.querySelector('#pc_dash_pipeline');
    var actEl = wrap.querySelector('#pc_dash_activity');
    var quickEl = wrap.querySelector('#pc_dash_quick');

    function renderQuick() {
      var acts = (PC.session && PC.session.actions) || {};
      var items = [
        ['padcareone.action_customer_wizard', '＋ New Customer', 'btn-primary'],
        ['padcareone.action_so_wizard', '＋ New Sales Order', 'btn-primary'],
        ['padcareone.action_onboardings', '📋 Onboardings', 'btn-secondary'],
        ['padcareone.action_customers', '🏢 Customer Master', 'btn-secondary'],
        ['padcareone.action_sale_orders', '🛒 Sales Order Master', 'btn-secondary'],
        ['padcareone.action_ceo_inbox', '⚖ CEO Exception Requests', 'btn-secondary'],
        ['padcareone.action_activity', '🕘 Activity', 'btn-secondary'],
        ['padcareone.action_demo', '🧪 Demo Data', 'btn-secondary'],
      ].filter(function (it) { return !!acts[it[0]]; });
      if (!items.length) { quickEl.innerHTML = '<div class="muted small">No actions available for your role.</div>'; return; }
      quickEl.innerHTML = '';
      items.forEach(function (it) {
        var b = PC.h('button', 'btn btn-sm ' + it[2], it[1]); b.type = 'button';
        b.addEventListener('click', function () { PC.openAction(it[0]); });
        quickEl.appendChild(b);
      });
    }
    renderQuick();

    async function load() {
      var kpiDefs = [
        { key: 'legal', cls: 'c_legal', label: 'In Legal', sub: 'Awaiting Legal approval', domain: [['stage', '=', 'legal']], title: 'Onboardings · Legal' },
        { key: 'cs', cls: 'c_cs', label: 'In CS Team', sub: 'Awaiting CS verification', domain: [['stage', '=', 'cs']], title: 'Onboardings · CS Team' },
        { key: 'finance', cls: 'c_fin', label: 'In Finance', sub: 'Awaiting Finance approval', domain: [['stage', '=', 'finance']], title: 'Onboardings · Finance Team' },
        { key: 'done', cls: 'c_done', label: 'Completed', sub: 'Fully onboarded customers', domain: [['stage', '=', 'done']], title: 'Onboardings · Completed' },
      ];
      var reqs = [
        PC.api.searchCount('padcare.onboarding', kpiDefs[0].domain),
        PC.api.searchCount('padcare.onboarding', kpiDefs[1].domain),
        PC.api.searchCount('padcare.onboarding', kpiDefs[2].domain),
        PC.api.searchCount('padcare.onboarding', kpiDefs[3].domain),
        PC.api.searchCount('padcare.exception', [['status', '=', 'pending']]),
        PC.api.searchRead('padcare.onboarding', [], ['id', 'name', 'customer_id', 'sale_order_id', 'stage'], { order: 'id desc', limit: 200 }),
        PC.callKw('mail.message', 'get_activity', [], { limit: 12 }),
      ];
      var res = await Promise.allSettled(reqs);
      var val = function (i, d) { return res[i].status === 'fulfilled' ? res[i].value : d; };
      var counts = [val(0, 0), val(1, 0), val(2, 0), val(3, 0)];
      var pendingExc = val(4, null);
      var onbs = val(5, []);

      var kHtml = '';
      kpiDefs.forEach(function (d, i) {
        kHtml += '<button type="button" class="pc_kpi ' + d.cls + '" data-kpi="' + d.key + '" title="Open ' + PC.escape(d.title) + '"><span class="k_label">' + PC.escape(d.label) + '</span>' +
          '<span class="k_value">' + PC.escape(String(counts[i] === null || counts[i] === undefined ? '—' : counts[i])) + '</span><span class="k_sub">' + PC.escape(d.sub) + '</span></button>';
      });
      kHtml += '<button type="button" class="pc_kpi c_exc" data-kpi="exc" title="Open pending CEO exceptions"><span class="k_label">Pending CEO Exceptions</span>' +
        '<span class="k_value">' + PC.escape(pendingExc === null || pendingExc === undefined ? '—' : String(pendingExc)) + '</span><span class="k_sub">Awaiting CEO decision</span></button>';
      kpisEl.innerHTML = kHtml;
      Array.prototype.forEach.call(kpisEl.querySelectorAll('[data-kpi]'), function (b) {
        b.addEventListener('click', function () {
          var k = b.getAttribute('data-kpi');
          if (k === 'exc') {
            if (PC.session && PC.session.actions && PC.session.actions['padcareone.action_ceo_inbox']) { PC.openAction('padcareone.action_ceo_inbox'); return; }
            if (PC.openAdhocList) PC.openAdhocList('padcare.onboarding', [['stage', '!=', 'done']], 'Active Onboardings');
            return;
          }
          var d = kpiDefs.find(function (x) { return x.key === k; });
          if (d && PC.openAdhocList) PC.openAdhocList('padcare.onboarding', d.domain, d.title);
        });
      });

      if (res[5].status !== 'fulfilled') {
        pipeEl.innerHTML = '<div class="pc_note pc_note_danger"><span>✕</span><div>' + PC.escape(PC.errText(res[5].reason)) + '</div></div>';
      } else {
        var stages = [
          { key: 'legal', label: 'Legal' }, { key: 'cs', label: 'CS Team' }, { key: 'finance', label: 'Finance Team' }, { key: 'done', label: 'Completed' },
        ];
        var pHtml = '<div class="pc_pipeline">';
        stages.forEach(function (st) {
          var items = (onbs || []).filter(function (o) { return o.stage === st.key; });
          pHtml += '<div class="pc_pipe_col"><div class="pipe_head">' + PC.escape(st.label) + ' <span class="badge badge-neutral">' + items.length + '</span></div>';
          if (!items.length) pHtml += '<div class="small muted" style="padding:6px 2px">Nothing here right now.</div>';
          items.forEach(function (o) {
            pHtml += '<button type="button" class="pc_pipe_card" data-onb="' + o.id + '"><b>' + PC.escape(m2oName(o.customer_id, o.name)) + '</b>' +
              '<span>' + PC.escape(o.name || '') + ' · ' + PC.escape(o.sale_order_id ? m2oName(o.sale_order_id) : '') + '</span></button>';
          });
          pHtml += '</div>';
        });
        pHtml += '</div>';
        pipeEl.innerHTML = pHtml;
        Array.prototype.forEach.call(pipeEl.querySelectorAll('[data-onb]'), function (b) {
          b.addEventListener('click', function () { PC.openRecord('padcare.onboarding', parseInt(b.getAttribute('data-onb'), 10)); });
        });
        if (!(onbs || []).length) pipeEl.innerHTML += '<div class="pc_attach_empty">No onboarding records yet. Start one from a submitted Sales Order.</div>';
      }

      if (res[6].status !== 'fulfilled') {
        actEl.innerHTML = '<div class="small muted">Activity feed unavailable: ' + PC.escape(PC.errText(res[6].reason)) + '</div>';
      } else {
        var msgs = res[6].value || [];
        if (!msgs.length) actEl.innerHTML = '<div class="small muted">No activity yet. Chatter notes, field changes and approvals will appear here.</div>';
        else {
          actEl.innerHTML = msgs.map(function (m) {
            var ttl = m.title || (m.subtype === 'tracking' ? 'Field changes' : (m.body ? snippet(m.body, 90) : (STAGE_LABEL[m.subtype] || 'Activity')));
            var meta = [m.author_role, m.record_name || '', PC.fmtDateTime(m.date)].filter(Boolean).join(' · ');
            return '<button type="button" class="pc_activity_item" data-model="' + PC.escape(m.model || '') + '" data-rid="' + PC.escape(m.res_id || '') + '">' +
              '<span class="ttl">' + PC.escape(snippet(ttl, 96)) + '</span><span class="meta">' + PC.escape(meta) + '</span></button>';
          }).join('');
          Array.prototype.forEach.call(actEl.querySelectorAll('.pc_activity_item'), function (b) {
            b.addEventListener('click', function () { openRecordSafe(b.getAttribute('data-model'), parseInt(b.getAttribute('data-rid'), 10) || 0); });
          });
        }
      }
    }

    wrap.querySelector('#pc_dash_refresh').addEventListener('click', function () {
      load().catch(function (e) { errorCard(wrap, e, function () { PC.openAction('padcareone.action_dashboard'); }); });
    });
    try { await load(); } catch (e) {
      if (PC._handleAuthError && PC._handleAuthError(e, e && e.status)) return;
      errorCard(wrap, e, function () { PC.openAction('padcareone.action_dashboard'); });
    }
  };

  /* ================================================= CEO Exception Requests */
  PC.clientActions['pc_ceo_inbox'] = async function (root, params, action) {
    root.innerHTML = '';
    var wrap = PC.h('div', 'o_content_anim');
    root.appendChild(wrap);
    wrap.innerHTML =
      '<div class="pc_page_head"><div><h2>⚖ CEO Exception Requests</h2><p>Stage requirements that the Onboarding, Legal, CS or Finance teams cannot meet are escalated here. ' +
      'Approving a request waives the non-critical requirements for that stage; rejecting it keeps every requirement in force. ' +
      'Only the CEO can decide these requests.</p></div>' +
      '<div><button type="button" class="btn btn-secondary btn-sm" id="pc_exc_refresh">↻ Refresh</button></div></div>' +
      '<div id="pc_exc_body"><div class="pc_card muted">Loading exception requests…</div></div>';

    var bodyEl = wrap.querySelector('#pc_exc_body');
    var FIELDS = ['id', 'onboarding_id', 'stage', 'status', 'reason', 'requested_by_id', 'requested_at', 'decided_by_id', 'decided_at', 'ceo_remark', 'onboarding_name', 'customer_name'];
    var busy = false;

    function reqMeta(exc) {
      return 'Requested by <b>' + PC.escape(m2oName(exc.requested_by_id, 'System')) + '</b> · ' + PC.escape(PC.fmtDateTime(exc.requested_at));
    }
    function decidedMeta(exc) {
      return 'Decided by <b>' + PC.escape(m2oName(exc.decided_by_id, 'CEO')) + '</b> · ' + PC.escape(PC.fmtDateTime(exc.decided_at));
    }

    function pendingHtml(list) {
      return list.map(function (exc) {
        return '<div class="pc_exc_card" data-exc="' + exc.id + '">' +
          '<div class="exc_top"><span class="exc_title">' + PC.escape(exc.onboarding_name || m2oName(exc.onboarding_id, 'Onboarding')) + ' · ' + PC.escape(exc.customer_name || '') + '</span>' +
          '<span class="badge badge-warn">' + PC.escape(STAGE_LABEL[exc.stage] || exc.stage) + ' · Pending CEO decision</span></div>' +
          '<div class="exc_reason">' + PC.escape(exc.reason || '') + '</div>' +
          '<div class="pc_exc_meta">' + reqMeta(exc) + '</div>' +
          '<div class="exc_actions"><textarea rows="2" placeholder="Remark for the team (optional)…" aria-label="CEO remark"></textarea>' +
          '<button type="button" class="btn btn-success btn-sm" data-decide="approve">✓ Approve exception</button>' +
          '<button type="button" class="btn btn-danger btn-sm" data-decide="reject">✕ Reject</button></div>' +
          '</div>';
      }).join('');
    }
    function decidedHtml(list) {
      if (!list.length) return '<div class="pc_attach_empty">No decided requests yet.</div>';
      return list.slice(0, 25).map(function (exc) {
        var cls = exc.status === 'approved' ? 'badge-good' : (exc.status === 'rejected' ? 'badge-bad' : 'badge-neutral');
        var label = exc.status === 'approved' ? '✓ Approved' : (exc.status === 'rejected' ? '✕ Rejected' : 'Withdrawn');
        return '<div class="pc_exc_card decided"><div class="exc_top"><span class="exc_title">' + PC.escape(exc.onboarding_name || m2oName(exc.onboarding_id, 'Onboarding')) + ' · ' + PC.escape(exc.customer_name || '') + '</span>' +
          '<span class="badge badge-neutral">' + PC.escape(STAGE_LABEL[exc.stage] || exc.stage) + '</span> <span class="badge ' + cls + '">' + label + '</span></div>' +
          '<div class="exc_reason">' + PC.escape(exc.reason || '') + '</div>' +
          '<div class="pc_exc_meta">' + reqMeta(exc) + '</div>' +
          (exc.decided_at ? '<div class="pc_exc_meta">' + (exc.status === 'cancelled' ? 'Withdrawn by the requester on <b>' + PC.escape(PC.fmtDateTime(exc.decided_at)) + '</b>' : decidedMeta(exc)) + '</div>' : '') +
          (exc.ceo_remark ? '<div class="pc_exc_meta"><b>CEO remark:</b> ' + PC.escape(exc.ceo_remark) + '</div>' : '') + '</div>';
      }).join('');
    }

    function bind(list) {
      Array.prototype.forEach.call(bodyEl.querySelectorAll('.pc_exc_card[data-exc]'), function (card) {
        var id = parseInt(card.getAttribute('data-exc'), 10);
        var exc = list.find(function (x) { return x.id === id; });
        var ta = card.querySelector('textarea');
        Array.prototype.forEach.call(card.querySelectorAll('[data-decide]'), function (btn) {
          btn.addEventListener('click', async function () {
            if (busy) return;
            var decision = btn.getAttribute('data-decide');
            var remark = (ta.value || '').trim();
            if (decision === 'reject') {
              var ok = await PC.confirm('Reject exception request?', 'The ' + (STAGE_LABEL[exc.stage] || exc.stage) + ' team will need to meet every requirement (or request a new exception) before this stage can be approved.' + (remark ? '\n\nRemark: ' + remark : ''), 'Reject request', { danger: true });
              if (!ok) return;
            }
            busy = true;
            Array.prototype.forEach.call(card.querySelectorAll('button'), function (x) { x.disabled = true; });
            try {
              await PC.callKw('padcare.exception', 'action_decide', [[id]], { decision: decision, remark: remark });
              PC.toast(decision === 'approve' ? 'Exception approved for ' + (STAGE_LABEL[exc.stage] || exc.stage) + '.' : 'Exception rejected.', decision === 'approve' ? 'good' : 'info', 3200);
              busy = false;
              await load();
            } catch (e) { busy = false; PC.showError(e); await load(); }
          });
        });
      });
    }

    async function load() {
      try {
        var list = await PC.api.searchRead('padcare.exception', [], FIELDS, { order: 'id desc', limit: 300 });
        list = list || [];
        var pending = list.filter(function (e) { return e.status === 'pending'; });
        var decided = list.filter(function (e) { return e.status !== 'pending'; });
        var html = '<h3 style="margin:2px 0 10px;font-size:15px">Pending decisions <span class="badge badge-warn">' + pending.length + '</span></h3>';
        html += pending.length ? pendingHtml(pending) : '<div class="pc_note pc_note_success"><span>✓</span><div>No exception requests are waiting for your decision.</div></div>';
        html += '<h3 style="margin:22px 0 10px;font-size:15px">Decided requests <span class="badge badge-neutral">' + decided.length + '</span></h3>' + decidedHtml(decided);
        bodyEl.innerHTML = html;
        bind(list);
      } catch (e) {
        if (PC._handleAuthError && PC._handleAuthError(e, e && e.status)) return;
        errorCard(bodyEl, e, function () { PC.openAction('padcareone.action_ceo_inbox'); });
      }
    }
    wrap.querySelector('#pc_exc_refresh').addEventListener('click', load);
    await load();
  };

  /* ================================================= Activity */
  PC.clientActions['pc_activity'] = async function (root, params, action) {
    root.innerHTML = '';
    var wrap = PC.h('div', 'o_content_anim');
    root.appendChild(wrap);
    wrap.innerHTML =
      '<div class="pc_page_head"><div><h2>🕘 Activity</h2><p>Every tracked field change, workflow log, internal note and message across the records you can access — newest first.</p></div>' +
      '<div><button type="button" class="btn btn-secondary btn-sm" id="pc_act_refresh">↻ Refresh</button></div></div>' +
      '<div class="pc_card"><div class="pc_activity_feed" id="pc_act_feed"><div class="muted">Loading activity…</div></div></div>';
    var feed = wrap.querySelector('#pc_act_feed');
    var KIND_ICON = { good: '✓', warn: '⚠', bad: '✕', info: 'ℹ' };

    function rowHtml(m) {
      var isLog = m.subtype === 'log', isTrack = m.subtype === 'tracking';
      var isMsg = m.subtype === 'message';
      var ttl, detail = '', icon = '💬';
      if (isLog) {
        icon = '<span style="display:inline-flex;width:28px;height:28px;border-radius:50%;align-items:center;justify-content:center;background:' + (m.kind === 'good' ? '#e5f4e8' : m.kind === 'bad' ? '#fdeaea' : m.kind === 'warn' ? '#fff4e0' : '#e8f1fb') + '">' + (KIND_ICON[m.kind] || 'ℹ') + '</span>';
        ttl = m.title || 'Record update';
        detail = m.detail || '';
        if (!detail && m.body) detail = m.body;
      } else if (isTrack) {
        icon = '✎';
        ttl = 'Field changes';
        detail = (m.tracking_ids || []).map(function (t) {
          return (t.field_desc || t.field_name) + ': ' + (t.old_value_char || '—') + ' → ' + (t.new_value_char || '—');
        }).join(' · ');
      } else {
        icon = m.audience === 'external' ? '✉' : '💬';
        ttl = m.body || (isMsg ? 'Message' : 'Internal note');
        if (isMsg) detail = 'To: ' + (m.recipient_name || 'recipient') + (m.recipient_role ? ' (' + m.recipient_role + ')' : '') + (m.recipient_email ? ' · ' + m.recipient_email : '');
      }
      var metaParts = [m.author_role || (isLog ? 'System' : ''), m.record_name || '', PC.fmtDateTime(m.date)].filter(Boolean);
      return '<button type="button" class="pc_activity_row" data-model="' + PC.escape(m.model || '') + '" data-rid="' + PC.escape(m.res_id || '') + '">' +
        '<span class="ttl">' + icon + ' ' + PC.escape(snippet(ttl, 150)) + '</span>' +
        (detail ? '<span class="detail">' + PC.escape(snippet(detail, 240)) + '</span>' : '') +
        '<span class="meta">' + PC.escape(metaParts.join(' · ')) + '</span></button>';
    }
    async function load() {
      try {
        var msgs = await PC.callKw('mail.message', 'get_activity', [], { limit: 120 });
        msgs = msgs || [];
        if (!msgs.length) { feed.innerHTML = '<div class="pc_attach_empty">No activity yet. Post a note on any record or run a workflow action to see it here.</div>'; return; }
        feed.innerHTML = msgs.map(rowHtml).join('');
        Array.prototype.forEach.call(feed.querySelectorAll('.pc_activity_row'), function (b) {
          b.addEventListener('click', function () { openRecordSafe(b.getAttribute('data-model'), parseInt(b.getAttribute('data-rid'), 10) || 0); });
        });
      } catch (e) {
        if (PC._handleAuthError && PC._handleAuthError(e, e && e.status)) return;
        errorCard(feed, e, function () { PC.openAction('padcareone.action_activity'); });
      }
    }
    wrap.querySelector('#pc_act_refresh').addEventListener('click', load);
    await load();
  };

  /* ================================================= Demo Data */
  PC.clientActions['pc_demo'] = async function (root, params, action) {
    root.innerHTML = '';
    var wrap = PC.h('div', 'o_content_anim');
    root.appendChild(wrap);
    var STATS = [
      ['padcare.logo', 'Logos'], ['padcare.ifm', 'Client IFMs'], ['padcare.address', 'Addresses'], ['padcare.product', 'Products'],
      ['padcare.agreement', 'Agreements'], ['padcare.customer', 'Customers'], ['padcare.sale.order', 'Sales Orders'],
      ['padcare.onboarding', 'Onboardings'], ['padcare.exception', 'Exception requests'],
    ];
    wrap.innerHTML =
      '<div class="pc_page_head"><div><h2>🧪 Demo Data</h2><p>PadCareOne ERP ships with a seeded demo data set for all stages of the onboarding workflow. ' +
      'Use <b>Reset demo data</b> to wipe business records and restore the original seed. Users, groups, ACLs, sessions and API keys are kept.</p></div></div>' +
      '<div class="pc_card"><h3>Current business records</h3><div class="pc_demo_cards" id="pc_demo_stats"><div class="muted">Loading counts…</div></div>' +
      '<div class="pc_note pc_note_warn" style="margin-top:14px"><span>⚠</span><div>Resetting deletes <b>all</b> Logos, Client IFMs, Address Registry entries, Products, Agreements, Customers, Sales Orders, Onboardings, CEO exception requests, chatter messages and document attachments — including anything you created or edited — and restores the demo seed.</div></div>' +
      '<div class="o_inline_actions" style="margin-top:12px"><button type="button" class="btn btn-danger" id="pc_demo_reset">↺ Reset demo data</button>' +
      '<span class="small muted" id="pc_demo_note"></span></div></div>';

    var statsEl = wrap.querySelector('#pc_demo_stats');
    var resetBtn = wrap.querySelector('#pc_demo_reset');
    var noteEl = wrap.querySelector('#pc_demo_note');

    async function loadStats() {
      var res = await Promise.allSettled(STATS.map(function (s) { return PC.api.searchCount(s[0], []); }));
      statsEl.innerHTML = STATS.map(function (s, i) {
        var v = res[i].status === 'fulfilled' ? res[i].value : '—';
        return '<div class="pc_demo_stat"><b>' + PC.escape(String(v)) + '</b><span>' + PC.escape(s[1]) + '</span></div>';
      }).join('');
    }
    async function reset() {
      var ok = await PC.confirm('Reset demo data?', 'All business records, chatter messages and document attachments will be permanently deleted and the original demo data restored. Users, groups, ACLs, sessions and API keys are kept.\n\nThis cannot be undone.', 'Reset demo data', { danger: true });
      if (!ok) return;
      resetBtn.disabled = true; var old = resetBtn.textContent; resetBtn.textContent = 'Resetting…';
      try {
        var res = await PC.callKw('padcare.demo', 'reset_demo', [], {});
        var sum = (res && res.summary) || {};
        var parts = Object.keys(sum).map(function (k) { return k + ': ' + sum[k]; });
        PC.toast((res && res.message) || 'Demo data restored.', 'good', 4000);
        noteEl.textContent = '✔ ' + ((res && res.message) || 'Demo data restored.') + (parts.length ? ' (' + parts.join(', ') + ')' : '');
        await loadStats();
      } catch (e) { PC.showError(e); }
      finally { resetBtn.disabled = false; resetBtn.textContent = old; }
    }
    resetBtn.addEventListener('click', reset);
    try { await loadStats(); } catch (e) { if (!PC._handleAuthError || !PC._handleAuthError(e, e && e.status)) PC.showError(e); }
  };
})(window.PC);
