/* PadCareOne ERP — shared form widgets: stage banner, sites, attachments, completion. */
(function (PC) {
  'use strict';

  var W = PC.formWidgets = PC.formWidgets || {};
  PC.readFileB64 = function (file) {
    return new Promise(function (resolve, reject) {
      var r = new FileReader();
      r.onload = function () { var s = String(r.result || ''); resolve(s.indexOf(';base64,') >= 0 ? s.split(';base64,')[1] : s); };
      r.onerror = function () { reject(new Error('Unable to read the selected file.')); };
      r.readAsDataURL(file);
    });
  };
  PC.reloadAfter = async function (ctx) {
    try { await ctx.form.afterServerChange(); } catch (e) { PC.showError(e); }
  };
  PC.wAct = function (ctx, method, args, kwargs) {
    return PC.callKw(ctx.model, method, [[ctx.resId]].concat(args || []), kwargs || {});
  };
  PC.attrBool = function (ctx, name, dflt) { return ctx.form.evalBool(ctx.el, name, dflt); };
  PC.openRecord = PC.openRecord || function () {};

  var STAGES = [
    { key: 'legal', label: 'Legal' }, { key: 'cs', label: 'CS Team' },
    { key: 'finance', label: 'Finance Team' }, { key: 'done', label: 'Completed' },
  ];
  PC.STAGES = STAGES;

  /* ------------------------------------------------ stage banner */
  W['pc-stage-banner'] = function (ctx) {
    var render = function () {
      var rec = ctx.form.record || {};
      var idx = STAGES.findIndex(function (s) { return s.key === rec.stage; });
      var html = '<div class="pc_stage_banner"><div class="pc_stage_steps">';
      STAGES.forEach(function (s, i) {
        var cls = i === idx ? ' current' : (idx > i || rec.stage === 'done' ? ' done' : '');
        html += '<span class="pc_stage_pill' + cls + '">' + (i < idx || rec.stage === 'done' ? '✓ ' : '') + PC.escape(s.label) + '</span>';
        if (i < STAGES.length - 1) html += '<span class="pc_stage_arrow">→</span>';
      });
      html += '</div>';
      if (rec.stage === 'done') {
        html += '<span class="badge badge-good">✓ Onboarding completed' + (rec.completed_on ? ' on ' + PC.escape(PC.fmtDateTime(rec.completed_on)) : '') + '</span>';
      } else if (idx >= 0) {
        html += '<span class="small muted">Current stage: <b>' + PC.escape(STAGES[idx].label) + '</b> · awaiting approval before the next team is unlocked.</span>';
      }
      html += '</div>';
      ctx.holder.innerHTML = html;
    };
    render();
    ctx.holder._pcReload = render;
  };

  /* ------------------------------------------------ applicable sites */
  W['pc-sites'] = function (ctx) {
    var render = function () {
      var rec = ctx.form.record || {};
      var avail = Array.isArray(rec.available_sites) ? rec.available_sites : [];
      var sel = Array.isArray(rec.legal_sites) ? rec.legal_sites.slice() : [];
      var ro = PC.attrBool(ctx, 'readonly', false);
      var html = '<div class="pc_sites_list' + (ro ? ' o_readonly' : '') + '">';
      if (!avail.length) html += '<div class="pc_attach_empty">No sites available for this customer yet.</div>';
      avail.forEach(function (name) {
        var checked = sel.indexOf(name) >= 0;
        html += '<label class="pc_site_check' + (checked ? ' checked' : '') + '" data-site="' + PC.escape(name) + '">' +
          '<input type="checkbox" ' + (checked ? 'checked ' : '') + (ro ? 'disabled ' : '') + '><span>' + PC.escape(name) + '</span>' +
          (checked ? '<span class="badge badge-good" style="margin-left:auto">✓ Applicable</span>' : '') + '</label>';
      });
      html += '</div>';
      if (ro) html += '<div class="o_field_help">Sites are locked for this stage.</div>';
      else html += '<div class="o_field_help">Tick every site covered by the Legal scope (customer primary site + sub-site allocations).</div>';
      ctx.holder.innerHTML = html;
      if (ro) return;
      Array.prototype.forEach.call(ctx.holder.querySelectorAll('.pc_site_check'), function (lab) {
        var cb = lab.querySelector('input');
        cb.addEventListener('change', function () {
          var site = lab.getAttribute('data-site');
          var cur = (ctx.form.record.legal_sites || []).slice();
          var i = cur.indexOf(site);
          if (cb.checked && i < 0) cur.push(site);
          if (!cb.checked && i >= 0) cur.splice(i, 1);
          if (!cur.length) { cb.checked = true; PC.toast('At least one applicable site must stay checked for Legal.', 'warn'); return; }
          ctx.form.onFieldChange('legal_sites', cur, null);
          render();
        });
      });
    };
    render();
    ctx.holder._pcReload = render;
  };

  /* ------------------------------------------------ site-wise installation details & client site POC */
  W['pc-site-details'] = function (ctx) {
    function sitesFor(rec) {
      var avail = Array.isArray(rec.available_sites) ? rec.available_sites : [];
      var legal = Array.isArray(rec.legal_sites) ? rec.legal_sites : [];
      var out = [];
      (legal.length ? legal : avail).forEach(function (s) { if (s && out.indexOf(s) < 0) out.push(s); });
      (Array.isArray(rec.cs_site_details) ? rec.cs_site_details : []).forEach(function (d) {
        if (d && d.site && out.indexOf(d.site) < 0) out.push(d.site);
      });
      return { sites: out, avail: avail };
    }
    function buildRows(rec) {
      var list = sitesFor(rec);
      var details = Array.isArray(rec.cs_site_details) ? rec.cs_site_details : [];
      var bySite = {};
      details.forEach(function (d) { if (d && d.site) bySite[d.site] = d; });
      return list.sites.map(function (site, idx) {
        var d = bySite[site] || {};
        var row = {
          site: site,
          installation_detail: d.installation_detail || '',
          poc_name: d.poc_name || '',
          poc_phone: d.poc_phone || '',
        };
        // Until the per-site rows are edited, show the legacy single site-POC values on the first site.
        if (!details.length && idx === 0) {
          row.poc_name = rec.cs_site_poc_name || '';
          row.poc_phone = rec.cs_site_poc_phone || '';
        }
        return row;
      });
    }
    function render() {
      var rec = ctx.form.record || {};
      var ro = PC.attrBool(ctx, 'readonly', false);
      var rows = buildRows(rec);
      var html = '<div class="pc_site_details' + (ro ? ' o_readonly' : '') + '">' +
        '<div class="pc_site_details_head"><div><b>Site-wise Installation Details &amp; Client Site POC</b>' +
        '<div class="o_field_help">Verify the installation detail and add the client site POC (name + 10-digit phone) for every applicable site.</div></div>' +
        '<span class="badge badge-neutral">' + rows.length + ' site' + (rows.length === 1 ? '' : 's') + '</span></div>';
      if (!rows.length) html += '<div class="pc_attach_empty">No applicable sites available for this customer yet.</div>';
      rows.forEach(function (r) {
        html += '<div class="pc_site_d_row" data-site="' + PC.escape(r.site) + '">' +
          '<div class="pc_site_d_name">🏢 ' + PC.escape(r.site) + '</div>' +
          '<div class="pc_site_d_fields">' +
            '<label>Installation detail<input type="text" data-k="installation_detail" value="' + PC.escape(r.installation_detail) + '" placeholder="e.g. Lobby wall, 2 bins + 1 VM"' + (ro ? ' disabled' : '') + '></label>' +
            '<label>Client site POC<input type="text" data-k="poc_name" value="' + PC.escape(r.poc_name) + '" placeholder="POC name"' + (ro ? ' disabled' : '') + '></label>' +
            '<label>POC phone<input type="text" data-k="poc_phone" value="' + PC.escape(r.poc_phone) + '" placeholder="10-digit phone"' + (ro ? ' disabled' : '') + '></label>' +
          '</div></div>';
      });
      html += '</div>';
      ctx.holder.innerHTML = html;
      if (ro) return;
      Array.prototype.forEach.call(ctx.holder.querySelectorAll('.pc_site_d_row'), function (rowEl) {
        Array.prototype.forEach.call(rowEl.querySelectorAll('input[data-k]'), function (inp) {
          inp.addEventListener('input', function () {
            var rows2 = [];
            Array.prototype.forEach.call(ctx.holder.querySelectorAll('.pc_site_d_row'), function (re) {
              var item = { site: re.getAttribute('data-site'), installation_detail: '', poc_name: '', poc_phone: '' };
              Array.prototype.forEach.call(re.querySelectorAll('input[data-k]'), function (i2) {
                item[i2.getAttribute('data-k')] = String(i2.value || '').trim();
              });
              rows2.push(item);
            });
            ctx.form.onFieldChange('cs_site_details', rows2, null);
          });
        });
      });
    }
    render();
    ctx.holder._pcReload = render;
  };

  /* ------------------------------------------------ attachments */
  var DOCS = {
    customer_doc: { field: 'customer_doc_ids', add: false },
    so_doc: { field: 'doc_ids', add: 'so' },
    legal_doc: { field: 'legal_doc_ids', add: 'onb' },
    cs_proof: { field: 'cs_proof_doc_ids', add: 'onb' },
    fin_invoice_doc: { field: 'fin_invoice_doc_ids', add: 'onb' },
    fin_gst_doc: { field: 'fin_gst_doc_ids', add: 'onb' },
    fin_pan_doc: { field: 'fin_pan_doc_ids', add: 'onb' },
  };

  W['pc-attachments'] = function (ctx) {
    var resField = ctx.attrs.res_field || 'customer_doc';
    var cfg = DOCS[resField] || { field: resField + '_ids', add: false };
    var label = ctx.attrs.label || 'Documents';
    var kinds = (ctx.attrs.kinds || 'Document').split('|').map(function (k) { return k.trim(); }).filter(Boolean);
    var hasOnboarding = null;

    function canAdd(ro) {
      if (ro || !cfg.add) return false;
      if (cfg.add === 'so') {
        var rec = ctx.form.record || {};
        if (!PC.hasGroup('padcareone.group_onboarding')) return false;
        if (rec.state !== 'submitted') return false;
        return hasOnboarding !== true;
      }
      return true;
    }

    function render() {
      var rec = ctx.form.record || {};
      var rows = Array.isArray(rec[cfg.field]) ? rec[cfg.field] : [];
      var ro = PC.attrBool(ctx, 'readonly', false);
      var add = canAdd(ro) && ctx.resId;
      var html = '<div class="pc_attach_box"><div class="pc_attach_title"><span>📎 ' + PC.escape(label) + '</span>' +
        '<span class="badge ' + (rows.length ? 'badge-good' : 'badge-neutral') + '">' + rows.length + ' file' + (rows.length === 1 ? '' : 's') + '</span></div>';
      if (rows.length) {
        html += '<div class="pc_attach_rows">';
        rows.forEach(function (d) {
          html += '<div class="pc_attach_row" data-att="' + d.id + '"><span class="doc_ic">' + (d.mimetype === 'application/pdf' ? '📄' : '📎') + '</span>' +
            '<div class="doc_main"><a class="doc_name" href="' + PC.escape(d.url || ('/web/content/' + d.id + '?download=true')) + '" target="_blank" rel="noopener" title="Download ' + PC.escape(d.name) + '">' + PC.escape(d.name) + '</a>' +
            '<div class="doc_meta">' + PC.escape(d.kind || 'Document') + ' · ' + PC.escape(d.size_label || '') +
            (d.uploaded_by ? ' · by ' + PC.escape(d.uploaded_by) : '') + (d.uploaded_on ? ' · ' + PC.escape(PC.fmtDateTime(d.uploaded_on)) : '') + '</div></div>';
          if (add) html += '<button type="button" class="btn btn-sm btn-danger pc_att_remove" data-att="' + d.id + '" title="Remove document">Remove</button>';
          html += '</div>';
        });
        html += '</div>';
      } else {
        html += '<div class="pc_attach_empty">No documents attached yet.' + (cfg.add ? ' Upload the required document below.' : '') + '</div>';
      }
      if (add) {
        html += '<div class="pc_attach_add">' +
          '<select class="pc_att_kind" aria-label="Document type">' + kinds.map(function (k) { return '<option value="' + PC.escape(k) + '">' + PC.escape(k) + '</option>'; }).join('') + '</select>' +
          '<input type="file" class="pc_att_file" aria-label="Choose file">' +
          '<input type="text" class="pc_att_name" placeholder="Document name (auto from file if empty)" aria-label="Document name">' +
          '<button type="button" class="btn btn-primary btn-sm pc_att_add">+ Attach</button></div>';
        html += '<div class="o_field_help">Leave the file empty to attach a simulated PDF placeholder. Max one file per click.</div>';
      } else if (cfg.add && !ro && !ctx.resId) {
        html += '<div class="o_field_help">Save the record first to attach documents.</div>';
      } else if (cfg.add === 'so' && !ro) {
        if (PC.hasGroup('padcareone.group_onboarding') && ctx.form.record && ctx.form.record.state === 'submitted' && hasOnboarding === true) {
          html += '<div class="o_field_help">Documents are locked because onboarding has already started.</div>';
        } else if (!PC.hasGroup('padcareone.group_onboarding')) {
          html += '<div class="o_field_help">Only the Onboarding team can attach Sales Order documents.</div>';
        }
      }
      html += '</div>';
      ctx.holder.innerHTML = html;

      var addBtn = ctx.holder.querySelector('.pc_att_add');
      if (addBtn) addBtn.addEventListener('click', async function () {
        var kind = ctx.holder.querySelector('.pc_att_kind').value;
        var fileEl = ctx.holder.querySelector('.pc_att_file');
        var nameEl = ctx.holder.querySelector('.pc_att_name');
        var file = fileEl && fileEl.files && fileEl.files[0];
        var name = (nameEl.value || '').trim() || (file ? file.name : (kind + '.pdf'));
        addBtn.disabled = true; addBtn.textContent = 'Attaching…';
        try {
          var datas = file ? await PC.readFileB64(file) : null;
          await PC.wAct(ctx, 'add_document', [], { res_field: resField, kind: kind, name: name, datas: datas });
          PC.toast('Document "' + name + '" attached.', 'good', 2200);
          await PC.reloadAfter(ctx);
        } catch (e) { PC.showError(e); if (addBtn.isConnected) { addBtn.disabled = false; addBtn.textContent = '+ Attach'; } }
      });
      Array.prototype.forEach.call(ctx.holder.querySelectorAll('.pc_att_remove'), function (btn) {
        btn.addEventListener('click', async function () {
          var attId = parseInt(btn.getAttribute('data-att'), 10);
          if (!(await PC.confirm('Remove document?', 'The attachment will be deleted from this record. A chatter entry records the removal.', 'Remove', { danger: true }))) return;
          btn.disabled = true;
          try {
            await PC.wAct(ctx, 'remove_document', [], { attachment_id: attId });
            PC.toast('Document removed.', 'info', 2000);
            await PC.reloadAfter(ctx);
          } catch (e) { PC.showError(e); btn.disabled = false; }
        });
      });
    }

    render();
    ctx.holder._pcReload = render;
    if (cfg.add === 'so' && ctx.resId) {
      PC.api.searchCount('padcare.onboarding', [['sale_order_id', '=', ctx.resId]]).then(function (c) {
        hasOnboarding = (c || 0) > 0; render();
      }).catch(function () { hasOnboarding = false; });
    }
  };

  /* ------------------------------------------------ completion summary */
  W['pc-completion'] = function (ctx) {
    var render = function () {
      var r = ctx.form.record || {};
      var done = r.stage === 'done';
      var html = '';
      if (done) {
        html += '<div class="pc_completion_done"><h3>🎉 Onboarding completed</h3>' +
          '<div>Completed on <b>' + PC.escape(PC.fmtDateTime(r.completed_on)) + '</b>' + (r.fin_approved_by_id ? ' by ' + PC.escape(r.fin_approved_by_id[1]) : '') + '. ' +
          'The Customer Master is now marked <b>Onboarded</b> and the Sales Order is closed for onboarding.</div>' +
          '<div class="pc_sync_row">' +
            '<span class="badge badge-good">✓ Legal synced to Zoho</span><span class="badge badge-good">✓ CS synced to Zoho</span>' +
            '<span class="badge badge-good">✓ Finance synced to Zoho</span><span class="badge badge-good">✓ Completion synced to Zoho</span>' +
          '</div></div>';
      } else {
        var labels = { legal: 'Legal', cs: 'CS Team', finance: 'Finance Team' };
        html += '<div class="pc_note pc_note_info"><span>ℹ</span><div>This onboarding is currently at the <b>' + PC.escape(labels[r.stage] || r.stage || '—') + '</b> stage. ' +
          'Each stage is approved on its own tab and the next team unlocks automatically. Legal, CS and Finance approvals are recorded in the Approval Trail below and in the chatter.</div></div>';
      }
      html += '<div class="pc_trail">';
      [['legal', 'Legal', r.legal_approved, r.legal_approved_by_id, r.legal_approved_on],
       ['cs', 'CS Team', r.cs_approved, r.cs_approved_by_id, r.cs_approved_on],
       ['finance', 'Finance Team', r.fin_approved, r.fin_approved_by_id, r.fin_approved_on]].forEach(function (s) {
        html += '<div class="pc_trail_card"><b>' + s[1] + ' ' + (s[2] ? '<span class="badge badge-good">✓ Approved</span>' : '<span class="badge badge-neutral">Pending</span>') + '</b>' +
          (s[2] ? '<div class="who">' + PC.escape(s[3] ? s[3][1] : '—') + '</div><div class="who">' + PC.escape(PC.fmtDateTime(s[4])) + '</div>'
                : '<div class="who">Not approved yet</div>') + '</div>';
      });
      html += '</div>';
      html += '<div class="pc_sync_row">';
      if (r.legal_agreement_id) html += '<button type="button" class="btn btn-secondary btn-sm" id="pc_open_agreement">📄 Open linked agreement</button>';
      if (r.customer_id && r.customer_id[0]) html += '<button type="button" class="btn btn-secondary btn-sm" id="pc_open_customer">🏢 Open customer</button>';
      if (r.sale_order_id && r.sale_order_id[0]) html += '<button type="button" class="btn btn-secondary btn-sm" id="pc_open_so">🛒 Open sales order</button>';
      html += '</div>';
      ctx.holder.innerHTML = html;
      var oa = ctx.holder.querySelector('#pc_open_agreement');
      if (oa) oa.addEventListener('click', function () { PC.openRecord('padcare.agreement', r.legal_agreement_id[0]); });
      var oc = ctx.holder.querySelector('#pc_open_customer');
      if (oc) oc.addEventListener('click', function () { PC.openRecord('padcare.customer', r.customer_id[0]); });
      var os = ctx.holder.querySelector('#pc_open_so');
      if (os) os.addEventListener('click', function () { PC.openRecord('padcare.sale.order', r.sale_order_id[0]); });
    };
    render();
    ctx.holder._pcReload = render;
  };
})(window.PC);
