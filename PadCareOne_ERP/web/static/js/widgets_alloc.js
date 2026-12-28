/* PadCareOne ERP — Sales Order sub-site division editor (action_set_allocations). */
(function (PC) {
  'use strict';
  var W = PC.formWidgets = PC.formWidgets || {};

  W['pc-allocations'] = function (ctx) {
    var state = { rows: null, enabling: false, busy: false };

    function rec() { return ctx.form.record || {}; }
    function lines() { return rec().line_ids || []; }
    function editable() { return !!(ctx.resId && rec().state === 'submitted' && PC.hasGroup('padcareone.group_onboarding')); }
    function blank() { var l = lines()[0]; return { line_id: l ? l.id : '', site: '', qty: '' }; }
    function initRows() {
      var r = rec();
      state.rows = (r.allocation_ids || []).map(function (a) {
        return { line_id: a.line_id ? a.line_id[0] : (lines()[0] ? lines()[0].id : ''), site: a.site || '', qty: a.qty };
      });
      if (!state.rows.length) state.rows.push(blank());
      state.enabling = false;
      state.busy = false;
    }
    function lineName(id) {
      var l = lines().find(function (x) { return String(x.id) === String(id); });
      return l ? l.name : ('Line #' + id);
    }
    function lineOptions(cur) {
      var opts = lines().map(function (l) {
        return '<option value="' + l.id + '"' + (String(cur) === String(l.id) ? ' selected' : '') + '>' + PC.escape(l.name || ('Line #' + l.id)) + ' — qty ' + PC.escape(PC.num(l.qty)) + '</option>';
      }).join('');
      if (cur && !lines().some(function (l) { return String(l.id) === String(cur); })) opts = '<option value="' + PC.escape(cur) + '" selected>Unknown line #' + PC.escape(cur) + '</option>' + opts;
      return opts;
    }

    function summaryHtml() {
      var ls = lines(), rows = state.rows || [];
      return ls.map(function (l) {
        var alloc = rows.filter(function (r) { return String(r.line_id) === String(l.id); }).reduce(function (s, r) { return s + (Number(r.qty) || 0); }, 0);
        var ok = Math.abs(alloc - Number(l.qty || 0)) < 1e-6;
        return '<span class="badge ' + (ok ? 'badge-good' : 'badge-warn') + '">' + (ok ? '✓ ' : '! ') + PC.escape(l.name) + ': ' + PC.escape(PC.num(alloc)) + ' / ' + PC.escape(PC.num(l.qty)) + ' allocated</span>';
      }).join('');
    }

    function render() {
      var r = rec(), ed = editable(), enabled = !!r.subsite_enabled;
      var showEditor = ed && (enabled || state.enabling);
      var html = '';
      if (ed) {
        html += '<label class="o_checkbox_row" style="margin-bottom:8px"><input type="checkbox" id="pc_subsite_toggle"' + ((enabled || state.enabling) ? ' checked' : '') + '>' +
          '<span><b>Enable sub-site division</b> — split product quantities across multiple sites</span></label>';
      }
      if (showEditor) {
        html += '<div class="pc_note pc_note_info"><span>ℹ</span><div>Split each product line across two or more sites. Quantities per product line must add up <b>exactly</b> to the ordered quantity. Sites entered here become the available sites on the onboarding Legal tab.</div></div>';
        html += '<div class="pc_table_wrap"><table class="pc_table"><thead><tr><th>Product Line</th><th>Site</th><th class="num">Qty</th><th></th></tr></thead><tbody>';
        (state.rows || []).forEach(function (row, i) {
          html += '<tr data-alloc-row="' + i + '">' +
            '<td><select data-idx="' + i + '" data-k="line_id" aria-label="Product line">' + lineOptions(row.line_id) + '</select></td>' +
            '<td><input data-idx="' + i + '" data-k="site" value="' + PC.escape(row.site || '') + '" placeholder="Sub-site name, e.g. Pune — Baner" aria-label="Site"></td>' +
            '<td class="num"><input type="number" min="0" step="any" style="max-width:100px;text-align:right" data-idx="' + i + '" data-k="qty" value="' + PC.escape(row.qty) + '" aria-label="Allocated quantity"></td>' +
            '<td><button type="button" class="btn btn-sm btn-danger" data-alloc-remove="' + i + '" title="Remove row">✕</button></td></tr>';
        });
        html += '</tbody></table></div>';
        html += '<div id="pc_alloc_summary" class="pc_sync_row">' + summaryHtml() + '</div>';
        html += '<div class="o_inline_actions">' +
          '<button type="button" class="btn btn-secondary btn-sm" id="pc_alloc_add">+ Add row</button>' +
          '<button type="button" class="btn btn-primary btn-sm" id="pc_alloc_save">' + (state.busy ? 'Saving…' : '✓ Save allocations') + '</button>' +
          (enabled ? '<button type="button" class="btn btn-danger btn-sm" id="pc_alloc_disable">Disable division</button>' : '') +
          '</div>';
      } else if (enabled) {
        html += '<div class="pc_note pc_note_success"><span>✓</span><div>Sub-site division is enabled for this Sales Order' +
          (r.state !== 'submitted' ? ' — locked because the Sales Order is no longer in Submitted state.' : ' (read-only for your role).') + '</div></div>';
        var allocs = r.allocation_ids || [];
        html += '<div class="pc_table_wrap"><table class="pc_table"><thead><tr><th>Site</th><th>Product Line</th><th class="num">Qty</th></tr></thead><tbody>';
        allocs.forEach(function (a) {
          html += '<tr><td><b>' + PC.escape(a.site || '') + '</b></td><td>' + PC.escape(a.line_id ? (a.line_id[1] || '') : '') + '</td><td class="num">' + PC.escape(PC.num(a.qty)) + '</td></tr>';
        });
        html += '</tbody></table></div>';
        if (!allocs.length) html += '<div class="pc_attach_empty">No allocations saved yet.</div>';
      } else {
        html += '<div class="pc_attach_empty">Single-site order — sub-site division is not enabled.' +
          (ed ? ' Tick “Enable sub-site division” to split quantities across sites.' :
            (r.state === 'submitted' ? ' Only the Onboarding team can change sub-site division.' : ' The Sales Order is locked because onboarding has started.')) + '</div>';
      }
      ctx.holder.innerHTML = html;

      var toggle = ctx.holder.querySelector('#pc_subsite_toggle');
      if (toggle) toggle.addEventListener('change', async function () {
        if (state.busy) return;
        if (toggle.checked) {
          state.enabling = true;
          if (!state.rows || !state.rows.length) state.rows = [blank()];
          render();
        } else if (rec().subsite_enabled) {
          if (!(await PC.confirm('Disable sub-site division?', 'All saved allocation rows will be removed and the order returns to a single-site order.', 'Disable division', { danger: true }))) { render(); return; }
          state.busy = true;
          try {
            await PC.wAct(ctx, 'action_set_allocations', [], { enabled: false });
            PC.toast('Sub-site division disabled.', 'info', 2200);
            state.busy = false;
            await PC.reloadAfter(ctx);
          } catch (e) { state.busy = false; PC.showError(e); render(); }
        } else { state.enabling = false; render(); }
      });

      Array.prototype.forEach.call(ctx.holder.querySelectorAll('[data-alloc-row] [data-k]'), function (inp) {
        var handler = function () {
          var i = parseInt(inp.getAttribute('data-idx'), 10), k = inp.getAttribute('data-k');
          if (!state.rows || !state.rows[i]) return;
          state.rows[i][k] = inp.value;
          var sum = ctx.holder.querySelector('#pc_alloc_summary');
          if (sum) sum.innerHTML = summaryHtml();
        };
        inp.addEventListener('input', handler);
        inp.addEventListener('change', handler);
      });
      Array.prototype.forEach.call(ctx.holder.querySelectorAll('[data-alloc-remove]'), function (btn) {
        btn.addEventListener('click', function () {
          var i = parseInt(btn.getAttribute('data-alloc-remove'), 10);
          state.rows.splice(i, 1);
          if (!state.rows.length) state.rows.push(blank());
          render();
        });
      });
      var addBtn = ctx.holder.querySelector('#pc_alloc_add');
      if (addBtn) addBtn.addEventListener('click', function () {
        state.rows.push(blank());
        render();
      });
      var saveBtn = ctx.holder.querySelector('#pc_alloc_save');
      if (saveBtn) saveBtn.addEventListener('click', async function () {
        if (state.busy) return;
        var rows = (state.rows || []).map(function (row) {
          return {
            line_id: row.line_id ? parseInt(row.line_id, 10) : false,
            site: String(row.site || '').trim(),
            qty: row.qty === '' || row.qty === null || row.qty === undefined ? 0 : Number(row.qty),
          };
        });
        state.busy = true; render();
        try {
          await PC.wAct(ctx, 'action_set_allocations', [], { enabled: true, rows: rows });
          PC.toast('Sub-site allocations saved.', 'good', 2500);
          state.busy = false;
          await PC.reloadAfter(ctx);
        } catch (e) { state.busy = false; render(); PC.showError(e); }
      });
      var disBtn = ctx.holder.querySelector('#pc_alloc_disable');
      if (disBtn) disBtn.addEventListener('click', async function () {
        if (state.busy) return;
        if (!(await PC.confirm('Disable sub-site division?', 'All saved allocation rows will be removed and the order returns to a single-site order.', 'Disable division', { danger: true }))) return;
        state.busy = true;
        try {
          await PC.wAct(ctx, 'action_set_allocations', [], { enabled: false });
          PC.toast('Sub-site division disabled.', 'info', 2200);
          state.busy = false;
          await PC.reloadAfter(ctx);
        } catch (e) { state.busy = false; PC.showError(e); render(); }
      });
    }

    initRows();
    render();
    ctx.holder._pcReload = function () { initRows(); render(); };
  };
})(window.PC);
