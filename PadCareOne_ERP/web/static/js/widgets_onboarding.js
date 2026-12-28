/* PadCareOne ERP — onboarding approval & CEO exception widgets. */
(function (PC) {
  'use strict';
  var W = PC.formWidgets = PC.formWidgets || {};
  var STAGE_LABEL = { legal: 'Legal', cs: 'CS Team', finance: 'Finance Team' };
  var EXC_FIELD = { legal: 'legal_exception', cs: 'cs_exception', finance: 'fin_exception' };

  function canRole(stage) {
    return PC.hasGroup('padcareone.group_onboarding') || PC.hasGroup('padcareone.group_' + stage);
  }
  function fmt(v) { return v ? PC.fmtDateTime(v) : '—'; }

  async function requestException(ctx, stage) {
    var reason = await PC.prompt('Request CEO exception — ' + STAGE_LABEL[stage], 'Why is this exception needed?',
      { placeholder: 'Explain which requirement is missing and why the CEO should waive it (at least 5 characters)…', okLabel: 'Send to CEO', hint: 'The CEO will Approve or Reject this request from the CEO Exception Requests inbox. Approval is blocked while it is pending.' });
    if (reason === null) return;
    reason = String(reason).trim();
    if (reason.length < 5) { PC.toast('Describe the exception reason (at least 5 characters) before sending it to the CEO.', 'warn'); return; }
    try {
      await PC.wAct(ctx, 'action_request_exception', [], { stage: stage, reason: reason });
      PC.toast('Exception request sent to the CEO for ' + STAGE_LABEL[stage] + '.', 'good');
      await PC.reloadAfter(ctx);
    } catch (e) { PC.showError(e); }
  }

  async function withdrawException(ctx, stage) {
    if (!(await PC.confirm('Withdraw exception request?', 'The pending CEO exception request will be cancelled. You can request a new exception later.', 'Withdraw', { danger: true }))) return;
    try {
      await PC.wAct(ctx, 'action_withdraw_exception', [], { stage: stage });
      PC.toast('Exception request withdrawn.', 'info');
      await PC.reloadAfter(ctx);
    } catch (e) { PC.showError(e); }
  }

  /* ------------------------------------------------ CEO exception box */
  W['pc-exception'] = function (ctx) {
    var stage = ctx.attrs.stage || 'legal';
    var excField = EXC_FIELD[stage] || 'legal_exception';

    function render() {
      var rec = ctx.form.record || {};
      var exc = rec[excField] || {};
      var status = exc.status || 'none';
      var active = rec.stage === stage;
      var approved = !!rec[stage + '_approved'];
      var role = canRole(stage);
      var canRequest = active && role && !approved && !!(rec.id || ctx.form.resId);
      var html = '';

      if (status === 'pending') {
        html += '<div class="pc_exc_box pending"><div class="pc_exc_head"><span>⏳ CEO exception requested</span>' +
          '<span class="badge badge-warn">Pending CEO decision</span></div>' +
          '<div style="font-size:12.8px;white-space:pre-wrap">' + PC.escape(exc.reason || '') + '</div>' +
          '<div class="pc_exc_meta">Requested by ' + PC.escape(exc.requested_by || '—') + ' on ' + PC.escape(fmt(exc.requested_at)) + '</div>' +
          '<div class="pc_exc_meta">Approval of this stage is blocked until the CEO approves or rejects the request.</div>' +
          (canRequest ? '<div class="o_inline_actions"><button type="button" class="btn btn-secondary btn-sm" id="pc_exc_withdraw">Withdraw request</button></div>' : '') +
          '</div>';
      } else if (status === 'approved') {
        html += '<div class="pc_exc_box approved"><div class="pc_exc_head"><span>✅ CEO exception approved</span>' +
          '<span class="badge badge-good">Approved</span></div>' +
          '<div style="font-size:12.8px;white-space:pre-wrap">' + PC.escape(exc.reason || '') + '</div>' +
          '<div class="pc_exc_meta">Requested by ' + PC.escape(exc.requested_by || '—') + ' on ' + PC.escape(fmt(exc.requested_at)) + '</div>' +
          '<div class="pc_exc_meta">Decided by ' + PC.escape(exc.decided_by || 'CEO') + ' on ' + PC.escape(fmt(exc.decided_at)) + '</div>' +
          (exc.ceo_remark ? '<div class="pc_exc_meta"><b>CEO remark:</b> ' + PC.escape(exc.ceo_remark) + '</div>' : '') +
          '</div>';
      } else if (status === 'rejected') {
        html += '<div class="pc_exc_box rejected"><div class="pc_exc_head"><span>✕ CEO exception rejected</span>' +
          '<span class="badge badge-bad">Rejected</span></div>' +
          '<div style="font-size:12.8px;white-space:pre-wrap">' + PC.escape(exc.reason || '') + '</div>' +
          '<div class="pc_exc_meta">Requested by ' + PC.escape(exc.requested_by || '—') + ' on ' + PC.escape(fmt(exc.requested_at)) + '</div>' +
          '<div class="pc_exc_meta">Decided by ' + PC.escape(exc.decided_by || 'CEO') + ' on ' + PC.escape(fmt(exc.decided_at)) + '</div>' +
          (exc.ceo_remark ? '<div class="pc_exc_meta"><b>CEO remark:</b> ' + PC.escape(exc.ceo_remark) + '</div>' : '') +
          (canRequest ? '<div class="pc_exc_meta">The requirements above must be met, or a new exception request sent.</div>' +
            '<div class="o_inline_actions"><button type="button" class="btn btn-secondary btn-sm" id="pc_exc_request">Request CEO exception again</button></div>' : '') +
          '</div>';
      } else if (status === 'cancelled') {
        if (canRequest) {
          html += '<div class="pc_exc_box"><div class="pc_exc_head"><span>CEO exception</span><span class="badge badge-neutral">Previous request withdrawn</span></div>' +
            '<div class="pc_exc_meta">' + PC.escape(exc.reason || '') + '</div>' +
            '<div class="o_inline_actions"><button type="button" class="btn btn-secondary btn-sm" id="pc_exc_request">Request CEO exception</button></div></div>';
        }
      } else if (canRequest) {
        html += '<div class="pc_exc_box"><div class="pc_exc_head"><span>Need a CEO exception?</span></div>' +
          '<div style="font-size:12.7px;color:#5a5262">If a ' + STAGE_LABEL[stage] + ' requirement cannot be met, send an exception request to the CEO. ' +
          'This stage can only be approved after the CEO approves the request in the CEO Exception Requests inbox.</div>' +
          '<div class="o_inline_actions"><button type="button" class="btn btn-secondary btn-sm" id="pc_exc_request">Request CEO exception</button></div></div>';
      }
      ctx.holder.innerHTML = html;
      var rb = ctx.holder.querySelector('#pc_exc_request');
      if (rb) rb.addEventListener('click', function () { requestException(ctx, stage); });
      var wb = ctx.holder.querySelector('#pc_exc_withdraw');
      if (wb) wb.addEventListener('click', function () { withdrawException(ctx, stage); });
    }
    render();
    ctx.holder._pcReload = render;
  };

  /* ------------------------------------------------ stage approval box */
  function previewValues(rec) {
    var out = {};
    Object.keys(rec || {}).forEach(function (k) {
      if (k.indexOf('legal_') === 0 || k.indexOf('cs_') === 0 || k.indexOf('fin_') === 0) out[k] = rec[k];
    });
    return out;
  }

  W['pc-approval'] = function (ctx) {
    var stage = ctx.attrs.stage || 'legal';
    var label = STAGE_LABEL[stage] || stage;
    var excField = EXC_FIELD[stage] || 'legal_exception';
    var state = { data: null, error: null, busy: false, preview: false };
    var previewTimer = null;

    function render() {
      var rec = ctx.form.record || {};
      var active = rec.stage === stage;
      var approved = !!rec[stage + '_approved'];
      var role = canRole(stage);
      var exc = rec[excField] || {};
      var pendingExc = exc.status === 'pending';
      var html = '<div class="pc_approval_box"><div class="pc_approval_head"><h4>' + label + ' Approval</h4>';
      html += approved ? '<span class="badge badge-good">✓ Approved</span>' : (active ? '<span class="badge badge-info">Active stage</span>' : '<span class="badge badge-neutral">Locked</span>');
      html += '</div>';

      if (approved) {
        html += '<div class="pc_note pc_note_success" style="margin:8px 0"><span>✓</span><div>' + label + ' was approved by <b>' +
          PC.escape(rec[stage + '_approved_by_id'] ? rec[stage + '_approved_by_id'][1] : '—') + '</b> on ' + PC.escape(fmt(rec[stage + '_approved_on'])) + '.</div></div>';
      }
      if (state.error) {
        html += '<div class="pc_note pc_note_warn"><span>⚠</span><div>Unable to load the live checklist: ' + PC.escape(state.error) + '</div></div>';
      }
      if (state.data && !approved) {
        var errors = ((state.data.errors || {})[stage]) || [];
        var waived = !!(state.data.waived || {})[stage];
        html += '<div class="small muted" style="margin-bottom:2px">Live requirements checklist</div><ul class="pc_checklist">';
        if (errors.length) errors.forEach(function (e) { html += '<li class="miss"><span class="mark">✗</span><span>' + PC.escape(e) + '</span></li>'; });
        else html += '<li class="ok"><span class="mark">✓</span><span>All ' + PC.escape(label) + ' requirements are met.</span></li>';
        html += '</ul>';
        if (waived) html += '<div class="pc_note pc_note_info" style="margin:6px 0"><span>ℹ</span><div>A CEO exception is approved for this stage — non-critical missing items are waived. Only the remaining critical items above still apply.</div></div>';
        if (state.preview && ctx.form.dirty && ctx.form.dirty.size) {
          html += '<div class="pc_note pc_note_info" style="margin:6px 0"><span>✎</span><div>Preview includes <b>' + ctx.form.dirty.size + ' unsaved change' + (ctx.form.dirty.size > 1 ? 's' : '') + '</b>. Clicking Approve saves them first, then runs the final server-side validation.</div></div>';
        }
      }
      if (!approved && active && pendingExc) {
        html += '<div class="pc_note pc_note_warn" style="margin:6px 0"><span>⏳</span><div>A CEO exception request is pending. Approval is blocked until the CEO approves or rejects it (or the request is withdrawn).</div></div>';
      }
      if (!approved && active && role && !pendingExc) {
        var hasErrors = state.data ? (((state.data.errors || {})[stage]) || []).length > 0 : true;
        var disabled = hasErrors || state.busy || !state.data;
        html += '<div class="o_inline_actions"><button type="button" class="btn btn-primary" id="pc_approve_btn"' + (disabled ? ' disabled' : '') + '>' +
          (state.busy ? 'Approving…' : '✓ Approve ' + label) + '</button>' +
          (hasErrors ? '<span class="small muted">Resolve every checklist item (or get a CEO exception approved) to enable approval.</span>' : '') + '</div>';
      } else if (!approved && active && !role) {
        html += '<div class="small muted">Only the Onboarding team or the ' + PC.escape(label) + ' can approve this stage.</div>';
      } else if (!approved && !active) {
        html += '<div class="small muted">This stage unlocks automatically after the previous team approves.</div>';
      }
      html += '</div>';
      ctx.holder.innerHTML = html;
      var btn = ctx.holder.querySelector('#pc_approve_btn');
      if (btn) btn.addEventListener('click', approve);
    }

    async function approve() {
      if (state.busy) return;
      state.busy = true; render();
      try {
        if (ctx.form.dirty && ctx.form.dirty.size) {
          await ctx.form.save();
          if (ctx.form.dirty && ctx.form.dirty.size) { state.busy = false; render(); return; }
        }
        var res = await PC.wAct(ctx, 'action_approve', [], { stage: stage });
        var msg = label + ' approved.';
        if (res && res.ok) {
          if (res.agreement_code) {
            msg = 'Legal approved · ' + (res.agreement_code ? 'agreement ' + res.agreement_code : 'agreement generated');
            if (res.agreement_name) msg += ' created.';
          } else if (res.stage === 'finance') msg = 'CS Team approved — Finance Team stage unlocked.';
          else if (res.stage === 'done') msg = 'Finance approved — onboarding completed! 🎉';
        }
        PC.toast(msg, 'good', 4500);
        state.busy = false; state.preview = false;
        await PC.reloadAfter(ctx);
      } catch (e) { state.busy = false; render(); PC.showError(e); }
    }

    async function load() {
      if (!ctx.resId || state.busy) { render(); return; }
      try {
        state.data = await PC.wAct(ctx, 'get_checklists');
        state.error = null; state.preview = false;
      } catch (e) { state.error = PC.errText(e); }
      render();
    }

    function schedulePreview() {
      if (!ctx.resId || ctx.form.isNew || state.busy) return;
      var rec = ctx.form.record || {};
      if (rec.stage !== stage || rec[stage + '_approved'] || !canRole(stage)) return;
      clearTimeout(previewTimer);
      previewTimer = setTimeout(async function () {
        if (ctx.form._destroyed || !ctx.holder.isConnected || state.busy) return;
        try {
          var data = await PC.wAct(ctx, 'get_checklists', [], { vals: previewValues(ctx.form.record) });
          if (ctx.form._destroyed || !ctx.holder.isConnected || state.busy) return;
          state.data = data; state.error = null; state.preview = true;
        } catch (e) { state.error = PC.errText(e); }
        render();
      }, 320);
    }

    render();
    load();
    if (ctx.form.addChangeHook) ctx.form.addChangeHook(schedulePreview);
    ctx.holder._pcReload = load;
  };
})(window.PC);
