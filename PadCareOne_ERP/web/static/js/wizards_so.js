/* PadCareOne ERP — Sales Order wizard (SO details + documents → Products → Preview). */
(function (PC) {
  'use strict';

  var SO_STEPS = ['SO Details', 'Product Details', 'Preview'];
  var BILLING = ['Rental', 'Recurring', 'One-time', 'Service'];

  function calcEnd(start, months) {
    if (!start) return '';
    var d = new Date(String(start).slice(0, 10) + 'T00:00:00');
    if (isNaN(d.getTime())) return '';
    var m = parseInt(months, 10) || 0;
    if (m <= 0) return '';
    var nd = new Date(d.getFullYear(), d.getMonth() + m, 1);
    var last = new Date(nd.getFullYear(), nd.getMonth() + 1, 0).getDate();
    nd.setDate(Math.min(d.getDate(), last));
    nd.setDate(nd.getDate() - 1);
    return nd.getFullYear() + '-' + ('0' + (nd.getMonth() + 1)).slice(-2) + '-' + ('0' + nd.getDate()).slice(-2);
  }
  function arr(v) { return Array.isArray(v) ? v : []; }
  function num(v) { var n = Number(v); return isNaN(n) ? 0 : n; }
  function m2oText(v) { return Array.isArray(v) && v[0] ? (v[1] || ('#' + v[0])) : '—'; }
  function selLabel(meta, name, v) {
    if (!meta || !meta[name] || v === false || v === null || v === undefined || v === '') return '';
    return PC.selectionLabel(String(v), meta[name]);
  }
  function block(title, rows) {
    return '<div class="pc_review_block"><h4>' + PC.escape(title) + '</h4>' + rows.map(function (r) {
      return '<div class="rv"><span>' + PC.escape(r[0]) + '</span><span>' + (r[1] === '' || r[1] === undefined || r[1] === null ? '<i class="muted">—</i>' : r[1]) + '</span></div>';
    }).join('') + '</div>';
  }

  PC.openSoWizard = async function (container, params) {
    params = params || {};
    var ui = PC.wiz.shell(container, {
      title: 'New Sales Order', subtitle: 'Submit a Sales Order with PO, GST, contract period, product lines and supporting documents.',
      steps: SO_STEPS, onExit: function () { PC.openAction('padcareone.action_sale_orders'); },
    });
    var meta, presets = [];
    try {
      var res = await Promise.all([
        PC.getFields('padcare.sale.order'),
        PC.api.searchRead('padcare.product', [], ['id', 'name', 'billing_type', 'default_rate'], { order: 'name', limit: 300 }).catch(function () { return []; }),
      ]);
      meta = res[0] || {}; presets = res[1] || [];
    } catch (e) { ui.showError(PC.errText(e)); return; }
    function sel(n) { return ((meta[n] && meta[n].selection) || []).slice(); }
    function defSel(n, want) {
      var s = sel(n), f = s.find(function (o) { return String(o[0]) === String(want); });
      return f ? f[0] : (s[0] ? s[0][0] : false);
    }

    var values = {
      customer_id: params.customer_id ? [params.customer_id, params.customer_name || ('#' + params.customer_id)] : false,
      po_received: true, po_number: '', po_date: PC.today(), po_amount: '',
      payment_terms: defSel('payment_terms', 'Net 30'), invoice_email: '', cc_email: '',
      place_of_supply: defSel('place_of_supply', 'Maharashtra'), gst_rate: defSel('gst_rate', '18'), reverse_charge: false,
      contract_start: PC.today(), months: 12, products: [], verified: false,
    };
    var docs = [];
    var step = 0, busy = false;

    function payload() {
      var cid = Array.isArray(values.customer_id) && values.customer_id[0] ? values.customer_id[0] : false;
      return {
        customer_id: cid, po_received: !!values.po_received, po_number: String(values.po_number || '').trim(),
        po_date: values.po_date || false, po_amount: values.po_amount === '' ? 0 : num(values.po_amount),
        payment_terms: values.payment_terms || 'Net 30', invoice_email: String(values.invoice_email || '').trim(),
        cc_email: String(values.cc_email || '').trim(), place_of_supply: values.place_of_supply || false,
        gst_rate: String(values.gst_rate === false || values.gst_rate === '' ? '18' : values.gst_rate),
        reverse_charge: !!values.reverse_charge, contract_start: values.contract_start || false,
        months: parseInt(values.months, 10) || 0,
        products: values.products.map(function (p) {
          return { product_id: p.product_id || false, name: String(p.name || '').trim(), billing_type: p.billing_type || 'Rental', qty: p.qty === '' || p.qty === null || p.qty === undefined ? 0 : num(p.qty), rate: p.rate === '' || p.rate === null || p.rate === undefined ? 0 : num(p.rate) };
        }),
        verified: !!values.verified,
      };
    }
    function docsPayload() {
      return docs.map(function (d) { return { kind: d.kind || 'Other', name: String(d.name || '').trim(), datas: d.datas || null }; });
    }

    /* ------------------------------------------ products editor (step 1) */
    function billingOptions(cur) {
      var opts = BILLING.slice();
      if (cur && opts.indexOf(String(cur)) < 0) opts.push(String(cur));
      return opts.map(function (v) { return '<option value="' + PC.escape(v) + '"' + (String(cur) === v ? ' selected' : '') + '>' + PC.escape(v) + '</option>'; }).join('');
    }
    function presetOptions(cur) {
      var html = '<option value="">No preset — manual product</option>';
      presets.forEach(function (p) {
        html += '<option value="' + p.id + '"' + (String(cur || '') === String(p.id) ? ' selected' : '') + '>' + PC.escape(p.name) + ' · ' + PC.escape(p.billing_type || '') + ' · ₹' + PC.num(p.default_rate) + '</option>';
      });
      return html;
    }
    function renderProducts() {
      var box = ui.body.querySelector('#pc_so_products');
      if (!box) return;
      if (!values.products.length) {
        box.innerHTML = '<div class="pc_attach_empty">No products added yet. Click “+ Add product” to add the first product line.</div>' +
          '<div class="o_inline_actions" style="margin-top:6px"><button type="button" class="btn btn-secondary btn-sm" id="pc_so_add_product">+ Add product</button></div>';
        var addEmpty = box.querySelector('#pc_so_add_product');
        if (addEmpty) addEmpty.addEventListener('click', function () {
          values.products.push({ product_id: false, name: '', billing_type: 'Rental', qty: 1, rate: '' });
          renderProducts();
        });
        return;
      }
      var html = '<div class="pc_table_wrap"><table class="pc_table"><thead><tr><th>Product preset</th><th>Product name</th><th>Billing type</th><th class="num">Qty</th><th class="num">Rate (₹)</th><th class="num">Line total</th><th></th></tr></thead><tbody>';
      values.products.forEach(function (p, i) {
        html += '<tr data-prow="' + i + '">' +
          '<td><select data-i="' + i + '" data-k="product_id" aria-label="Product preset">' + presetOptions(p.product_id) + '</select></td>' +
          '<td><input data-i="' + i + '" data-k="name" value="' + PC.escape(p.name || '') + '" placeholder="Product name" aria-label="Product name"></td>' +
          '<td><select data-i="' + i + '" data-k="billing_type" aria-label="Billing type">' + billingOptions(p.billing_type) + '</select></td>' +
          '<td class="num"><input type="number" min="0" step="any" style="max-width:80px;text-align:right" data-i="' + i + '" data-k="qty" value="' + PC.escape(p.qty === '' || p.qty === undefined ? '' : p.qty) + '" aria-label="Quantity"></td>' +
          '<td class="num"><input type="number" min="0" step="0.01" style="max-width:110px;text-align:right" data-i="' + i + '" data-k="rate" value="' + PC.escape(p.rate === '' || p.rate === undefined ? '' : p.rate) + '" aria-label="Rate"></td>' +
          '<td class="num" data-total="' + i + '">' + PC.escape(PC.money(num(p.qty) * num(p.rate))) + '</td>' +
          '<td><button type="button" class="btn btn-sm btn-danger" data-premove="' + i + '" title="Remove product">✕</button></td></tr>';
      });
      html += '</tbody></table></div><div class="o_inline_actions" style="margin-top:6px"><button type="button" class="btn btn-secondary btn-sm" id="pc_so_add_product">+ Add product</button></div>' +
        '<div class="o_field_help">Pick a Product Master preset to prefill the name, billing type and rate, or type a custom product. Products are saved as Sales Order lines when the order is submitted.</div>';
      box.innerHTML = html;
      Array.prototype.forEach.call(box.querySelectorAll('[data-k]'), function (inp) {
        var i = parseInt(inp.getAttribute('data-i'), 10), k = inp.getAttribute('data-k'), p = values.products[i];
        if (!p) return;
        if (k === 'product_id') inp.addEventListener('change', function () {
          var pid = inp.value ? parseInt(inp.value, 10) : false;
          p.product_id = pid || false;
          if (pid) {
            var pre = presets.find(function (x) { return x.id === pid; });
            if (pre) {
              if (!String(p.name || '').trim()) p.name = pre.name || '';
              if (!p.billing_type || pre.billing_type) p.billing_type = pre.billing_type || p.billing_type || 'Rental';
              if (p.rate === '' || p.rate === null || p.rate === undefined || num(p.rate) === 0) p.rate = pre.default_rate || 0;
              if (!(num(p.qty) > 0)) p.qty = 1;
            }
          }
          renderProducts();
        });
        else if (k === 'billing_type') inp.addEventListener('change', function () { p.billing_type = inp.value; });
        else if (k === 'qty' || k === 'rate') inp.addEventListener('input', function () {
          p[k] = inp.value === '' ? '' : Number(inp.value);
          var cell = box.querySelector('[data-total="' + i + '"]');
          if (cell) cell.textContent = PC.money(num(p.qty) * num(p.rate));
        });
        else inp.addEventListener('input', function () { p[k] = inp.value; });
      });
      Array.prototype.forEach.call(box.querySelectorAll('[data-premove]'), function (b) {
        b.addEventListener('click', function () { values.products.splice(parseInt(b.getAttribute('data-premove'), 10), 1); renderProducts(); });
      });
      var add = box.querySelector('#pc_so_add_product');
      if (add) add.addEventListener('click', function () {
        var last = values.products[values.products.length - 1];
        values.products.push({ product_id: false, name: '', billing_type: (last && last.billing_type) || 'Rental', qty: 1, rate: (last && last.rate) || '' });
        renderProducts();
      });
    }

    /* ------------------------------------------ preview (step 2) */
    function previewHtml() {
      var v = payload();
      var sub = 0;
      v.products.forEach(function (p) { sub += p.qty * p.rate; });
      var rate = Number(v.gst_rate || 0);
      var tax = Math.round(sub * rate / 100);
      var custOpts = '<i class="muted">No customer selected</i>';
      if (v.customer_id) custOpts = '<b>' + PC.escape(m2oText(values.customer_id)) + '</b> <span class="muted">(#' + v.customer_id + ')</span>';
      var productRows = v.products.length
        ? v.products.map(function (p, i) {
          return '<tr><td>' + (i + 1) + '</td><td>' + PC.escape(p.name || '(unnamed product)') + '</td><td>' + PC.escape(p.billing_type) + '</td><td class="num">' + PC.escape(PC.num(p.qty)) + '</td><td class="num">' + PC.escape(PC.money(p.rate)) + '</td><td class="num">' + PC.escape(PC.money(p.qty * p.rate)) + '</td></tr>';
        }).join('')
        : '<tr><td colspan="6" class="muted" style="text-align:center;padding:14px">No products added.</td></tr>';
      var end = calcEnd(v.contract_start, v.months);
      return '<div class="pc_review_grid">' +
        block('Customer & PO', [
          ['Customer', custOpts],
          ['PO status', v.po_received ? '<span class="badge badge-good">PO Received</span>' : '<span class="badge badge-neutral">Order without PO (Draft Order)</span>'],
          ['PO number', PC.escape(v.po_number)], ['PO date', v.po_date ? PC.escape(PC.fmtDate(v.po_date)) : '—'],
          ['PO amount', v.po_received ? PC.escape(PC.money(v.po_amount)) : '—'],
          ['Payment terms', PC.escape(v.payment_terms || '—')],
        ]) +
        block('Invoice & GST', [
          ['Invoice email', PC.escape(v.invoice_email)], ['CC email', PC.escape(v.cc_email)],
          ['Place of supply', PC.escape(selLabel(meta, 'place_of_supply', v.place_of_supply) || v.place_of_supply || '—')],
          ['GST rate', PC.escape(String(v.gst_rate)) + '%' + (v.reverse_charge ? ' · Reverse charge' : '')],
          ['Documents', docs.length + ' attached' + (docs.length ? ' (' + docs.map(function (d) { return PC.escape(d.kind); }).join(', ') + ')' : '')],
        ]) +
        block('Contract period', [
          ['Contract start', v.contract_start ? PC.escape(PC.fmtDate(v.contract_start)) : '—'],
          ['Contract period', v.months ? PC.escape(String(v.months)) + ' months' : '—'],
          ['Contract end', end ? PC.escape(PC.fmtDate(end)) : '—'],
        ]) +
        '</div>' +
        '<div class="pc_review_block"><h4>Products</h4><div class="pc_table_wrap"><table class="pc_table"><thead><tr><th>#</th><th>Product</th><th>Billing</th><th class="num">Qty</th><th class="num">Rate</th><th class="num">Line total</th></tr></thead><tbody>' + productRows + '</tbody></table></div>' +
        '<div class="pc_totals_box">' +
          '<div class="pc_totals_row"><span>Untaxed amount</span><span>' + PC.escape(PC.money(sub)) + '</span></div>' +
          '<div class="pc_totals_row"><span>GST (' + PC.escape(String(v.gst_rate)) + '%)</span><span>' + PC.escape(PC.money(tax)) + '</span></div>' +
          '<div class="pc_totals_row grand"><span>Estimated total</span><span>' + PC.escape(PC.money(sub + tax)) + '</span></div>' +
        '</div></div>';
    }

    function renderStep() {
      ui.clearError();
      ui.setStep(step);
      ui.body.innerHTML = '';
      ui.footer.innerHTML = '';
      var hint = PC.h('div', 'step_hint');
      ui.body.appendChild(hint);

      if (step === 0) {
        hint.textContent = 'Step 1 · SO Details — customer, PO, invoicing & GST, contract period and documents.';
        var cols = PC.h('div');
        ui.body.appendChild(cols);
        PC.wiz.build(cols, [
          { title: 'Customer & PO', fields: [
            { name: 'customer_id', label: 'Customer', type: 'm2o', relation: 'padcare.customer', placeholder: 'Search Customer Master…', required: true, hint: 'Only customers created in the Customer Master can be selected.' },
            { name: 'po_received', label: 'Customer PO received', type: 'checkbox', hint: 'Untick for orders without a PO (PO number, date, amount and the PO document are then optional).' },
            { name: 'po_number', label: 'Customer PO number', placeholder: 'e.g. PO/2026/0451', required: true, visible: function (v) { return !!v.po_received; } },
            { name: 'po_date', label: 'PO date', type: 'date', required: true, visible: function (v) { return !!v.po_received; } },
            { name: 'po_amount', label: 'PO amount (₹)', type: 'number', min: 0, placeholder: 'Total PO value', required: true, visible: function (v) { return !!v.po_received; } },
            { name: 'payment_terms', label: 'Payment terms', type: 'select', selection: sel('payment_terms'), required: true, placeholder: 'Select payment terms…' },
          ] },
          { title: 'Invoice, GST & contract', fields: [
            { name: 'invoice_email', label: 'Invoice confirmation email', type: 'email', placeholder: 'ap@customer.example', required: true },
            { name: 'cc_email', label: 'CC email (optional)', type: 'email', placeholder: 'finance@customer.example' },
            { name: 'place_of_supply', label: 'Place of supply', type: 'select', selection: sel('place_of_supply'), required: true, placeholder: 'Select state…' },
            { name: 'gst_rate', label: 'GST rate', type: 'select', selection: sel('gst_rate'), required: true, placeholder: 'Select GST rate…' },
            { name: 'reverse_charge', label: 'Reverse charge applicable', type: 'checkbox' },
            { name: 'contract_start', label: 'Contract start date', type: 'date', required: true },
            { name: 'months', label: 'Contract period (months)', type: 'int', min: 1, required: true, placeholder: 'e.g. 12' },
          ] },
        ], values);
        PC.wiz.docUploader(ui.body, {
          docs: docs, kinds: ['PO', 'Email', 'Other'], label: 'Sales Order documents',
          hint: 'Attach the customer PO (kind “PO” is required when a PO is received), emails or other supporting documents. Without a file a simulated PDF placeholder is attached.',
        });
      } else if (step === 1) {
        hint.textContent = 'Step 2 · Product Details — add at least one product with billing type, quantity and rate.';
        var wrap = PC.h('div'); wrap.id = 'pc_so_products'; wrap.style.marginTop = '8px';
        ui.body.appendChild(wrap);
        renderProducts();
      } else {
        hint.textContent = 'Step 3 · Preview — review every detail, tick the verification box and submit the Sales Order.';
        var pv = PC.h('div'); pv.innerHTML = previewHtml();
        ui.body.appendChild(pv);
        var verifyBox = PC.h('div'); verifyBox.style.marginTop = '10px';
        ui.body.appendChild(verifyBox);
        PC.wiz.build(verifyBox, [{ title: 'Verification', fields: [
          { name: 'verified', label: 'I have verified the Sales Order details, PO, documents and product pricing.', type: 'checkbox' },
        ] }], values);
        var note = PC.h('div', 'pc_note pc_note_info');
        note.innerHTML = '<span>ℹ</span><div>On submit, the Sales Order is created in <b>Submitted</b> state with status “PO Received” or “Draft Order”, synced to Zoho, and the Onboarding team can then add lines/allocation and click <b>Start Onboarding</b>. Totals and tax are recalculated by the server.</div>';
        ui.body.appendChild(note);
      }

      var back = PC.h('button', 'btn btn-secondary', '← Back'); back.type = 'button'; back.id = 'pc_wiz_back';
      back.disabled = step === 0;
      back.addEventListener('click', function () { if (busy || step === 0) return; step -= 1; renderStep(); });
      var next = PC.h('button', 'btn btn-primary', step === SO_STEPS.length - 1 ? '✓ Submit Sales Order' : 'Next →'); next.type = 'button'; next.id = 'pc_wiz_next';
      next.addEventListener('click', function () { onNext(next); });
      ui.footer.appendChild(back); ui.footer.appendChild(next);
    }

    async function onNext(btn) {
      if (busy) return;
      ui.clearError();
      busy = true; btn.disabled = true;
      var old = btn.textContent; btn.textContent = 'Checking…';
      try {
        var p = payload(), d = docsPayload();
        if (step < SO_STEPS.length - 1) {
          await PC.callKw('padcare.sale.order', 'wizard_validate_step', [p, step, d], {});
          busy = false; step += 1; renderStep();
        } else {
          var id = await PC.callKw('padcare.sale.order', 'create_from_wizard', [p, d], {});
          busy = false;
          PC.toast('Sales Order submitted' + (id ? ' · created in Zoho' : '') + '.', 'good', 3500);
          if (PC.openRecord) PC.openRecord('padcare.sale.order', id);
          else PC.openAction('padcareone.action_sale_orders');
        }
      } catch (e) {
        busy = false;
        ui.showError(PC.errText(e));
        if (btn.isConnected) { btn.disabled = false; btn.textContent = old; }
      }
    }
    renderStep();
  };

  PC.clientActions = PC.clientActions || {};
  PC.clientActions['pc_so_wizard'] = function (root, params, action) {
    return PC.openSoWizard(root, params || {});
  };
  PC.clientActions['pc_customer_wizard'] = function (root, params, action) {
    return PC.openCustomerWizard(root, params || {});
  };
})(window.PC);
