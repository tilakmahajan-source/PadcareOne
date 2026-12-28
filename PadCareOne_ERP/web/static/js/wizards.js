/* PadCareOne ERP — wizard kit (fields, uploads, shell) + 7-step Customer wizard. */
(function (PC) {
  'use strict';

  function buildOne(def, values, refresh) {
    var type = def.type || 'char';
    var el;
    if (type === 'checkbox') {
      el = PC.h('div', 'o_field_row o_field_bool_row');
      var wrap = PC.h('label', 'o_checkbox_row');
      var cb = document.createElement('input'); cb.type = 'checkbox'; cb.checked = !!values[def.name];
      var sp = PC.h('span'); sp.innerHTML = PC.escape(def.label) + (def.hint ? ' <span class="muted small">' + PC.escape(def.hint) + '</span>' : '');
      wrap.appendChild(cb); wrap.appendChild(sp); el.appendChild(wrap);
      cb.addEventListener('change', function () { values[def.name] = cb.checked; if (def.onChange) def.onChange(cb.checked); refresh(); });
      return { el: el, def: def };
    }
    el = PC.h('div', 'o_field_row');
    var label = PC.h('label', 'o_form_label' + (def.required ? ' o_required' : ''), def.label || def.name);
    el.appendChild(label);
    var holder = PC.h('div'); holder.style.flex = '1'; holder.style.minWidth = '0';
    if (type === 'm2o') {
      var meta = { type: 'many2one', relation: def.relation, domain: def.domain || [], readonly: false, required: !!def.required, string: def.label };
      var w = PC.createInput({ model: def.model || '', name: def.name, meta: meta, value: values[def.name] || false, readonly: false, attrs: { placeholder: def.placeholder || '' }, onChange: function (v) { values[def.name] = v; if (def.onChange) def.onChange(v); refresh(); } });
      holder.appendChild(w.el);
    } else if (type === 'select') {
      var sel = PC.h('select', 'o_input');
      var o0 = PC.h('option', '', def.placeholder || '— Select —'); o0.value = ''; sel.appendChild(o0);
      (def.selection || []).forEach(function (o) { var op = PC.h('option', '', o[1]); op.value = String(o[0]); sel.appendChild(op); });
      var cur = values[def.name];
      sel.value = (cur === false || cur === null || cur === undefined) ? '' : String(cur);
      if (cur !== false && cur !== null && cur !== undefined && cur !== '' && sel.value !== String(cur)) { var ex = PC.h('option', '', String(cur)); ex.value = String(cur); sel.appendChild(ex); sel.value = String(cur); }
      sel.addEventListener('change', function () { var v = sel.value === '' ? false : sel.value; values[def.name] = v; if (def.onChange) def.onChange(v); refresh(); });
      holder.appendChild(sel);
    } else if (type === 'text') {
      var ta = PC.h('textarea', 'o_input'); ta.rows = def.rows || 2; if (def.placeholder) ta.placeholder = def.placeholder; ta.value = values[def.name] || '';
      ta.addEventListener('input', function () { values[def.name] = ta.value; if (def.onChange) def.onChange(ta.value); });
      holder.appendChild(ta);
    } else if (type === 'display') {
      var d = PC.h('div', 'o_readonly_val'); d.innerHTML = def.html ? def.html : PC.escape(values[def.name]); holder.appendChild(d);
    } else {
      var inp = PC.h('input', 'o_input');
      inp.type = type === 'number' || type === 'int' ? 'number' : (type === 'date' ? 'date' : (type === 'email' ? 'email' : (type === 'tel' ? 'tel' : 'text')));
      if (type === 'number') inp.step = 'any'; if (type === 'int') inp.step = '1'; if (def.min !== undefined) inp.min = def.min;
      if (def.placeholder) inp.placeholder = def.placeholder; inp.autocomplete = 'off';
      var val = values[def.name]; inp.value = (val === false || val === null || val === undefined) ? '' : String(val);
      inp.addEventListener('input', function () {
        var v = inp.value;
        if (type === 'number') values[def.name] = v === '' ? '' : Number(v);
        else if (type === 'int') values[def.name] = v === '' ? '' : parseInt(v, 10);
        else { if (def.upper) { v = v.toUpperCase(); inp.value = v; } values[def.name] = v; }
        if (def.onChange) def.onChange(values[def.name]);
      });
      holder.appendChild(inp);
    }
    if (def.hint) holder.appendChild(PC.h('div', 'o_field_help', def.hint));
    el.appendChild(holder);
    return { el: el, def: def };
  }

  function build(container, cols, values, onAny) {
    var fields = {};
    var grid = PC.h('div', 'o_group');
    function refresh() {
      Object.keys(fields).forEach(function (n) {
        var f = fields[n];
        var vis = f.def.visible ? !!f.def.visible(values) : true;
        f.el.classList.toggle('invisible', !vis);
      });
      if (onAny) onAny(fields);
    }
    cols.forEach(function (col) {
      var colEl = PC.h('div', 'o_group_col');
      if (col.title) colEl.appendChild(PC.h('div', 'o_group_col_title', col.title));
      (col.fields || []).forEach(function (def) {
        var f = buildOne(def, values, function () { refresh(); });
        if (def.name && !def.noRegister) fields[def.name] = f;
        colEl.appendChild(f.el);
      });
      grid.appendChild(colEl);
    });
    container.appendChild(grid);
    refresh();
    return { refresh: refresh, fields: fields, el: grid };
  }

  function block(title, rows) {
    return '<div class="pc_review_block"><h4>' + PC.escape(title) + '</h4>' + rows.map(function (r) {
      return '<div class="rv"><span>' + PC.escape(r[0]) + '</span><span>' + (r[1] === undefined || r[1] === null || r[1] === '' || r[1] === false ? '<i class="muted">—</i>' : r[1]) + '</span></div>';
    }).join('') + '</div>';
  }
  function selLabel(meta, name, v) {
    if (!meta || !meta[name] || v === false || v === null || v === undefined || v === '') return '';
    return PC.selectionLabel(v, meta[name]);
  }
  function m2oLabel(v) { return Array.isArray(v) && v[1] ? PC.escape(v[1]) : (Array.isArray(v) && v[0] ? '#' + v[0] : ''); }

  /* ------------------------------------------------ documents uploader */
  function docUploader(container, opts) {
    var docs = opts.docs || [];
    var kinds = opts.kinds || ['Document'];
    var box = PC.h('div', 'pc_attach_box');
    container.appendChild(box);
    function render() {
      box.innerHTML = '<div class="pc_attach_title"><span>📎 ' + PC.escape(opts.label || 'Supporting documents') + '</span>' +
        '<span class="badge ' + (docs.length ? 'badge-good' : 'badge-warn') + '">' + docs.length + ' attached</span></div>' +
        '<div class="pc_upload_rows"></div>' +
        '<div class="pc_attach_add"><button type="button" class="btn btn-secondary btn-sm pc_doc_add">+ Add document</button></div>' +
        '<div class="o_field_help">' + PC.escape(opts.hint || 'Pick the document type, optionally choose a file (PNG/JPEG/PDF…) and add a name. Without a file a simulated PDF placeholder is attached.') + '</div>';
      var rowsEl = box.querySelector('.pc_upload_rows');
      if (!docs.length) rowsEl.innerHTML = '<div class="pc_attach_empty">No documents added yet.</div>';
      docs.forEach(function (doc, i) {
        var row = PC.h('div', 'pc_upload_row');
        row.innerHTML = '<select aria-label="Document type">' + kinds.map(function (k) { return '<option value="' + PC.escape(k) + '"' + (doc.kind === k ? ' selected' : '') + '>' + PC.escape(k) + '</option>'; }).join('') + '</select>' +
          '<input type="text" placeholder="Document name (auto if empty)" value="' + PC.escape(doc.name || '') + '" aria-label="Document name">' +
          '<input type="file" aria-label="Choose file">' +
          '<button type="button" class="btn btn-sm btn-danger" title="Remove document">✕</button>';
        var sel = row.querySelector('select'), nameInp = row.querySelector('input[type=text]'), fileInp = row.querySelector('input[type=file]'), rm = row.querySelector('button');
        sel.addEventListener('change', function () { doc.kind = sel.value; });
        nameInp.addEventListener('input', function () { doc.name = nameInp.value; });
        fileInp.addEventListener('change', function () {
          var f = fileInp.files && fileInp.files[0];
          if (!f) { doc.datas = null; return; }
          PC.readFileB64(f).then(function (b64) {
            doc.datas = b64;
            if (!doc.name) { doc.name = f.name; nameInp.value = f.name; }
          }).catch(function (e) { PC.toast(e.message || 'Unable to read file', 'bad'); });
        });
        rm.addEventListener('click', function () { docs.splice(i, 1); render(); });
        rowsEl.appendChild(row);
      });
      box.querySelector('.pc_doc_add').addEventListener('click', function () { docs.push({ kind: kinds[0], name: '', datas: null }); render(); });
    }
    render();
    return { docs: docs };
  }

  /* ------------------------------------------------ shell */
  function shell(container, opts) {
    container.innerHTML = '';
    var root = PC.h('div', 'pc_wizard o_content_anim');
    root.innerHTML = '<div class="pc_wizard_head"><h2>' + PC.escape(opts.title) + '</h2><p>' + PC.escape(opts.subtitle || '') + '</p>' +
      '<div class="pc_stepper" id="pc_wiz_stepper"></div></div>' +
      '<div class="pc_wizard_body"><div id="pc_wiz_error" class="pc_note pc_note_danger" style="display:none"><span>✕</span><div id="pc_wiz_error_list"></div></div>' +
      '<div id="pc_wiz_body"></div></div>' +
      '<div class="pc_wizard_footer"><div class="left"><button type="button" class="btn btn-link" id="pc_wiz_exit">← Back to records</button></div>' +
      '<div class="right" id="pc_wiz_footer"></div></div>';
    container.appendChild(root);
    var api = {
      root: root, stepper: root.querySelector('#pc_wiz_stepper'), body: root.querySelector('#pc_wiz_body'), footer: root.querySelector('#pc_wiz_footer'),
      errorBox: root.querySelector('#pc_wiz_error'), errorList: root.querySelector('#pc_wiz_error_list'), steps: opts.steps || [],
      setStep: function (cur) {
        api.stepper.innerHTML = api.steps.map(function (s, i) {
          return '<div class="pc_step' + (i === cur ? ' active' : (i < cur ? ' done' : '')) + '"><span class="num">' + (i < cur ? '✓' : (i + 1)) + '</span><span>' + PC.escape(s) + '</span></div>';
        }).join('');
      },
      clearError: function () { api.errorBox.style.display = 'none'; api.errorList.innerHTML = ''; },
      showError: function (msg) {
        api.errorList.innerHTML = String(msg || 'Something went wrong.').split('\n').map(PC.escape).join('<br>');
        api.errorBox.style.display = '';
        root.querySelector('.pc_wizard_body').scrollIntoView({ block: 'nearest' });
      },
    };
    root.querySelector('#pc_wiz_exit').addEventListener('click', function () {
      if (opts.onExit) opts.onExit();
    });
    return api;
  }

  PC.wiz = { buildOne: buildOne, build: build, block: block, selLabel: selLabel, m2oLabel: m2oLabel, docUploader: docUploader, shell: shell };

  /* ================================================ Customer wizard */
  var CUST_STEPS = ['Customer details', 'Acquisition details', 'Address registry', 'GST details', 'Client POC', 'Site details', 'Documents & create'];

  PC.openCustomerWizard = async function (container, params) {
    params = params || {};
    var ui = shell(container, {
      title: 'New Customer', subtitle: 'Create a Customer Master record — details, acquisition, address validation, GST, POCs, site and documents.',
      steps: CUST_STEPS, onExit: function () { PC.openAction('padcareone.action_customers'); },
    });
    var meta;
    try { meta = await PC.getFields('padcare.customer'); }
    catch (e) { ui.showError(PC.errText(e)); return; }
    var sel = function (n) { return ((meta[n] && meta[n].selection) || []).slice(); };
    function defState() { var s = sel('state'); var f = s.find(function (o) { return o[0] === 'Maharashtra'; }); return f ? f[0] : (s[0] ? s[0][0] : false); }
    function defGst() { var s = sel('gst_treatment'); var f = s.find(function (o) { return String(o[1]).indexOf('Regular') >= 0 && String(o[1]).indexOf('Composition') < 0; }); return f ? f[0] : (s[0] ? s[0][0] : false); }
    var values = {
      name: '', legal_name: '', logo_id: false, ifm_id: false, industry: '', customer_type: false,
      contact_name: '', contact_designation: '', email: '', phone: '',
      acquisition_type: false, acquisition_ref: '', acquisition_notes: '',
      address_mode: 'new', address_id: false, street: '', street2: '', city: '', state: defState(), zip: '', address_validated: false,
      gst_billing: '', gst_same_as_billing: true, gst_shipping: '', gst_treatment: defGst(),
      poc_name: '', poc_designation: '', poc_email: '', poc_phone: '',
      site_name: '', site_address: '', site_city: '', site_state: defState(), site_pincode: '', site_poc_name: '', site_poc_phone: '',
    };
    var docs = [];
    var step = 0, busy = false;

    function addrFields(col) {
      col.fields.push(
        { name: 'address_mode', label: 'Address mode', type: 'select', selection: sel('address_mode'), required: true,
          onChange: function () { if (step === 2) renderStep(); } },
        { name: 'address_id', label: 'Registry address', type: 'm2o', relation: 'padcare.address', domain: [['validated', '=', true]], placeholder: 'Search validated registry address…', required: true,
          visible: function (v) { return v.address_mode === 'existing'; }, hint: 'Only validated addresses from the Address Registry are listed.' },
        { name: 'street', label: 'Address line 1', placeholder: 'Plot / Street / Building', visible: function (v) { return v.address_mode !== 'existing'; }, onChange: resetValidated },
        { name: 'street2', label: 'Address line 2', placeholder: 'Landmark / Area', visible: function (v) { return v.address_mode !== 'existing'; } },
        { name: 'city', label: 'City', placeholder: 'City', visible: function (v) { return v.address_mode !== 'existing'; }, onChange: resetValidated },
        { name: 'state', label: 'State', type: 'select', selection: sel('state'), visible: function (v) { return v.address_mode !== 'existing'; }, required: true, onChange: resetValidated },
        { name: 'zip', label: 'PIN code', placeholder: '6-digit PIN code', visible: function (v) { return v.address_mode !== 'existing'; }, onChange: resetValidated }
      );
    }
    var addrRefresh = null;
    function resetValidated() { if (values.address_validated) { values.address_validated = false; if (addrRefresh) addrRefresh(); } }

    function renderStep() {
      ui.clearError();
      ui.setStep(step);
      ui.body.innerHTML = '';
      ui.footer.innerHTML = '';
      var hint = PC.h('div', 'step_hint');
      ui.body.appendChild(hint);
      if (step === 0) {
        hint.textContent = 'Step 1 · Customer details — identity, brand/Logo mapping and primary contact.';
        PC.wiz.build(ui.body, [
          { title: 'Customer identity', fields: [
            { name: 'name', label: 'Customer / Company name', placeholder: 'e.g. NovaTech Systems Pvt Ltd', required: true },
            { name: 'legal_name', label: 'Legal entity name', placeholder: 'Name as per GST / PAN records', required: true },
            { name: 'industry', label: 'Industry', placeholder: 'e.g. IT & Software', required: true },
            { name: 'customer_type', label: 'Customer type', type: 'select', selection: sel('customer_type'), required: true },
            { name: 'logo_id', label: 'Logo / Brand', type: 'm2o', relation: 'padcare.logo', placeholder: 'Search Logo Master…', required: true },
            { name: 'ifm_id', label: 'Client IFM', type: 'm2o', relation: 'padcare.ifm', placeholder: 'Search Client IFM Master…', required: true },
          ] },
          { title: 'Primary contact', fields: [
            { name: 'contact_name', label: 'Primary contact name', placeholder: 'Full name', required: true },
            { name: 'contact_designation', label: 'Designation', placeholder: 'e.g. Facilities Manager' },
            { name: 'email', label: 'Contact email', type: 'email', placeholder: 'name@company.example', required: true },
            { name: 'phone', label: 'Contact phone', type: 'tel', placeholder: '10-digit mobile number', required: true },
          ] },
        ], values);
      } else if (step === 1) {
        hint.textContent = 'Step 2 · Acquisition details — how this logo was acquired.';
        PC.wiz.build(ui.body, [
          { title: 'Acquisition', fields: [
            { name: 'acquisition_type', label: 'Acquisition type', type: 'select', selection: sel('acquisition_type'), required: true },
            { name: 'acquisition_ref', label: 'Existing customer reference', placeholder: 'Existing customer / agreement reference', required: true,
              visible: function (v) { return String(v.acquisition_type || '').indexOf('Existing') >= 0; } },
            { name: 'acquisition_notes', label: 'Acquisition notes', type: 'text', rows: 4, placeholder: 'Context, source, referral or deal notes…' },
          ] },
        ], values);
      } else if (step === 2) {
        hint.textContent = 'Step 3 · Address registry — reuse a validated registry address or add and validate a new billing address.';
        var cols = [{ title: 'Billing address', fields: [] }, { title: 'Validation' }];
        addrFields(cols[0]);
        PC.wiz.build(ui.body, cols, values);
        // second column content: validated status + button
        var second = ui.body.querySelectorAll('.o_group_col')[1];
        var box = PC.h('div', 'pc_address_valid');
        var btn = PC.h('button', 'btn btn-primary btn-sm', '✓ Validate address'); btn.type = 'button'; btn.id = 'pc_validate_address';
        var status = PC.h('div'); status.id = 'pc_addr_status';
        function updateBox() {
          var existing = values.address_mode === 'existing';
          btn.style.display = existing ? 'none' : '';
          btn.disabled = existing || !!values.address_validated;
          if (existing) status.innerHTML = '<div class="o_field_help">Registry addresses are maintained in the Address Registry and are already validated. Selecting one re-validates it automatically.</div>';
          else if (values.address_validated) status.innerHTML = '<div class="pc_note pc_note_success" style="margin:6px 0"><span>✓</span><div>Address validated — format checks passed for PIN code ' + PC.escape(values.zip || '') + '.</div></div>';
          else status.innerHTML = '<div class="o_field_help">Enter address line 1, city, state and a 6-digit PIN code, then click “Validate address”. Validation is mandatory before continuing.</div>';
        }
        btn.addEventListener('click', function () {
          if (!String(values.street || '').trim() || !String(values.city || '').trim() || !/^[0-9]{6}$/.test(String(values.zip || '').trim())) {
            PC.toast('Enter address line 1, city and a valid 6-digit PIN code before validating.', 'warn'); return;
          }
          values.address_validated = true; updateBox(); PC.toast('Address validated.', 'good', 1800);
        });
        addrRefresh = updateBox;
        box.appendChild(btn); box.appendChild(status); box.appendChild(PC.h('div', 'small muted', 'Validated new addresses are added to the Address Registry when the customer is created.'));
        second.appendChild(box);
        updateBox();
        // re-evaluate validate box when address_mode changes (select onChange re-renders the step)
      } else if (step === 3) {
        hint.textContent = 'Step 4 · GST details — billing & shipping GSTIN and treatment.';
        PC.wiz.build(ui.body, [
          { title: 'GST details', fields: [
            { name: 'gst_billing', label: 'Billing GSTIN', placeholder: 'e.g. 27AABCN1234F1Z5', upper: true, required: true, hint: '15-character GSTIN — checked against the statutory format.' },
            { name: 'gst_same_as_billing', label: 'Shipping GSTIN same as billing', type: 'checkbox' },
            { name: 'gst_shipping', label: 'Shipping GSTIN', placeholder: 'e.g. 29AABCN1234F1Z5', upper: true, required: true, visible: function (v) { return !v.gst_same_as_billing; } },
            { name: 'gst_treatment', label: 'GST treatment', type: 'select', selection: sel('gst_treatment'), required: true },
          ] },
        ], values);
      } else if (step === 4) {
        hint.textContent = 'Step 5 · Client POC — the day-to-day point of contact for this account.';
        PC.wiz.build(ui.body, [
          { title: 'Onboarding POC', fields: [
            { name: 'poc_name', label: 'Client POC name', placeholder: 'Full name', required: true },
            { name: 'poc_designation', label: 'POC designation', placeholder: 'e.g. Admin Head', required: true },
            { name: 'poc_email', label: 'POC email', type: 'email', placeholder: 'poc@company.example', required: true },
            { name: 'poc_phone', label: 'POC phone', type: 'tel', placeholder: 'Contact phone number', required: true },
          ] },
        ], values);
      } else if (step === 5) {
        hint.textContent = 'Step 6 · Site details — primary service site and the client-side site POC.';
        PC.wiz.build(ui.body, [
          { title: 'Primary site', fields: [
            { name: 'site_name', label: 'Site name', placeholder: 'e.g. NovaTech HQ — Pune', required: true },
            { name: 'site_address', label: 'Site address', placeholder: 'Full site address', required: true },
            { name: 'site_city', label: 'Site city', placeholder: 'City', required: true },
            { name: 'site_state', label: 'Site state', type: 'select', selection: sel('state'), required: true },
            { name: 'site_pincode', label: 'Site PIN code', placeholder: '6-digit PIN code', required: true },
          ] },
          { title: 'Site POC', fields: [
            { name: 'site_poc_name', label: 'Site POC name', placeholder: 'Full name', required: true },
            { name: 'site_poc_phone', label: 'Site POC phone', placeholder: 'Contact phone number', required: true },
          ] },
        ], values);
      } else {
        hint.textContent = 'Step 7 · Review the details and attach at least one document, then create the customer.';
        var grid = PC.h('div', 'pc_review_grid');
        grid.innerHTML =
          block('Customer', [['Name', PC.escape(values.name)], ['Legal name', PC.escape(values.legal_name)], ['Industry', PC.escape(values.industry)], ['Type', PC.escape(PC.wiz.selLabel(meta, 'customer_type', values.customer_type))], ['Logo', m2oLabel(values.logo_id)], ['IFM', m2oLabel(values.ifm_id)]]) +
          block('Contact & POC', [['Contact', PC.escape(values.contact_name) + (values.contact_designation ? ' · ' + PC.escape(values.contact_designation) : '')], ['Email', PC.escape(values.email)], ['Phone', PC.escape(values.phone)], ['POC', PC.escape(values.poc_name) + (values.poc_designation ? ' · ' + PC.escape(values.poc_designation) : '')], ['POC email', PC.escape(values.poc_email)], ['POC phone', PC.escape(values.poc_phone)]]) +
          block('Acquisition & Address', [['Acquisition', PC.escape(PC.wiz.selLabel(meta, 'acquisition_type', values.acquisition_type))], ['Reference', PC.escape(values.acquisition_ref)], ['Mode', PC.escape(PC.wiz.selLabel(meta, 'address_mode', values.address_mode))], ['Address', values.address_mode === 'existing' ? m2oLabel(values.address_id) : PC.escape([values.street, values.street2, values.city, values.state, values.zip].filter(Boolean).join(', '))], ['Validated', values.address_mode === 'existing' || values.address_validated ? '<span class="badge badge-good">✓ Yes</span>' : '<span class="badge badge-warn">No</span>']]) +
          block('GST & Site', [['Billing GSTIN', PC.escape(values.gst_billing)], ['Shipping GSTIN', values.gst_same_as_billing ? 'Same as billing' : PC.escape(values.gst_shipping)], ['GST treatment', PC.escape(PC.wiz.selLabel(meta, 'gst_treatment', values.gst_treatment))], ['Site', PC.escape([values.site_name, values.site_address, values.site_city, values.site_state, values.site_pincode].filter(Boolean).join(', '))], ['Site POC', PC.escape(values.site_poc_name + (values.site_poc_phone ? ' · ' + values.site_poc_phone : ''))]]);
        ui.body.appendChild(grid);
        PC.wiz.docUploader(ui.body, { docs: docs, kinds: ['KYC', 'GST', 'PAN', 'Agreement', 'Other'], label: 'Customer documents', hint: 'Upload at least one document (KYC / GST certificate / PAN / Agreement…). Files are stored as ir.attachment records and downloadable from the customer form.' });
      }

      var back = PC.h('button', 'btn btn-secondary', '← Back'); back.type = 'button'; back.id = 'pc_wiz_back';
      back.disabled = step === 0;
      back.addEventListener('click', function () { if (busy || step === 0) return; step -= 1; renderStep(); });
      var next = PC.h('button', 'btn btn-primary', step === CUST_STEPS.length - 1 ? '✓ Create Customer' : 'Next →'); next.type = 'button'; next.id = 'pc_wiz_next';
      next.addEventListener('click', function () { onNext(next); });
      ui.footer.appendChild(back); ui.footer.appendChild(next);
    }

    function cleanValues() {
      var out = {};
      Object.keys(values).forEach(function (k) {
        var v = values[k];
        if (v === false || v === null || v === undefined) out[k] = false;
        else if (typeof v === 'string') out[k] = v.trim();
        else if (Array.isArray(v)) out[k] = v;
        else out[k] = v;
      });
      return out;
    }

    async function onNext(btn) {
      if (busy) return;
      ui.clearError();
      if (values.address_mode === 'new' && step === 2 && !values.address_validated) resetValidated();
      busy = true; btn.disabled = true;
      var old = btn.textContent; btn.textContent = 'Checking…';
      try {
        if (step < CUST_STEPS.length - 1) {
          await PC.api.call('padcare.customer', 'validate_wizard_step', [], { values: cleanValues(), step: step, documents: docs });
          busy = false; step += 1; renderStep();
        } else {
          var id = await PC.api.call('padcare.customer', 'create_from_wizard', [], { values: cleanValues(), documents: docs });
          busy = false;
          PC.toast('Customer created' + (id ? ' · synced to Zoho' : '') + '.', 'good');
          if (PC.onWizardDone) PC.onWizardDone('padcare.customer', id);
          if (PC.openRecord) PC.openRecord('padcare.customer', id);
        }
      } catch (e) {
        busy = false;
        ui.showError(PC.errText(e));
        if (btn.isConnected) { btn.disabled = false; btn.textContent = old; }
      }
    }
    renderStep();
  };
})(window.PC);
