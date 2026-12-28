/* PadCareOne ERP — Odoo-style list view: search, filters, custom filter builder,
 * group-by (with custom groups), multi-select + bulk actions, pager, arch-driven columns. */
(function (PC) {
  'use strict';

  function children(el) {
    var out = [];
    for (var n = el.firstChild; n; n = n.nextSibling) if (n.nodeType === 1) out.push(n);
    return out;
  }
  function parseArch(arch) {
    var doc = new DOMParser().parseFromString('<root>' + (arch || '') + '</root>', 'text/xml');
    var list = doc.querySelector('list') || doc.querySelector('form');
    var cols = [];
    var formEl = doc.querySelector('form');
    var createLabel = (list && list.getAttribute('create_label')) || (formEl && formEl.getAttribute('create_label')) || 'New';
    if (!list) return { cols: cols, searchFields: [], order: '', title: '', createLabel: createLabel };
    children(list).forEach(function (ch) {
      if (ch.tagName.toLowerCase() !== 'field') return;
      cols.push({
        name: ch.getAttribute('name'), widget: ch.getAttribute('widget') || '',
        string: ch.getAttribute('string') || '', groups: ch.getAttribute('groups') || '',
      });
    });
    return {
      cols: cols,
      searchFields: (list.getAttribute('search_field') || '').split(',').map(function (s) { return s.trim(); }).filter(Boolean),
      order: list.getAttribute('default_order') || '',
      title: list.getAttribute('string') || '',
      createLabel: createLabel,
    };
  }

  function cellHtml(col, meta, val) {
    meta = meta || { type: 'char' };
    var t = meta.type || 'char';
    if (col.widget === 'monetary' || t === 'monetary') {
      if (val === false || val === null || val === undefined || val === '') return '';
      return '<span class="nowrap">' + PC.escape(PC.money(val)) + '</span>';
    }
    if (t === 'boolean' || col.widget === 'boolean') {
      if (val === undefined || val === null || val === false) return '<span class="muted" title="No">✕</span>';
      return '<span style="color:#1f8f3f;font-weight:700" title="Yes">✓</span>';
    }
    if (t === 'selection') {
      var label = PC.selectionLabel(val, meta);
      if (col.widget === 'badge') return PC.badge(label, PC.badgeClass(val));
      return PC.escape(label);
    }
    var text = PC.textValue(meta, val);
    if (col.widget === 'badge') {
      if (!text) return '';
      return PC.badge(text, PC.badgeClass(text));
    }
    return PC.escape(text);
  }

  var NUM_TYPES = ['monetary', 'float', 'integer'];
  var FILTERABLE = ['char', 'text', 'html', 'integer', 'float', 'monetary', 'numeric', 'selection', 'boolean', 'date', 'datetime', 'many2one'];

  function csvCell(v) {
    var s = (v === false || v === null || v === undefined) ? '' : String(v);
    if (/[",\n\r]/.test(s)) s = '"' + s.replace(/"/g, '""') + '"';
    return s;
  }
  function downloadCsv(filename, text) {
    try {
      var blob = new Blob(["\ufeff" + text], { type: 'text/csv;charset=utf-8;' });
      var a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 800);
    } catch (e) { PC.showError(e, 'Export'); }
  }

  PC.renderList = async function (container, opts) {
    opts = opts || {};
    var model = opts.model;
    var token = {};
    PC._listToken = token;
    var arch = parseArch(opts.arch || '');
    var fields = await PC.getFields(model);
    if (PC._listToken !== token) return null;
    var cols = arch.cols.filter(function (c) { return PC.groupsOk(c.groups); });
    var fieldNames = cols.map(function (c) { return c.name; });
    if (fieldNames.indexOf('id') < 0) fieldNames.push('id');
    var limit = opts.limit || 80, offset = 0, search = '', order = arch.order || '', total = 0, rows = [], loading = false;
    var selected = {};                       // id -> record
    var activeFilters = [];                  // {key, label, domain:[[...]]}
    var groupBys = [];                       // [{field, label}]
    var collapsed = {};                      // group key -> true
    var groupedRows = [];                    // flat rendered structure [{type:'group',...}|{type:'row', rec}]
    var groupedTruncated = false;
    var GROUP_FETCH_LIMIT = 2000;

    function fieldLabel(name) {
      if (name === 'id') return 'ID';
      var m = fields[name];
      return (m && m.string) || name.replace(/_/g, ' ').replace(/\b\w/g, function (c) { return c.toUpperCase(); });
    }
    function metaOf(name) { return fields[name] || { type: 'char' }; }

    var root = PC.h('div', 'o_list_view o_content_anim');
    root.innerHTML =
      '<div class="o_list_control">' +
        '<div class="o_search_wrap">' +
          '<div class="o_search"><input id="pc_list_search" type="search" placeholder="Search ' + PC.escape(PC.escape(opts.name || arch.title || 'records')) + '…" autocomplete="off" aria-label="Search"></div>' +
          '<div class="o_list_dd_btn" id="pc_filter_dd">' +
            '<button type="button" class="btn btn-secondary btn-sm" id="pc_list_filters_btn" aria-haspopup="true" title="Filters">⛃ Filters</button>' +
            '<div class="o_list_dd_menu" id="pc_filter_menu" role="menu"></div>' +
          '</div>' +
          '<div class="o_list_dd_btn" id="pc_group_dd">' +
            '<button type="button" class="btn btn-secondary btn-sm" id="pc_list_group_btn" aria-haspopup="true" title="Group By">▤ Group By</button>' +
            '<div class="o_list_dd_menu" id="pc_group_menu" role="menu"></div>' +
          '</div>' +
        '</div>' +
        '<span class="o_list_count" id="pc_list_count">Loading…</span>' +
        '<span class="spacer"></span>' +
        '<span id="pc_list_actions" style="display:flex;gap:6px;flex-wrap:wrap"></span>' +
      '</div>' +
      '<div class="o_list_facets" id="pc_list_facets"></div>' +
      '<div class="o_list_bulkbar" id="pc_list_bulkbar"></div>' +
      '<div class="o_list_scroll"><table class="o_list_table"><thead></thead><tbody></tbody></table></div>' +
      '<div class="o_list_empty hidden" id="pc_list_empty"></div>' +
      '<div class="o_pager" id="pc_list_pager"></div>';
    container.innerHTML = '';
    container.appendChild(root);
    var searchInput = root.querySelector('#pc_list_search');
    var countEl = root.querySelector('#pc_list_count');
    var thead = root.querySelector('thead'), tbody = root.querySelector('tbody');
    var emptyEl = root.querySelector('#pc_list_empty'), pagerEl = root.querySelector('#pc_list_pager');
    var actionsEl = root.querySelector('#pc_list_actions');
    var facetsEl = root.querySelector('#pc_list_facets');
    var bulkBar = root.querySelector('#pc_list_bulkbar');
    var filterDd = root.querySelector('#pc_filter_dd'), filterMenu = root.querySelector('#pc_filter_menu');
    var groupDd = root.querySelector('#pc_group_dd'), groupMenu = root.querySelector('#pc_group_menu');

    if (opts.canCreate !== false && PC.can(model, 'create')) {
      var newBtn = PC.h('button', 'btn btn-primary btn-sm', '+ ' + (arch.createLabel || 'New'));
      newBtn.type = 'button'; newBtn.id = 'pc_list_new';
      newBtn.addEventListener('click', function () { if (opts.onCreate) opts.onCreate(); else PC.openNew(model); });
      actionsEl.appendChild(newBtn);
    }

    /* ------------------------------------------------ header */
    var tr = document.createElement('tr');
    var chkTh = PC.h('th', 'o_list_chk_col');
    var selAll = document.createElement('input');
    selAll.type = 'checkbox'; selAll.id = 'pc_list_sel_all'; selAll.title = 'Select all'; selAll.setAttribute('aria-label', 'Select all');
    selAll.addEventListener('click', function (ev) { ev.stopPropagation(); });
    selAll.addEventListener('change', function () {
      if (selAll.checked) rows.forEach(function (r) { selected[r.id] = r; });
      else selected = {};
      renderRows(); updateBulkBar();
    });
    chkTh.appendChild(selAll);
    tr.appendChild(chkTh);
    cols.forEach(function (c) {
      var meta = fields[c.name] || { type: 'char' };
      var th = PC.h('th', '', c.string || meta.string || c.name);
      if (NUM_TYPES.indexOf(meta.type) >= 0) th.className = 'num';
      tr.appendChild(th);
    });
    thead.appendChild(tr);

    /* ------------------------------------------------ domain + facets */
    function buildDomain() {
      var dom = (opts.domain || []).slice();
      activeFilters.forEach(function (f) {
        f.domain.forEach(function (leaf) { dom.push(leaf); });
      });
      var term = search.trim();
      if (term && arch.searchFields.length) {
        var t = term;
        if (arch.searchFields.length === 1) dom.push([arch.searchFields[0], 'ilike', t]);
        else {
          dom.push('|');
          for (var i = 0; i < arch.searchFields.length - 1; i++) dom.push('|');
          arch.searchFields.forEach(function (f) { dom.push([f, 'ilike', t]); });
        }
      }
      return dom;
    }

    function addFilter(f) {
      if (!activeFilters.some(function (x) { return x.key === f.key; })) activeFilters.push(f);
      offset = 0; load();
    }
    function toggleFilter(f) {
      var i = activeFilters.findIndex(function (x) { return x.key === f.key; });
      if (i >= 0) activeFilters.splice(i, 1); else activeFilters.push(f);
      offset = 0; load();
    }
    function removeFilter(key) {
      activeFilters = activeFilters.filter(function (x) { return x.key !== key; });
      offset = 0; load();
    }
    function toggleGroup(field) {
      var i = groupBys.findIndex(function (g) { return g.field === field; });
      if (i >= 0) groupBys.splice(i, 1);
      else {
        groupBys.push({ field: field, label: fieldLabel(field) });
        if (groupBys.length > 2) groupBys.shift();
      }
      offset = 0; load();
    }
    function removeGroup(field) {
      groupBys = groupBys.filter(function (g) { return g.field !== field; });
      offset = 0; load();
    }

    function renderFacets() {
      var html = '';
      activeFilters.forEach(function (f) {
        html += '<span class="o_list_facet" data-facet="' + PC.escape(f.key) + '"><b>' + PC.escape(f.label) + '</b><button type="button" data-remove-filter="' + PC.escape(f.key) + '" title="Remove filter" aria-label="Remove filter">✕</button></span>';
      });
      groupBys.forEach(function (g) {
        html += '<span class="o_list_facet" data-group="' + PC.escape(g.field) + '"><b>Group by: ' + PC.escape(g.label) + '</b><button type="button" data-remove-group="' + PC.escape(g.field) + '" title="Remove group" aria-label="Remove group">✕</button></span>';
      });
      html += '<button type="button" class="o_list_facet_add" id="pc_facet_custom_filter">+ Custom Filter</button>';
      html += '<button type="button" class="o_list_facet_add" id="pc_facet_custom_group">+ Custom Group</button>';
      facetsEl.innerHTML = html;
      Array.prototype.forEach.call(facetsEl.querySelectorAll('[data-remove-filter]'), function (b) {
        b.addEventListener('click', function () { removeFilter(b.getAttribute('data-remove-filter')); });
      });
      Array.prototype.forEach.call(facetsEl.querySelectorAll('[data-remove-group]'), function (b) {
        b.addEventListener('click', function () { removeGroup(b.getAttribute('data-remove-group')); });
      });
      var cf = facetsEl.querySelector('#pc_facet_custom_filter');
      if (cf) cf.addEventListener('click', function () { openCustomFilter(); });
      var cg = facetsEl.querySelector('#pc_facet_custom_group');
      if (cg) cg.addEventListener('click', function () { openCustomGroup(); });
    }

    /* ------------------------------------------------ Filters dropdown */
    function orderedFieldNames() {
      var out = cols.map(function (c) { return c.name; });
      Object.keys(fields).sort(function (a, b) {
        return fieldLabel(a).localeCompare(fieldLabel(b));
      }).forEach(function (n) { if (out.indexOf(n) < 0) out.push(n); });
      return out.filter(function (n) { return n !== 'id'; });
    }

    function buildPredefinedFilters() {
      var out = [];
      var seen = {};
      orderedFieldNames().forEach(function (fn) {
        var m = fields[fn];
        if (!m) return;
        if (m.type === 'selection' && Array.isArray(m.selection)) {
          m.selection.forEach(function (opt) {
            var key = 'f:' + fn + ':=:' + JSON.stringify(opt[0]);
            if (seen[key]) return; seen[key] = 1;
            out.push({
              key: key, field: fn, label: fieldLabel(fn) + ': ' + opt[1],
              domain: [[fn, '=', opt[0]]],
            });
          });
        } else if (m.type === 'boolean') {
          [['true', 'Yes'], ['false', 'No']].forEach(function (o) {
            var key = 'f:' + fn + ':=' + o[0];
            if (seen[key]) return; seen[key] = 1;
            out.push({ key: key, field: fn, label: fieldLabel(fn) + ': ' + o[1], domain: [[fn, '=', o[0] === 'true']] });
          });
        }
      });
      return out;
    }

    var predefFilters = buildPredefinedFilters();
    var filterSearchTerm = '';

    function renderFilterMenu() {
      var term = filterSearchTerm.trim().toLowerCase();
      var html = '<button type="button" class="dd_item" data-ff-custom="1" style="font-weight:700;color:#0b6658">✚ Custom Filter…</button><div class="dd_sep"></div>';
      var shown = 0, totalMatched = 0;
      predefFilters.forEach(function (f, idx) {
        if (term && f.label.toLowerCase().indexOf(term) < 0) return;
        totalMatched++;
        if (shown >= 60) return;
        shown++;
        var on = activeFilters.some(function (x) { return x.key === f.key; });
        html += '<button type="button" class="dd_item' + (on ? ' active' : '') + '" data-ff-idx="' + idx + '"><span class="tick">' + (on ? '✓' : '') + '</span><span>' + PC.escape(f.label) + '</span></button>';
      });
      if (!totalMatched) html += '<div class="small muted" style="padding:6px 8px">No matching filters. Try a custom filter.</div>';
      else if (totalMatched > shown) html += '<div class="small muted" style="padding:6px 8px">+' + (totalMatched - shown) + ' more — type to narrow the list.</div>';
      filterMenu.innerHTML = '<input type="text" class="dd_input" id="pc_filter_menu_search" placeholder="Search filters…" autocomplete="off" value="' + PC.escape(filterSearchTerm) + '">' + html;
      var si = filterMenu.querySelector('#pc_filter_menu_search');
      if (si) {
        si.addEventListener('click', function (ev) { ev.stopPropagation(); });
        si.addEventListener('input', function () {
          filterSearchTerm = si.value;
          var pos = si.selectionStart;
          renderFilterMenu();
          var si2 = filterMenu.querySelector('#pc_filter_menu_search');
          if (si2) { si2.focus(); try { si2.setSelectionRange(pos, pos); } catch (e) { /* ignore */ } }
        });
      }
      var cbtn = filterMenu.querySelector('[data-ff-custom]');
      if (cbtn) cbtn.addEventListener('click', function () { closeMenus(); openCustomFilter(); });
      Array.prototype.forEach.call(filterMenu.querySelectorAll('[data-ff-idx]'), function (b) {
        b.addEventListener('click', function () {
          var f = predefFilters[parseInt(b.getAttribute('data-ff-idx'), 10)];
          renderFilterMenu(); // keep open so users can toggle multiple
          toggleFilter(f);
        });
      });
    }

    /* ------------------------------------------------ Group By dropdown */
    function groupableFields() {
      return orderedFieldNames().filter(function (fn) {
        var m = fields[fn];
        return m && ['selection', 'boolean', 'many2one', 'date', 'datetime'].indexOf(m.type) >= 0;
      });
    }
    function renderGroupMenu() {
      var html = '<button type="button" class="dd_item" data-fg-custom="1" style="font-weight:700;color:#0b6658">✚ Custom Group By…</button><div class="dd_sep"></div><div class="dd_head">Group records by</div>';
      groupableFields().forEach(function (fn) {
        var on = groupBys.some(function (g) { return g.field === fn; });
        html += '<button type="button" class="dd_item' + (on ? ' active' : '') + '" data-fg-field="' + PC.escape(fn) + '"><span class="tick">' + (on ? '✓' : '') + '</span><span>' + PC.escape(fieldLabel(fn)) + '</span></button>';
      });
      groupMenu.innerHTML = html;
      var cbtn = groupMenu.querySelector('[data-fg-custom]');
      if (cbtn) cbtn.addEventListener('click', function () { closeMenus(); openCustomGroup(); });
      Array.prototype.forEach.call(groupMenu.querySelectorAll('[data-fg-field]'), function (b) {
        b.addEventListener('click', function () {
          toggleGroup(b.getAttribute('data-fg-field'));
          renderGroupMenu();
        });
      });
    }

    function closeMenus() {
      filterDd.classList.remove('open'); groupDd.classList.remove('open');
      filterMenu.classList.remove('open'); groupMenu.classList.remove('open');
    }
    root.querySelector('#pc_list_filters_btn').addEventListener('click', function (ev) {
      ev.stopPropagation();
      var willOpen = !filterMenu.classList.contains('open');
      closeMenus();
      if (willOpen) { renderFilterMenu(); filterDd.classList.add('open'); filterMenu.classList.add('open'); }
    });
    root.querySelector('#pc_list_group_btn').addEventListener('click', function (ev) {
      ev.stopPropagation();
      var willOpen = !groupMenu.classList.contains('open');
      closeMenus();
      if (willOpen) { renderGroupMenu(); groupDd.classList.add('open'); groupMenu.classList.add('open'); }
    });
    function outsideClick(ev) {
      if (!root.isConnected) { document.removeEventListener('click', outsideClick); return; }
      if (!ev.target.closest || !ev.target.closest('.o_list_dd_btn')) closeMenus();
    }
    document.addEventListener('click', outsideClick);

    /* ------------------------------------------------ Custom filter builder */
    function openCustomFilter() {
      var ff = orderedFieldNames().filter(function (fn) { return fields[fn] && FILTERABLE.indexOf(fields[fn].type) >= 0; });
      var wrap = document.createElement('div');
      wrap.className = 'o_cf_modal';
      var fOpts = ff.map(function (fn) { return '<option value="' + PC.escape(fn) + '">' + PC.escape(fieldLabel(fn)) + '</option>'; }).join('');
      wrap.innerHTML =
        '<div class="o_cf_row"><label for="o_cf_field">Field</label><select id="o_cf_field">' + fOpts + '</select></div>' +
        '<div class="o_cf_row"><label for="o_cf_op">Condition</label><select id="o_cf_op"></select></div>' +
        '<div class="o_cf_row" id="o_cf_val_row"><label for="o_cf_val">Value</label><div id="o_cf_val_wrap"></div></div>';
      var fieldSel = wrap.querySelector('#o_cf_field');
      var opSel = wrap.querySelector('#o_cf_op');
      var valWrap = wrap.querySelector('#o_cf_val_wrap');
      var valRow = wrap.querySelector('#o_cf_val_row');

      function opsFor(meta) {
        var t = meta.type;
        if (t === 'selection') return [['=', 'is'], ['!=', 'is not'], ['set', 'is set'], ['notset', 'is not set']];
        if (t === 'boolean') return [['=', 'is']];
        if (t === 'many2one') return [['contains', 'contains'], ['set', 'is set'], ['notset', 'is not set']];
        if (t === 'date' || t === 'datetime') return [['>=', 'on or after'], ['<=', 'on or before'], ['=', 'on'], ['set', 'is set'], ['notset', 'is not set']];
        if (['integer', 'float', 'monetary', 'numeric'].indexOf(t) >= 0) return [['=', 'equals'], ['!=', 'is not'], ['>', 'is greater than'], ['>=', 'is greater than or equal to'], ['<', 'is less than'], ['<=', 'is less than or equal to'], ['set', 'is set'], ['notset', 'is not set']];
        return [['ilike', 'contains'], ['not ilike', 'does not contain'], ['=', 'equals'], ['!=', 'is not'], ['set', 'is set'], ['notset', 'is not set']];
      }
      function refreshOps() {
        var meta = metaOf(fieldSel.value);
        opSel.innerHTML = opsFor(meta).map(function (o) { return '<option value="' + o[0] + '">' + o[1] + '</option>'; }).join('');
        refreshVal();
      }
      function refreshVal() {
        var fn = fieldSel.value, meta = metaOf(fn), op = opSel.value;
        if (op === 'set' || op === 'notset') { valRow.style.display = 'none'; valWrap.innerHTML = ''; return; }
        valRow.style.display = '';
        if (meta.type === 'selection' && Array.isArray(meta.selection)) {
          valWrap.innerHTML = '<select id="o_cf_val">' + meta.selection.map(function (o) { return '<option value="' + PC.escape(o[0]) + '">' + PC.escape(o[1]) + '</option>'; }).join('') + '</select>';
        } else if (meta.type === 'boolean') {
          valWrap.innerHTML = '<select id="o_cf_val"><option value="true">Yes</option><option value="false">No</option></select>';
        } else if (meta.type === 'date') {
          valWrap.innerHTML = '<input type="date" id="o_cf_val" value="' + PC.today() + '">';
        } else if (meta.type === 'datetime') {
          valWrap.innerHTML = '<input type="date" id="o_cf_val" value="' + PC.today() + '">';
        } else if (['integer', 'float', 'monetary', 'numeric'].indexOf(meta.type) >= 0) {
          valWrap.innerHTML = '<input type="number" step="any" id="o_cf_val" placeholder="Number">';
        } else {
          valWrap.innerHTML = '<input type="text" id="o_cf_val" placeholder="' + (meta.type === 'many2one' ? 'Name contains…' : 'Value…') + '">';
        }
      }
      fieldSel.addEventListener('change', refreshOps);
      opSel.addEventListener('change', refreshVal);
      refreshOps();

      PC.modal({
        title: 'Custom Filter', width: 520, body: wrap,
        buttons: [
          { label: 'Cancel', class: 'btn-secondary' },
          { label: 'Add Filter', class: 'btn-primary', onClick: function () {
            var fn = fieldSel.value, meta = metaOf(fn), op = opSel.value;
            var label = fieldLabel(fn);
            var valEl = wrap.querySelector('#o_cf_val');
            var raw = valEl ? valEl.value : '';
            var dom = [], val = raw, desc = '';
            if (op === 'set') { dom.push([fn, '!=', false]); desc = label + ' is set'; }
            else if (op === 'notset') { dom.push([fn, '=', false]); desc = label + ' is not set'; }
            else if (meta.type === 'boolean') { val = raw === 'true'; dom.push([fn, '=', val]); desc = label + ': ' + (val ? 'Yes' : 'No'); }
            else if (meta.type === 'selection') { dom.push([fn, op, raw]); desc = label + (op === '=' ? ': ' : ' is not ') + PC.selectionLabel(raw, meta); }
            else if (meta.type === 'many2one') {
              if (!String(raw).trim()) { PC.toast('Enter a value for the filter.', 'warn'); return false; }
              dom.push([fn + '.name', 'ilike', String(raw).trim()]); desc = label + ' contains "' + String(raw).trim() + '"';
            }
            else if (meta.type === 'date' || meta.type === 'datetime') {
              if (!raw) { PC.toast('Pick a date for the filter.', 'warn'); return false; }
              if (meta.type === 'datetime') {
                if (op === '=') { dom.push([fn, '>=', raw + ' 00:00:00']); dom.push([fn, '<=', raw + ' 23:59:59']); }
                else if (op === '>=') dom.push([fn, '>=', raw + ' 00:00:00']);
                else if (op === '<=') dom.push([fn, '<=', raw + ' 23:59:59']);
                else dom.push([fn, op, raw]);
              } else dom.push([fn, op, raw]);
              desc = label + ' ' + opSel.options[opSel.selectedIndex].text + ' ' + PC.fmtDate(raw);
            }
            else if (['integer', 'float', 'monetary', 'numeric'].indexOf(meta.type) >= 0) {
              if (raw === '') { PC.toast('Enter a number for the filter.', 'warn'); return false; }
              val = Number(raw); dom.push([fn, op, val]);
              desc = label + ' ' + opSel.options[opSel.selectedIndex].text + ' ' + val;
            }
            else {
              if (!String(raw).trim()) { PC.toast('Enter a value for the filter.', 'warn'); return false; }
              val = String(raw).trim(); dom.push([fn, op, val]);
              desc = label + ' ' + opSel.options[opSel.selectedIndex].text + ' "' + val + '"';
            }
            addFilter({ key: 'cf:' + JSON.stringify(dom), label: desc, domain: dom, custom: true });
            return true;
          } },
        ],
      });
    }

    function openCustomGroup() {
      var gf = groupableFields();
      if (!gf.length) { PC.toast('No groupable fields on this model.', 'info'); return; }
      var wrap = document.createElement('div');
      wrap.className = 'o_cf_modal';
      wrap.innerHTML = '<div class="o_cf_row"><label for="o_cg_field">Group records by</label><select id="o_cg_field">' +
        gf.map(function (fn) { return '<option value="' + PC.escape(fn) + '">' + PC.escape(fieldLabel(fn)) + '</option>'; }).join('') + '</select></div>' +
        '<div class="small muted" style="margin-top:4px">Records with the same value are collapsed under a group header. You can group by up to two fields.</div>';
      PC.modal({
        title: 'Custom Group By', width: 460, body: wrap,
        buttons: [
          { label: 'Cancel', class: 'btn-secondary' },
          { label: 'Group', class: 'btn-primary', onClick: function () {
            var fn = wrap.querySelector('#o_cg_field').value;
            if (!groupBys.some(function (g) { return g.field === fn; })) {
              groupBys.push({ field: fn, label: fieldLabel(fn) });
              if (groupBys.length > 2) groupBys.shift();
              offset = 0; load();
            }
            return true;
          } },
        ],
      });
    }

    /* ------------------------------------------------ bulk bar */
    function updateBulkBar() {
      var ids = Object.keys(selected);
      bulkBar.classList.toggle('open', ids.length > 0);
      if (!ids.length) { bulkBar.innerHTML = ''; return; }
      var html = '<span><b>' + ids.length + '</b> selected</span>';
      html += '<button type="button" class="btn btn-secondary btn-sm" id="pc_bulk_export">⬇ Export CSV</button>';
      if (PC.can(model, 'unlink')) html += '<button type="button" class="btn btn-danger btn-sm" id="pc_bulk_delete">🗑 Delete</button>';
      html += '<button type="button" class="btn btn-secondary btn-sm" id="pc_bulk_clear">Clear selection</button>';
      bulkBar.innerHTML = html;
      var ex = bulkBar.querySelector('#pc_bulk_export');
      if (ex) ex.addEventListener('click', function () {
        var list = ids.map(function (id) { return selected[id]; }).filter(Boolean);
        var head = cols.map(function (c) { return csvCell(c.string || fieldLabel(c.name)); }).join(',');
        var lines = [head];
        list.forEach(function (rec) {
          lines.push(cols.map(function (c) { return csvCell(PC.textValue(metaOf(c.name), rec[c.name])); }).join(','));
        });
        downloadCsv(model.replace(/\./g, '_') + '_export.csv', lines.join('\r\n'));
        PC.toast('Exported ' + list.length + ' record(s) to CSV.', 'good');
      });
      var del = bulkBar.querySelector('#pc_bulk_delete');
      if (del) del.addEventListener('click', async function () {
        var ok = await PC.confirm('Delete records?', 'Delete ' + ids.length + ' selected record(s)? This cannot be undone.', 'Delete', { danger: true });
        if (!ok) return;
        try {
          var numericIds = ids.map(function (i) { return parseInt(i, 10); });
          await PC.api.unlink(model, numericIds);
          PC.toast(ids.length + ' record(s) deleted.', 'good');
          selected = {}; offset = 0;
          updateBulkBar();
          await load();
        } catch (e) { PC.showError(e, 'Delete'); }
      });
      var clr = bulkBar.querySelector('#pc_bulk_clear');
      if (clr) clr.addEventListener('click', function () { selected = {}; renderRows(); updateBulkBar(); });
    }

    /* ------------------------------------------------ pager */
    function renderPager() {
      if (groupBys.length) {
        pagerEl.classList.add('hidden');
        return;
      }
      var from = total ? offset + 1 : 0, to = Math.min(offset + limit, total);
      pagerEl.innerHTML = '<button type="button" class="btn btn-secondary btn-sm" id="pc_list_prev"' + (offset <= 0 ? ' disabled' : '') + '>‹ Prev</button>' +
        '<span>' + from + '–' + to + ' of ' + total + '</span>' +
        '<button type="button" class="btn btn-secondary btn-sm" id="pc_list_next"' + (to >= total ? ' disabled' : '') + '>Next ›</button>';
      var prev = pagerEl.querySelector('#pc_list_prev'), next = pagerEl.querySelector('#pc_list_next');
      if (prev) prev.addEventListener('click', function () { if (offset > 0) { offset = Math.max(0, offset - limit); load(); } });
      if (next) next.addEventListener('click', function () { if (offset + limit < total) { offset += limit; load(); } });
    }

    /* ------------------------------------------------ grouping helpers */
    function groupValueLabel(field, rec) {
      var m = metaOf(field), v = rec[field];
      if (m.type === 'many2one') {
        if (Array.isArray(v) && v[1]) return { key: 'id:' + v[0], label: String(v[1]) };
        return { key: 'none', label: 'None' };
      }
      if (m.type === 'boolean') return v ? { key: 'true', label: 'Yes' } : { key: 'false', label: 'No' };
      if (m.type === 'selection') {
        if (v === false || v === null || v === undefined || v === '') return { key: 'none', label: 'None' };
        return { key: 'v:' + v, label: PC.selectionLabel(v, m) };
      }
      if (m.type === 'date' || m.type === 'datetime') {
        if (!v) return { key: 'none', label: 'None' };
        var d = String(v).slice(0, 10);
        return { key: 'd:' + d, label: PC.fmtDate(d) };
      }
      if (v === false || v === null || v === undefined || v === '') return { key: 'none', label: 'None' };
      return { key: 'v:' + v, label: String(v) };
    }
    function computeGroups() {
      // recursive grouping by groupBys (max 2 levels)
      var out = [];
      function rec(items, level, prefix) {
        if (level >= groupBys.length) {
          items.forEach(function (r) { out.push({ type: 'row', rec: r, level: level }); });
          return;
        }
        var g = groupBys[level];
        var buckets = {}, orderKeys = [];
        items.forEach(function (r) {
          var gl = groupValueLabel(g.field, r);
          if (!buckets[gl.key]) { buckets[gl.key] = { label: gl.label, items: [] }; orderKeys.push(gl.key); }
          buckets[gl.key].items.push(r);
        });
        orderKeys.sort(function (a, b) { return String(buckets[a].label).localeCompare(String(buckets[b].label)); });
        orderKeys.forEach(function (k) {
          var gk = prefix + '/' + g.field + ':' + k;
          var b = buckets[k];
          out.push({ type: 'group', key: gk, label: b.label, field: g.field, fieldLabel: g.label, count: b.items.length, level: level });
          if (!collapsed[gk]) rec(b.items, level + 1, gk);
        });
      }
      rec(rows, 0, '');
      return out;
    }

    /* ------------------------------------------------ rows */
    function renderRows() {
      var empty = rows.length === 0;
      if (groupBys.length) empty = groupedRows.length === 0;
      emptyEl.classList.toggle('hidden', !empty);
      root.querySelector('.o_list_scroll').classList.toggle('hidden', empty);
      pagerEl.classList.toggle('hidden', empty || groupBys.length > 0);
      if (empty) {
        var filtered = !!(search || activeFilters.length);
        emptyEl.innerHTML = '<div class="big">🗂</div><div><b>' + (filtered ? 'No matching records' : 'No records yet') + '</b></div>' +
          '<div class="small" style="margin-top:4px">' + (filtered ? 'Try adjusting your search, filter or group.' : 'Records you create will appear here.') + '</div>';
        updateSelAll();
        return;
      }
      tbody.innerHTML = '';
      function buildRow(rec) {
        var rtr = document.createElement('tr');
        rtr.setAttribute('data-id', rec.id);
        if (selected[rec.id]) rtr.classList.add('o_list_row_selected');
        var ctd = PC.h('td', 'o_list_chk_col');
        var cb = document.createElement('input');
        cb.type = 'checkbox'; cb.className = 'o_list_row_chk'; cb.setAttribute('aria-label', 'Select row ' + rec.id);
        cb.checked = !!selected[rec.id];
        cb.addEventListener('click', function (ev) { ev.stopPropagation(); });
        cb.addEventListener('change', function () {
          if (cb.checked) selected[rec.id] = rec; else delete selected[rec.id];
          rtr.classList.toggle('o_list_row_selected', cb.checked);
          updateSelAll(); updateBulkBar();
        });
        ctd.appendChild(cb);
        rtr.appendChild(ctd);
        cols.forEach(function (c) {
          var meta = fields[c.name] || { type: 'char' };
          var td = PC.h('td');
          if (NUM_TYPES.indexOf(meta.type) >= 0) td.className = 'num';
          td.innerHTML = cellHtml(c, meta, rec[c.name]);
          rtr.appendChild(td);
        });
        rtr.addEventListener('click', function () { if (opts.onOpen) opts.onOpen(rec.id); });
        return rtr;
      }
      if (!groupBys.length) {
        rows.forEach(function (rec) { tbody.appendChild(buildRow(rec)); });
      } else {
        groupedRows.forEach(function (item) {
          if (item.type === 'group') {
            var gtr = document.createElement('tr');
            gtr.className = 'o_list_group_row';
            gtr.setAttribute('data-group-key', item.key);
            var gtd = document.createElement('td');
            gtd.colSpan = cols.length + 1;
            gtd.style.paddingLeft = (14 + item.level * 22) + 'px';
            gtd.innerHTML = '<span class="grp_caret">' + (collapsed[item.key] ? '▸' : '▾') + '</span>' + PC.escape(item.fieldLabel) + ': <span style="color:#0b6658">' + PC.escape(item.label) + '</span><span class="grp_count">' + item.count + '</span>';
            gtr.appendChild(gtd);
            gtr.addEventListener('click', function () {
              collapsed[item.key] = !collapsed[item.key];
              groupedRows = computeGroups();
              renderRows();
            });
            tbody.appendChild(gtr);
          } else {
            var row = buildRow(item.rec);
            if (item.level > 1) { var firstTd = row.firstChild; if (firstTd) firstTd.style.paddingLeft = (8 + (item.level - 1) * 22) + 'px'; }
            tbody.appendChild(row);
          }
        });
      }
      updateSelAll();
    }

    function updateSelAll() {
      if (!selAll) return;
      if (!rows.length) { selAll.checked = false; selAll.indeterminate = false; return; }
      var n = rows.filter(function (r) { return selected[r.id]; }).length;
      selAll.checked = n === rows.length;
      selAll.indeterminate = n > 0 && n < rows.length;
    }

    /* ------------------------------------------------ load */
    async function load() {
      if (loading) { loading = false; } // allow re-entry: previous response will be ignored by token check
      var myToken = {};
      token = myToken; PC._listToken = myToken;
      loading = true;
      countEl.textContent = 'Loading…';
      renderFacets();
      try {
        if (groupBys.length) {
          // fetch grouped rows (all matching up to GROUP_FETCH_LIMIT)
          var extraFields = fieldNames.slice();
          groupBys.forEach(function (g) { if (extraFields.indexOf(g.field) < 0) extraFields.push(g.field); });
          var resG = await PC.api.webSearchRead(model, buildDomain(), extraFields, { limit: GROUP_FETCH_LIMIT, offset: 0, order: order });
          if (token !== myToken) return;
          rows = (resG && resG.records) || [];
          total = (resG && typeof resG.length === 'number') ? resG.length : rows.length;
          groupedTruncated = total > rows.length;
          groupedRows = computeGroups();
          countEl.textContent = total + ' record' + (total === 1 ? '' : 's') + ' · grouped by ' + groupBys.map(function (g) { return g.label; }).join(' › ') + (groupedTruncated ? ' (showing first ' + rows.length + ')' : '');
        } else {
          var res = await PC.api.webSearchRead(model, buildDomain(), fieldNames, { limit: limit, offset: offset, order: order });
          if (token !== myToken) return;
          rows = (res && res.records) || [];
          total = (res && typeof res.length === 'number') ? res.length : rows.length;
          if (offset > 0 && !rows.length && total > 0) { offset = Math.max(0, offset - limit); loading = false; return load(); }
          countEl.textContent = total + ' record' + (total === 1 ? '' : 's');
        }
        renderRows(); renderPager(); updateBulkBar();
      } catch (e) {
        if (token !== myToken) return;
        countEl.textContent = '';
        root.querySelector('.o_list_scroll').classList.add('hidden');
        pagerEl.classList.add('hidden');
        emptyEl.classList.remove('hidden');
        emptyEl.innerHTML = '<div class="big">⚠</div><div><b>Unable to load records</b></div><div class="small" style="margin-top:4px">' + PC.escape(PC.errText(e)) + '</div>';
      } finally {
        if (token === myToken) loading = false;
      }
    }

    var doSearch = PC.debounce(function () { offset = 0; if (searchInput.value.trim() !== search) { search = searchInput.value; load(); } }, 280);
    searchInput.addEventListener('input', doSearch);
    searchInput.addEventListener('keydown', function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); search = searchInput.value; offset = 0; load(); } });
    await load();
    return { reload: function () { return load(); }, el: root };
  };
})(window.PC);
