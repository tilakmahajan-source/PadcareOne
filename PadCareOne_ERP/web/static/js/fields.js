/* PadCareOne ERP — field metadata, formatting, expression evaluation and input widgets. */
(function (PC) {
  'use strict';

  PC.h = function (tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  };
  PC.esc = PC.escape;

  /* ---------------- metadata ---------------- */
  PC.getFields = function (model) {
    if (!PC._fieldsProm) PC._fieldsProm = {};
    if (!PC._fieldsProm[model]) {
      PC._fieldsProm[model] = PC.api.fieldsGet(model).catch(function (e) { delete PC._fieldsProm[model]; throw e; });
    }
    return PC._fieldsProm[model];
  };
  PC.fieldMeta = function (fields, name, archEl) {
    var meta = fields && fields[name];
    if (!meta) {
      var label = name.replace(/_/g, ' ').replace(/\b\w/g, function (c) { return c.toUpperCase(); });
      meta = { type: 'char', string: label, readonly: false, required: false, selection: null };
    }
    return meta;
  };

  /* ---------------- expressions (Python-ish -> JS) ---------------- */
  PC._exprCache = {};
  PC._compileExpr = function (src) {
    var js = String(src);
    js = js.replace(/'([^']*)'\s+not\s+in\s*\(([^()]*)\)/g, "((($2) || '').indexOf('$1') < 0)");
    js = js.replace(/'([^']*)'\s+in\s*\(([^()]*)\)/g, "((($2) || '').indexOf('$1') >= 0)");
    js = js.replace(/\bnot\b/g, '!').replace(/\band\b/g, '&&').replace(/\bor\b/g, '||');
    js = js.replace(/\bTrue\b/g, 'true').replace(/\bFalse\b/g, 'false').replace(/\bNone\b/g, 'null');
    var fn = new Function('rec', 'with (rec) { return (' + js + '); }');
    return function (record) {
      var proxy = new Proxy(record || {}, {
        has: function (t, k) { return k !== Symbol.unscopables; },
        get: function (t, k) { if (k === Symbol.unscopables) return undefined; return (k in t) ? t[k] : undefined; },
      });
      return fn(proxy);
    };
  };
  PC.evalExpr = function (expr, record, dflt) {
    if (expr === undefined || expr === null) return dflt;
    var src = String(expr).trim();
    if (!src) return dflt;
    if (src === '1' || src.toLowerCase() === 'true') return true;
    if (src === '0' || src.toLowerCase() === 'false') return false;
    try {
      var fn = PC._exprCache[src] || (PC._exprCache[src] = PC._compileExpr(src));
      return !!fn(record);
    } catch (e) {
      console.warn('Expression failed:', src, e);
      return dflt;
    }
  };
  PC.groupsOk = function (groupsAttr) {
    if (!groupsAttr) return true;
    return String(groupsAttr).split(',').some(function (g) {
      g = g.trim();
      if (!g) return false;
      if (g.charAt(0) === '!') return !PC.hasGroup(g.slice(1));
      return PC.hasGroup(g);
    });
  };

  /* ---------------- value normalisation ---------------- */
  PC.normM2O = function (v) {
    if (!v) return false;
    if (Array.isArray(v)) return v.length && v[0] ? [v[0], v[1] || ''] : false;
    if (typeof v === 'object' && v.id) return [v.id, v.name || v.display_name || ''];
    if (typeof v === 'number' || (typeof v === 'string' && v !== '' && !isNaN(Number(v)))) return [Number(v), ''];
    return false;
  };
  PC.normM2M = function (v) {
    if (!Array.isArray(v)) return [];
    return v.map(function (x) {
      if (Array.isArray(x)) return [x[0], x[1] || ''];
      if (x && typeof x === 'object') return [x.id, x.name || x.display_name || ''];
      return [x, ''];
    }).filter(function (x) { return x[0]; });
  };
  PC.toBackend = function (meta, value) {
    var t = (meta && meta.type) || 'char';
    if (t === 'many2one') {
      if (!value) return false;
      if (Array.isArray(value)) return value[0] || false;
      if (typeof value === 'object') return value.id || false;
      return value;
    }
    if (t === 'many2many') {
      var ids = (Array.isArray(value) ? value : []).map(function (x) { return Array.isArray(x) ? x[0] : x; }).filter(Boolean);
      return [[6, 0, ids]];
    }
    if (t === 'boolean') return !!value;
    if (t === 'integer') {
      if (value === '' || value === null || value === undefined || value === false) return 0;
      var i = parseInt(value, 10); return isNaN(i) ? 0 : i;
    }
    if (t === 'float' || t === 'monetary') {
      if (value === '' || value === null || value === undefined || value === false) return 0;
      var f = Number(value); return isNaN(f) ? 0 : f;
    }
    if (t === 'selection') return (value === true || value === undefined || value === null) ? false : (value || false);
    if (t === 'date' || t === 'datetime') return value || false;
    if (t === 'json') return value === undefined ? [] : value;
    if (value === false || value === null || value === undefined) return '';
    return value;
  };

  /* ---------------- display formatting ---------------- */
  PC.textValue = function (meta, value) {
    meta = meta || {};
    var t = meta.type || 'char';
    if (value === false || value === null || value === undefined || value === '') return '';
    if (t === 'many2one') { var m = PC.normM2O(value); return m ? m[1] || ('#' + m[0]) : ''; }
    if (t === 'many2many') return PC.normM2M(value).map(function (x) { return x[1] || ('#' + x[0]); }).join(', ');
    if (t === 'selection') return PC.selectionLabel(value, meta);
    if (t === 'boolean') return value ? 'Yes' : 'No';
    if (t === 'monetary') return PC.money(value);
    if (t === 'float') return PC.num(value);
    if (t === 'integer') return String(value);
    if (t === 'date') return PC.fmtDate(value);
    if (t === 'datetime') return PC.fmtDateTime(value);
    if (t === 'json') {
      if (Array.isArray(value)) {
        if (!value.length) return '';
        if (value.every(function (x) { return Array.isArray(x); })) return value.map(function (x) { return x[1] || x[0]; }).join(', ');
        if (value.every(function (x) { return x === null || typeof x !== 'object'; })) return value.join(', ');
        return value.map(function (x) { return (x && (x.name || x.label || x.id)) || ''; }).filter(Boolean).join(', ');
      }
      if (typeof value === 'object') return JSON.stringify(value);
      return String(value);
    }
    var s = String(value);
    return s.length > 220 ? s.slice(0, 217) + '…' : s;
  };
  PC.fmtField = function (meta, value, opts) {
    opts = opts || {};
    meta = meta || {};
    var t = meta.type || 'char';
    if (t === 'boolean') {
      if (value === undefined || value === null || value === false) return '<span class="muted" title="No">✕</span>';
      return '<span style="color:#1f7b38;font-weight:700" title="Yes">✓</span>';
    }
    if (value === false || value === null || value === undefined || value === '') return '';
    if (t === 'selection') {
      var label = PC.selectionLabel(value, meta);
      if (opts.badge) return PC.badge(label, PC.badgeClass(value));
      return PC.esc(label);
    }
    if (opts.badge) return PC.badge(PC.textValue(meta, value), PC.badgeClass(t === 'many2one' ? '' : value));
    if (t === 'monetary') return '<span class="nowrap">' + PC.esc(PC.money(value)) + '</span>';
    var txt = PC.textValue(meta, value);
    return PC.esc(txt).replace(/\n/g, '<br>');
  };

  /* ---------------- editable widgets ---------------- */
  PC.fieldWidgets = {};

  function setRootState(root, ro) {
    root.classList.toggle('o_readonly', !!ro);
    if (ro) root.querySelectorAll('input,select,textarea').forEach(function (el) {
      if (el.type === 'checkbox' || el.type === 'radio') el.disabled = true; else el.readOnly = true;
    });
    else root.querySelectorAll('input,select,textarea').forEach(function (el) {
      if (el.type === 'checkbox' || el.type === 'radio') el.disabled = false; else el.readOnly = false;
    });
  }
  PC._setRootReadonly = setRootState;

  function makeTextWidget(opts, multiline) {
    var meta = opts.meta || {};
    var root = PC.h('div', 'o_field_widget');
    var input = document.createElement(multiline ? 'textarea' : 'input');
    input.className = 'o_input';
    if (!multiline) {
      input.type = (opts.attrs && opts.attrs.widget === 'password') ? 'password' : 'text';
      input.autocomplete = 'off';
    } else { input.rows = 3; }
    if (opts.attrs && opts.attrs.placeholder) input.placeholder = opts.attrs.placeholder;
    var raw = opts.value;
    input.value = (raw === false || raw === null || raw === undefined) ? '' : String(raw);
    input.addEventListener('input', function () { opts.onChange(input.value); });
    root.appendChild(input);
    var w = {
      el: root,
      getValue: function () { return input.value; },
      setValue: function (v) { input.value = (v === false || v === null || v === undefined) ? '' : String(v); },
      setReadonly: function (ro) { setRootState(root, ro); },
      focus: function () { input.focus(); },
    };
    if (meta.readonly || opts.readonly) w.setReadonly(true);
    return w;
  }
  PC.fieldWidgets.char = function (opts) { return makeTextWidget(opts, false); };
  PC.fieldWidgets.text = function (opts) { return makeTextWidget(opts, true); };

  function makeNumberWidget(opts, kind) {
    var root = PC.h('div', 'o_field_widget');
    var input = PC.h('input', 'o_input');
    input.type = 'number';
    input.step = kind === 'integer' ? '1' : (kind === 'monetary' ? '0.01' : 'any');
    input.autocomplete = 'off';
    if (kind === 'monetary') input.style.textAlign = 'right';
    if (opts.attrs && opts.attrs.placeholder) input.placeholder = opts.attrs.placeholder;
    var raw = opts.value;
    input.value = (raw === false || raw === null || raw === undefined || raw === '') ? '' : String(raw);
    input.addEventListener('input', function () {
      var v = input.value;
      if (v === '') { opts.onChange(''); return; }
      var n = kind === 'integer' ? parseInt(v, 10) : Number(v);
      opts.onChange(isNaN(n) ? '' : n);
    });
    root.appendChild(input);
    var w = {
      el: root,
      getValue: function () { return input.value; },
      setValue: function (v) { input.value = (v === false || v === null || v === undefined || v === '') ? '' : String(v); },
      setReadonly: function (ro) { setRootState(root, ro); },
      focus: function () { input.focus(); },
    };
    if (opts.readonly) w.setReadonly(true);
    return w;
  }
  PC.fieldWidgets.integer = function (opts) { return makeNumberWidget(opts, 'integer'); };
  PC.fieldWidgets.float = function (opts) { return makeNumberWidget(opts, 'float'); };
  PC.fieldWidgets.monetary = function (opts) { return makeNumberWidget(opts, 'monetary'); };

  PC.fieldWidgets.boolean = function (opts) {
    var meta = opts.meta || {};
    var root = PC.h('div', 'o_field_widget o_checkbox_row');
    var input = document.createElement('input');
    input.type = 'checkbox';
    input.checked = !!opts.value;
    var label = PC.h('span', '', opts.label || meta.string || '');
    input.addEventListener('change', function () { opts.onChange(input.checked); });
    root.appendChild(input); root.appendChild(label);
    var w = {
      el: root,
      getValue: function () { return input.checked; },
      setValue: function (v) { input.checked = !!v; },
      setReadonly: function (ro) { input.disabled = !!ro; root.classList.toggle('o_readonly', !!ro); },
      focus: function () { input.focus(); },
    };
    if (meta.readonly || opts.readonly) w.setReadonly(true);
    return w;
  };

  PC.fieldWidgets.selection = function (opts) {
    var meta = opts.meta || {};
    var root = PC.h('div', 'o_field_widget');
    var sel = PC.h('select', 'o_input');
    var emptyOpt = PC.h('option', '', meta.required ? 'Select…' : '');
    emptyOpt.value = '';
    sel.appendChild(emptyOpt);
    var options = Array.isArray(meta.selection) ? meta.selection.slice() : [];
    options.forEach(function (o) { var op = PC.h('option', '', o[1]); op.value = String(o[0]); sel.appendChild(op); });
    var cur = (opts.value === false || opts.value === null || opts.value === undefined) ? '' : String(opts.value);
    if (cur !== '' && !options.some(function (o) { return String(o[0]) === cur; })) {
      var extra = PC.h('option', '', cur); extra.value = cur; sel.appendChild(extra);
    }
    sel.value = cur;
    sel.addEventListener('change', function () { opts.onChange(sel.value === '' ? false : sel.value); });
    root.appendChild(sel);
    var w = {
      el: root,
      getValue: function () { return sel.value === '' ? false : sel.value; },
      setValue: function (v) {
        var s = (v === false || v === null || v === undefined) ? '' : String(v);
        if (s !== '' && !Array.prototype.some.call(sel.options, function (o) { return o.value === s; })) {
          var op = PC.h('option', '', s); op.value = s; sel.appendChild(op);
        }
        sel.value = s;
      },
      setReadonly: function (ro) { sel.disabled = !!ro; root.classList.toggle('o_readonly', !!ro); },
      focus: function () { sel.focus(); },
    };
    if (meta.readonly || opts.readonly) w.setReadonly(true);
    return w;
  };

  PC.fieldWidgets.date = function (opts) { return makeDateWidget(opts, false); };
  PC.fieldWidgets.datetime = function (opts) { return makeDateWidget(opts, true); };
  function makeDateWidget(opts, withTime) {
    var root = PC.h('div', 'o_field_widget');
    var input = PC.h('input', 'o_input');
    input.type = withTime ? 'datetime-local' : 'date';
    function fmt(v) {
      if (!v) return '';
      var s = String(v).replace(' ', 'T');
      return withTime ? s.slice(0, 16) : s.slice(0, 10);
    }
    input.value = fmt(opts.value);
    input.addEventListener('change', function () {
      var v = input.value || false;
      if (v && withTime && v.length === 16) v += ':00';
      opts.onChange(v);
    });
    root.appendChild(input);
    var w = {
      el: root,
      getValue: function () { return input.value || false; },
      setValue: function (v) { input.value = fmt(v); },
      setReadonly: function (ro) { input.readOnly = !!ro; root.classList.toggle('o_readonly', !!ro); },
      focus: function () { input.focus(); },
    };
    if (opts.readonly) w.setReadonly(true);
    return w;
  }

  /* many2one with live name_search */
  PC.fieldWidgets.many2one = function (opts) {
    var meta = opts.meta || {};
    var root = PC.h('div', 'o_field_widget o_m2o');
    var input = PC.h('input', 'o_input o_m2o_input');
    input.type = 'text'; input.autocomplete = 'off';
    if (opts.attrs && opts.attrs.placeholder) input.placeholder = opts.attrs.placeholder;
    var clearBtn = PC.h('button', 'o_m2o_clear', '×'); clearBtn.type = 'button'; clearBtn.title = 'Clear selection';
    clearBtn.style.display = 'none';
    var dd = PC.h('div', 'o_m2o_dropdown hidden');
    var selected = PC.normM2O(opts.value), ro = false, timer = null, seq = 0, rows = [];
    input.value = selected ? (selected[1] || '') : '';
    function syncClear() { clearBtn.style.display = (input.value && !ro) ? '' : 'none'; }
    function applySelected(v, fire) {
      selected = PC.normM2O(v);
      input.value = selected ? (selected[1] || '') : '';
      syncClear();
      if (fire) opts.onChange(selected || false);
    }
    function renderRows(res) {
      rows = res || [];
      dd.innerHTML = '';
      if (!rows.length) { dd.appendChild(PC.h('div', 'o_m2o_empty', 'No matching records')); return; }
      rows.forEach(function (r) {
        var o = PC.h('div', 'o_m2o_option');
        o.appendChild(PC.h('span', '', r[1] || ('#' + r[0])));
        o.appendChild(PC.h('span', 'sub', '#' + r[0]));
        o.addEventListener('mousedown', function (ev) {
          ev.preventDefault();
          applySelected([r[0], r[1] || ''], true);
          dd.classList.add('hidden');
        });
        dd.appendChild(o);
      });
    }
    async function search() {
      if (ro) return;
      var q = input.value.trim();
      var term = (selected && q === (selected[1] || '')) ? '' : q;
      var my = ++seq;
      try {
        var res = await PC.api.nameSearch(meta.relation, term, [], 25);
        if (my !== seq) return;
        renderRows(Array.isArray(res) ? res : []);
        if (document.activeElement === input) dd.classList.remove('hidden');
      } catch (e) { if (my === seq) renderRows([]); }
    }
    input.addEventListener('focus', function () { if (ro) return; search(); });
    input.addEventListener('input', function () {
      if (ro) return;
      if (selected && input.value !== (selected[1] || '')) selected = false;
      syncClear();
      clearTimeout(timer);
      timer = setTimeout(search, 160);
    });
    input.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape') { dd.classList.add('hidden'); input.blur(); }
      else if (ev.key === 'ArrowDown' && rows.length) { ev.preventDefault(); dd.classList.remove('hidden'); }
      else if (ev.key === 'Enter' && rows.length && !selected) { ev.preventDefault(); applySelected([rows[0][0], rows[0][1] || ''], true); dd.classList.add('hidden'); }
    });
    input.addEventListener('blur', function () {
      setTimeout(function () {
        dd.classList.add('hidden');
        if (!selected && input.value.trim() !== '') { input.value = ''; syncClear(); }
        else if (selected) input.value = selected[1] || '';
      }, 180);
    });
    clearBtn.addEventListener('mousedown', function (ev) {
      ev.preventDefault();
      applySelected(false, true);
      dd.classList.add('hidden');
      input.focus();
    });
    root.appendChild(input); root.appendChild(clearBtn); root.appendChild(dd);
    var w = {
      el: root,
      getValue: function () { return selected || false; },
      setValue: function (v) { selected = PC.normM2O(v); input.value = selected ? (selected[1] || '') : ''; syncClear(); },
      setReadonly: function (flag) {
        ro = !!flag;
        input.readOnly = ro;
        root.classList.toggle('o_readonly', ro);
        dd.classList.add('hidden');
        clearBtn.style.display = (input.value && !ro) ? '' : 'none';
      },
      focus: function () { input.focus(); },
    };
    if (meta.readonly || opts.readonly) w.setReadonly(true);
    return w;
  };

  /* many2many as multi-select */
  PC.fieldWidgets.many2many = function (opts) {
    var meta = opts.meta || {};
    var root = PC.h('div', 'o_field_widget');
    var sel = PC.h('select', 'o_input o_multi_select');
    sel.multiple = true; sel.size = 8;
    var pairs = PC.normM2M(opts.value), ro = false, loaded = false;
    function selectedIds() { return new Set(pairs.map(function (p) { return String(p[0]); })); }
    function syncSelection() {
      var ids = selectedIds();
      Array.prototype.forEach.call(sel.options, function (o) { o.selected = ids.has(o.value); });
    }
    function addOption(id, name) {
      if (Array.prototype.some.call(sel.options, function (o) { return o.value === String(id); })) return;
      var op = PC.h('option', '', name || ('#' + id)); op.value = String(id); sel.appendChild(op);
    }
    function loadOptions() {
      if (loaded) return; loaded = true;
      PC.api.nameSearch(meta.relation, '', [], 500).then(function (res) {
        (res || []).forEach(function (r) { addOption(r[0], r[1]); });
        pairs.forEach(function (p) { addOption(p[0], p[1]); });
        syncSelection();
      }).catch(function () { pairs.forEach(function (p) { addOption(p[0], p[1]); }); syncSelection(); });
    }
    pairs.forEach(function (p) { addOption(p[0], p[1]); });
    syncSelection();
    sel.addEventListener('change', function () {
      pairs = Array.prototype.filter.call(sel.options, function (o) { return o.selected; }).map(function (o) { return [parseInt(o.value, 10), o.textContent]; });
      opts.onChange(pairs);
    });
    root.appendChild(sel);
    var w = {
      el: root,
      getValue: function () { return pairs; },
      setValue: function (v) {
        pairs = PC.normM2M(v);
        pairs.forEach(function (p) { addOption(p[0], p[1]); });
        syncSelection();
      },
      setReadonly: function (flag) { ro = !!flag; sel.disabled = ro; root.classList.toggle('o_readonly', ro); },
      focus: function () { sel.focus(); },
    };
    if (meta.readonly || opts.readonly) w.setReadonly(true);
    loadOptions();
    return w;
  };

  PC.createInput = function (opts) {
    var meta = opts.meta || {};
    var factory = PC.fieldWidgets[meta.type] || PC.fieldWidgets.char;
    return factory(opts);
  };
})(window.PC);
