/* PadCareOne ERP — Sales Order order-lines editor (one2many add / update / remove). */
(function (PC) {
  'use strict';
  var W = PC.formWidgets = PC.formWidgets || {};

  W['pc-so-lines'] = function (ctx) {
    var state = { billing: [], products: [], loaded: false, booting: null, busy: false };

    function ensureMeta() {
      if (state.loaded) return Promise.resolve();
      if (state.booting) return state.booting;
      state.booting = Promise.all([
        PC.getFields('padcare.sale.order.line').catch(function () { return {}; }),
        PC.api.searchRead('padcare.product', [], ['id', 'name', 'billing_type', 'default_rate'], { order: 'name', limit: 300 }).catch(function () { return []; }),
      ]).then(function (res) {
        var meta = res[0] || {};
        state.billing = (meta.billing_type && meta.billing_type.selection) || [['Rental', 'Rental'], ['Recurring', 'Recurring'], ['One-time', 'One-time'], ['Service', 'Service']];
        state.products = res[1] || [];
        state.loaded = true;
      });
      return state.booting;
    }

    function editable() {
      var r = ctx.form.record || {};
      return !!(ctx.resId && r.state === 'submitted' && PC.hasGroup('padcareone.group_onboarding'));
    }
    function money(v) { var n = Number(v || 0); return PC.money(isNaN(n) ? 0 : n); }
    function billingOptions(cur) {
      var opts = state.billing.map(function (o) { return String(o[0]); });
      if (cur && opts.indexOf(String(cur)) < 0) opts.push(String(cur));
      return opts.map(function (v) { return '<option value="' + PC.escape(v) + '"' + (String(cur) === v ? ' selected' : '') + '>' + PC.escape(v) + '</option>'; }).join('');
    }

    function updateSummaryDom() {
      var wrap = ctx.holder.querySelector('#pc_so_lines_box');
      if (!wrap) return;
      var rec = ctx.form.record || {};
      var box = wrap.querySelector('.pc_totals_box');
      if (!box) return;
      var totals = { amount_untaxed: rec.amount_untaxed, amount_tax: rec.amount_tax, amount_total: rec.amount_total };
      box.querySelector('[data-k="untaxed"]').textContent = money(totals.amount_untaxed);
      box.querySelector('[data-k="tax"]').textContent = money(totals.amount_tax);
      box.querySelector('[data-k="total"]').textContent = money(totals.amount_total);
    }

    function render() {
      var rec = ctx.form.record || {};
      var lines = rec.line_ids || [];
      var ed = editable();
      var html = '<div id="pc_so_lines_box">';
      if (!ed) {
        var why = rec.state !== 'submitted'
          ? 'Order lines are locked because the Sales Order is no longer in Submitted state.'
          : (!PC.hasGroup('padcareone.group_onboarding') ? 'Only the Onboarding team can edit order lines.' : '');
        if (why) html += '<div class="o_readonly_banner"><span>🔒</span><span>' + PC.escape(why) + '</span></div>';
      }
      html += '<div class="pc_table_wrap"><table class="pc_table"><thead><tr><th>#</th><th>Product</th><th>Billing Type</th>' +
        '<th class="num">Qty</th><th class="num">Rate (₹)</th><th class="num">Line Total</th>' + (ed ? '<th></th>' : '') + '</tr></thead><tbody>';
      if (!lines.length) {
        html += '<tr><td colspan="' + (ed ? 7 : 6) + '" class="muted" style="text-align:center;padding:16px">No product lines yet.' + (ed ? ' Add a product below.' : '') + '</td></tr>';
      }
      lines.forEach(function (l, i) {
        var total = Number(l.qty || 0) * Number(l.rate || 0);
        html += '<tr data-line-row="' + l.id + '"><td>' + (i + 1) + '</td>';
        if (ed) {
          html += '<td><input class="pc_ln" data-line="' + l.id + '" data-f="name" value="' + PC.escape(l.name || '') + '" placeholder="Product name" aria-label="Product name"></td>' +
            '<td><select data-line="' + l.id + '" data-f="billing_type" aria-label="Billing type">' + billingOptions(l.billing_type) + '</select></td>' +
            '<td class="num"><input type="number" min="0" step="any" style="max-width:90px;text-align:right" data-line="' + l.id + '" data-f="qty" value="' + PC.escape(l.qty) + '" aria-label="Quantity"></td>' +
            '<td class="num"><input type="number" min="0" step="0.01" style="max-width:120px;text-align:right" data-line="' + l.id + '" data-f="rate" value="' + PC.escape(l.rate) + '" aria-label="Rate"></td>' +
            '<td class="num" data-total="' + l.id + '">' + PC.escape(money(total)) + '</td>' +
            '<td><button type="button" class="btn btn-sm btn-danger" data-remove-line="' + l.id + '" title="Remove line">✕</button></td>';
        } else {
          html += '<td>' + PC.escape(l.name || '') + '</td><td>' + PC.escape(l.billing_type || '') + '</td>' +
            '<td class="num">' + PC.escape(PC.num(l.qty)) + '</td><td class="num">' + PC.escape(PC.money(l.rate)) + '</td>' +
            '<td class="num">' + PC.escape(money(l.price_subtotal !== undefined ? l.price_subtotal : total)) + '</td>';
        }
        html += '</tr>';
      });
      html += '</tbody></table></div>';
      html += '<div class="pc_totals_box">' +
        '<div class="pc_totals_row"><span>Untaxed Amount</span><span data-k="untaxed">' + PC.escape(money(rec.amount_untaxed)) + '</span></div>' +
        '<div class="pc_totals_row"><span>GST (' + PC.escape(String(rec.gst_rate === false || rec.gst_rate === undefined ? '0' : rec.gst_rate)) + '%)</span><span data-k="tax">' + PC.escape(money(rec.amount_tax)) + '</span></div>' +
        '<div class="pc_totals_row grand"><span>Total</span><span data-k="total">' + PC.escape(money(rec.amount_total)) + '</span></div>' +
        '</div>';
      if (ed) {
        html += '<div style="clear:both;height:10px"></div>' +
          '<div class="small muted" style="margin-bottom:5px">Add a product line (pick a preset to prefill name, billing type and rate):</div>' +
          '<div class="pc_attach_add">' +
            '<select id="pc_add_product" aria-label="Product preset"><option value="">Product preset (optional)…</option>' +
              state.products.map(function (p) {
                return '<option value="' + p.id + '" data-name="' + PC.escape(p.name || '') + '" data-billing="' + PC.escape(p.billing_type || '') + '" data-rate="' + PC.escape(p.default_rate || 0) + '">' + PC.escape(p.name) + ' · ' + PC.escape(p.billing_type || '') + ' · ₹' + PC.num(p.default_rate) + '</option>';
              }).join('') + '</select>' +
            '<input id="pc_add_name" placeholder="Product name" aria-label="New product name">' +
            '<select id="pc_add_billing" aria-label="New billing type">' + billingOptions('Rental') + '</select>' +
            '<input id="pc_add_qty" type="number" min="0" step="any" value="1" style="max-width:74px" title="Quantity" aria-label="New quantity">' +
            '<input id="pc_add_rate" type="number" min="0" step="0.01" placeholder="Rate" style="max-width:110px" title="Rate" aria-label="New rate">' +
            '<button type="button" class="btn btn-primary btn-sm" id="pc_add_line">+ Add Line</button>' +
          '</div>';
      }
      html += '</div>';
      ctx.holder.innerHTML = html;

      var addProd = ctx.holder.querySelector('#pc_add_product');
      if (addProd) addProd.addEventListener('change', function () {
        var opt = addProd.options[addProd.selectedIndex];
        if (!opt || !opt.value) return;
        ctx.holder.querySelector('#pc_add_name').value = opt.getAttribute('data-name') || '';
        ctx.holder.querySelector('#pc_add_billing').value = opt.getAttribute('data-billing') || 'Rental';
        ctx.holder.querySelector('#pc_add_rate').value = opt.getAttribute('data-rate') || '0';
        var q = ctx.holder.querySelector('#pc_add_qty'); if (!q.value || Number(q.value) <= 0) q.value = '1';
      });
      var addBtn = ctx.holder.querySelector('#pc_add_line');
      if (addBtn) addBtn.addEventListener('click', async function () {
        if (state.busy) return;
        var pid = addProd.value ? parseInt(addProd.value, 10) : false;
        var name = ctx.holder.querySelector('#pc_add_name').value.trim();
        var billing = ctx.holder.querySelector('#pc_add_billing').value;
        var qty = Number(ctx.holder.querySelector('#pc_add_qty').value);
        var rateRaw = ctx.holder.querySelector('#pc_add_rate').value;
        if (!pid && !name) { PC.toast('Pick a product preset or enter a product name.', 'warn'); return; }
        if (!(qty > 0)) { PC.toast('Quantity must be greater than 0.', 'warn'); return; }
        var vals = { name: name, billing_type: billing, qty: qty };
        if (pid) vals.product_id = pid;
        if (rateRaw !== '') vals.rate = Number(rateRaw);
        state.busy = true; addBtn.disabled = true; addBtn.textContent = 'Adding…';
        try {
          await PC.wAct(ctx, 'add_line', [], { vals: vals });
          PC.toast('Product line added.', 'good', 2200);
          state.busy = false;
          await PC.reloadAfter(ctx);
        } catch (e) { state.busy = false; PC.showError(e); if (addBtn.isConnected) { addBtn.disabled = false; addBtn.textContent = '+ Add Line'; } }
      });

      Array.prototype.forEach.call(ctx.holder.querySelectorAll('[data-line]'), function (inp) {
        var f = inp.getAttribute('data-f'), lid = parseInt(inp.getAttribute('data-line'), 10);
        if (f === 'qty' || f === 'rate') inp.addEventListener('input', function () {
          var row = inp.closest('tr');
          var q = Number(row.querySelector('[data-f="qty"]').value || 0), ra = Number(row.querySelector('[data-f="rate"]').value || 0);
          var cell = row.querySelector('[data-total]');
          if (cell) cell.textContent = money((isNaN(q) ? 0 : q) * (isNaN(ra) ? 0 : ra));
        });
        inp.addEventListener('change', async function () {
          if (state.busy) return;
          var raw = inp.value;
          var vals = {};
          if (f === 'qty' || f === 'rate') {
            if (raw === '' || isNaN(Number(raw))) { PC.toast((f === 'qty' ? 'Quantity' : 'Rate') + ' must be a valid number.', 'warn'); await PC.reloadAfter(ctx); return; }
            vals[f] = Number(raw);
          } else vals[f] = raw;
          state.busy = true;
          try {
            await PC.wAct(ctx, 'update_line', [], { line_id: lid, vals: vals });
            PC.toast('Line updated.', 'good', 1600);
            state.busy = false;
            await PC.reloadAfter(ctx);
          } catch (e) { state.busy = false; PC.showError(e); await PC.reloadAfter(ctx); }
        });
      });
      Array.prototype.forEach.call(ctx.holder.querySelectorAll('[data-remove-line]'), function (btn) {
        btn.addEventListener('click', async function () {
          if (state.busy) return;
          var lid = parseInt(btn.getAttribute('data-remove-line'), 10);
          if (!(await PC.confirm('Remove product line?', 'The line and any sub-site allocations for it will be deleted. Totals are recalculated.', 'Remove line', { danger: true }))) return;
          state.busy = true; btn.disabled = true;
          try {
            await PC.wAct(ctx, 'remove_line', [], { line_id: lid });
            PC.toast('Product line removed.', 'info', 2000);
            state.busy = false;
            await PC.reloadAfter(ctx);
          } catch (e) { state.busy = false; PC.showError(e); if (btn.isConnected) btn.disabled = false; }
        });
      });
    }

    async function load() {
      try { await ensureMeta(); } catch (e) { /* render with defaults */ }
      render();
    }
    ctx.holder.innerHTML = '<div class="pc_attach_empty">Loading order lines…</div>';
    load();
    ctx.holder._pcReload = function () { ensureMeta().then(render, render); };
  };
})(window.PC);
