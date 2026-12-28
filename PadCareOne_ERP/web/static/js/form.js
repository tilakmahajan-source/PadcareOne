/* PadCareOne ERP — Odoo-style form view renderer (XML arch -> live form). */
(function (PC) {
  'use strict';

  function children(el) {
    var out = [];
    if (!el) return out;
    for (var n = el.firstChild; n; n = n.nextSibling) if (n.nodeType === 1) out.push(n);
    return out;
  }
  function directChild(el, tag) {
    var list = children(el);
    for (var i = 0; i < list.length; i++) if (list[i].tagName.toLowerCase() === tag) return list[i];
    return null;
  }
  function txt(el) { return (el.textContent || '').trim(); }
  function attrMap(el) {
    var out = {};
    if (el && el.attributes) for (var i = 0; i < el.attributes.length; i++) out[el.attributes[i].name] = el.attributes[i].value;
    return out;
  }
  PC.attrMap = attrMap;

  var CUSTOM_TAGS = {
    'pc-sites': 1, 'pc-site-details': 1, 'pc-attachments': 1, 'pc-exception': 1, 'pc-approval': 1, 'pc-completion': 1,
    'pc-stage-banner': 1, 'pc-so-lines': 1, 'pc-allocations': 1,
  };

  function FormView(container, opts) {
    this.container = container;
    this.opts = opts || {};
    this.model = opts.model;
    this.arch = opts.arch || '';
    this.action = opts.action || null;
    this.resId = null; this.isNew = true;
    this.meta = {};
    this.record = {}; this.original = {};
    this.dirty = new Set();
    this.instances = {}; this.statusbars = []; this.buttons = []; this.genericDynamic = [];
    this.customWidgets = []; this.stats = []; this.changeHooks = [];
    this.chatter = null; this.hasChatter = false;
    this.saving = false; this._hookTimer = null; this._destroyed = false;
  }

  FormView.prototype.init = async function () {
    this.meta = await PC.getFields(this.model);
    var rid = this.opts.resId;
    if (rid && rid !== 'new') {
      this.resId = parseInt(rid, 10);
      var rows = await PC.api.webRead(this.model, [this.resId]);
      if (!rows || !rows.length) throw new Error('The record does not exist or is no longer accessible.');
      this.record = rows[0]; this.isNew = false;
    } else {
      var fresh = await PC.api.webNew(this.model);
      this.record = Object.assign({ id: false }, fresh || {}); this.isNew = true;
    }
    this.original = JSON.parse(JSON.stringify(this.record));
    this.build();
  };

  FormView.prototype.evalBool = function (el, name, dflt) {
    if (!el) return !!dflt;
    var raw = el.getAttribute(name);
    if (raw === null) return dflt === undefined ? false : !!dflt;
    return PC.evalExpr(raw, this.record, dflt === undefined ? false : !!dflt);
  };

  FormView.prototype.build = function () {
    var self = this;
    this.container.innerHTML = '';
    var doc = new DOMParser().parseFromString('<root>' + this.arch + '</root>', 'text/xml');
    if (doc.getElementsByTagName('parsererror').length) throw new Error('The view architecture for ' + this.model + ' could not be parsed.');
    var root = doc.documentElement;
    var formEl = directChild(root, 'form') || directChild(root, 'list') || root;
    var headerEl = directChild(formEl, 'header');
    var sheetEl = directChild(formEl, 'sheet');
    this.hasChatter = !!directChild(formEl, 'chatter');

    var layout = PC.h('div', 'o_form_layout o_content_anim');
    var main = PC.h('div', 'o_form_main');
    layout.appendChild(main);
    this.container.appendChild(layout);
    this.layoutEl = layout; this.mainEl = main;

    if (headerEl) this.buildHeader(headerEl, main);

    if (sheetEl) {
      var sheet = PC.h('div', 'o_form_sheet');
      main.appendChild(sheet);
      this.sheetEl = sheet;
      this.renderChildren(sheet, sheetEl, {});
    } else {
      this.renderChildren(main, formEl, {});
    }
    this.buildFooter(main);
    if (this.hasChatter && !this.isNew && PC.Chatter) {
      var side = PC.h('div', 'o_form_side');
      layout.appendChild(side);
      this.chatter = PC.Chatter.mount(side, this.model, this.resId, {
        onOpenRecord: function (m, id) { PC.openRecord(m, id); },
      });
    }
    this.applyDynamic();
    this.updateFooter();
    this.refreshStats();
  };

  /* ------------------------------------------------ header */
  FormView.prototype.buildHeader = function (headerEl, main) {
    var self = this;
    var bar = PC.h('div', 'o_form_statusbar');
    var btns = PC.h('div', 'o_form_buttons');
    bar.appendChild(btns);
    children(headerEl).forEach(function (ch) {
      var tag = ch.tagName.toLowerCase();
      if (tag === 'button') self.buildHeaderButton(ch, btns);
      else if (tag === 'field') {
        var widget = ch.getAttribute('widget') || '';
        if (widget === 'statusbar' || ch.getAttribute('statusbar_visible')) self.buildStatusbar(ch, bar);
        else self.buildField(ch, {}).then ? null : null;
      }
    });
    main.appendChild(bar);
  };

  FormView.prototype.buildStatusbar = function (fieldEl, bar) {
    var name = fieldEl.getAttribute('name');
    var meta = PC.fieldMeta(this.meta, name, fieldEl);
    var visAttr = fieldEl.getAttribute('statusbar_visible');
    var all = (meta.selection || []).map(function (s) { return [String(s[0]), s[1]]; });
    var keys;
    if (visAttr) {
      keys = visAttr.split(',').map(function (k) { return k.trim(); }).filter(Boolean).map(function (k) {
        var found = all.find(function (s) { return s[0] === k; });
        return [k, found ? found[1] : k];
      });
    } else keys = all;
    var sb = PC.h('div', 'o_statusbar');
    sb.setAttribute('data-field', name);
    keys.forEach(function (k) { var sp = PC.h('span', 'o_statusbar_step', k[1]); sp.setAttribute('data-key', k[0]); sb.appendChild(sp); });
    bar.appendChild(sb);
    this.statusbars.push({ el: sb, name: name, keys: keys });
  };

  FormView.prototype.updateStatusbars = function () {
    var rec = this.record;
    this.statusbars.forEach(function (sb) {
      var cur = rec[sb.name] === false || rec[sb.name] === undefined || rec[sb.name] === null ? '' : String(rec[sb.name]);
      var idx = sb.keys.map(function (k) { return k[0]; }).indexOf(cur);
      children(sb.el).forEach(function (sp, i) {
        sp.classList.remove('done', 'current');
        if (i === idx) sp.classList.add('current');
        else if (idx >= 0 && i < idx) sp.classList.add('done');
      });
    });
  };

  FormView.prototype.buildHeaderButton = function (el, btns) {
    if (!PC.groupsOk(el.getAttribute('groups'))) return;
    var self = this;
    var def = {
      name: el.getAttribute('name'), string: el.getAttribute('string') || el.getAttribute('name'),
      class: el.getAttribute('class') || 'btn-secondary', invisible: el.getAttribute('invisible'),
      prompt: el.getAttribute('prompt'),
    };
    var btn = PC.h('button', 'btn ' + def.class, def.string);
    btn.type = 'button';
    btn.setAttribute('data-action', def.name);
    btn.addEventListener('click', function () { self.onHeaderButton(def, btn); });
    btns.appendChild(btn);
    this.buttons.push({ el: btn, def: def });
  };

  FormView.prototype.onHeaderButton = async function (def, btn) {
    if (this.isNew) { PC.toast('Save the record first before running this action.', 'warn'); return; }
    var callArgs = [];
    if (def.prompt) {
      var answer = window.prompt(def.prompt, '');
      if (answer === null) return;
      callArgs.push(answer);
    }
    if (btn) btn.disabled = true;
    try {
      var res = await PC.api.callIds(this.model, [this.resId], def.name, callArgs, {});
      if (res === true) {
        PC.toast(def.string + ' — done', 'good');
        await this.reloadRecord();
        if (this.chatter) this.chatter.reload();
      } else if (res && typeof res === 'object') {
        if (res.stage || res.ok) { await this.reloadRecord(); if (this.chatter) this.chatter.reload(); }
        PC.handleActionResult(res);
      } else { await this.reloadRecord(); }
    } catch (e) { PC.showError(e); }
    finally { if (btn) btn.disabled = false; }
  };

  /* ------------------------------------------------ sheet rendering */
  FormView.prototype.renderChildren = function (parent, domNode, ctx) {
    var self = this;
    children(domNode).forEach(function (ch) { self.renderNode(ch, parent, ctx); });
  };

  FormView.prototype.renderNode = function (el, parent, ctx) {
    var self = this;
    var tag = el.tagName.toLowerCase();
    if (tag === 'header' || tag === 'chatter' || tag === 'sheet') return;
    if (tag === 'field') {
      var b = this.buildField(el, {});
      parent.appendChild(b.el);
      return;
    }
    if (tag === 'group') { this.renderGroup(el, parent); return; }
    if (tag === 'notebook') { this.renderNotebook(el, parent); return; }
    if (CUSTOM_TAGS[tag]) { this.mountCustomWidget(tag, el, parent); return; }
    if (tag === 'pc-stat') { parent.appendChild(this.buildStat(el)); return; }
    if (tag === 'pc-note') { this.buildNote(el, parent); return; }
    if (tag === 'div') {
      var cls = el.getAttribute('class') || '';
      if (cls.split(/\s+/).indexOf('oe_title') >= 0) { this.buildTitle(el, parent); return; }
      if (cls.split(/\s+/).indexOf('oe_button_box') >= 0) { this.buildButtonBox(el, parent); return; }
      var d = PC.h('div', cls);
      this.trackGeneric(el, d);
      parent.appendChild(d);
      this.renderMixed(d, el, ctx);
      return;
    }
    if (tag === 'h1' || tag === 'h2' || tag === 'h3' || tag === 'h4' || tag === 'p' || tag === 'span' ||
        tag === 'strong' || tag === 'b' || tag === 'i' || tag === 'small' || tag === 'center' || tag === 'label') {
      var e = PC.h(tag, el.getAttribute('class') || '');
      this.trackGeneric(el, e);
      parent.appendChild(e);
      this.renderMixed(e, el, ctx);
      return;
    }
    if (tag === 'br') { parent.appendChild(document.createElement('br')); return; }
    if (tag === 'button') {
      var btn = PC.h('button', 'btn ' + (el.getAttribute('class') || 'btn-secondary'), el.getAttribute('string') || txt(el));
      btn.type = 'button';
      var bname = el.getAttribute('name');
      btn.addEventListener('click', function () { self.onHeaderButton({ name: bname, string: btn.textContent, class: '' }, btn); });
      parent.appendChild(btn);
      return;
    }
    // generic unknown wrapper
    var g = PC.h('div', el.getAttribute('class') || '');
    this.trackGeneric(el, g);
    parent.appendChild(g);
    this.renderMixed(g, el, ctx);
  };

  FormView.prototype.renderMixed = function (parent, domNode, ctx) {
    var self = this;
    for (var n = domNode.firstChild; n; n = n.nextSibling) {
      if (n.nodeType === 3) {
        var t = (n.nodeValue || '').trim();
        if (t) parent.appendChild(document.createTextNode(t + ' '));
      } else if (n.nodeType === 1) {
        self.renderNode(n, parent, ctx);
      }
    }
  };

  FormView.prototype.trackGeneric = function (domEl, uiEl) {
    var inv = domEl.getAttribute('invisible');
    var grp = domEl.getAttribute('groups');
    if (inv !== null || grp !== null) this.genericDynamic.push({ dom: domEl, el: uiEl, invisible: inv, groups: grp });
  };

  FormView.prototype.buildNote = function (el, parent) {
    var type = el.getAttribute('type') || 'info';
    var icons = { info: 'ℹ', warn: '⚠', success: '✓', danger: '✕' };
    var note = PC.h('div', 'pc_note pc_note_' + type);
    note.appendChild(PC.h('span', '', icons[type] || 'ℹ'));
    note.appendChild(PC.h('div', '', txt(el)));
    parent.appendChild(note);
  };

  FormView.prototype.buildTitle = function (oeTitleEl, parent) {
    var self = this;
    var wrap = PC.h('div', 'oe_title');
    children(oeTitleEl).forEach(function (ch) {
      var tag = ch.tagName.toLowerCase();
      if (tag === 'h1') {
        var h1 = PC.h('h1');
        children(ch).forEach(function (sub) {
          if (sub.tagName.toLowerCase() === 'field') {
            var b = self.buildField(sub, { title: true });
            h1.appendChild(b.el);
          } else h1.appendChild(document.createTextNode(txt(sub)));
        });
        wrap.appendChild(h1);
      } else if (tag === 'field') {
        var b2 = self.buildField(ch, { title: true, sub: true });
        wrap.appendChild(b2.el);
      } else {
        self.renderNode(ch, wrap, {});
      }
    });
    parent.appendChild(wrap);
  };

  FormView.prototype.buildButtonBox = function (el, parent) {
    var self = this;
    var box = PC.h('div', 'o_button_box');
    children(el).forEach(function (ch) {
      if (ch.tagName.toLowerCase() === 'pc-stat') box.appendChild(self.buildStat(ch));
    });
    parent.appendChild(box);
  };

  FormView.prototype.buildStat = function (el) {
    var self = this;
    var model = el.getAttribute('model'), field = el.getAttribute('field') || 'id';
    var label = el.getAttribute('string') || 'Records', icon = el.getAttribute('icon') || '📊';
    var btn = PC.h('button', 'o_stat_btn');
    btn.type = 'button';
    btn.appendChild(PC.h('span', 'ico', icon));
    var txtWrap = PC.h('span');
    var val = PC.h('div', 'val', field === 'id' ? '↗' : '…');
    txtWrap.appendChild(val);
    txtWrap.appendChild(PC.h('div', 'lbl', label));
    btn.appendChild(txtWrap);
    btn.addEventListener('click', function () { self.openStat(model, field, label); });
    if (field !== 'id' && !this.isNew) this.stats.push({ model: model, field: field, valEl: val });
    return btn;
  };

  FormView.prototype.refreshStats = async function () {
    var self = this;
    await Promise.all(this.stats.map(async function (st) {
      try {
        var c = await PC.api.searchCount(st.model, [[st.field, '=', self.resId]]);
        st.valEl.textContent = c;
      } catch (e) { st.valEl.textContent = '—'; }
    }));
  };

  FormView.prototype.openStat = function (model, field, label) {
    if (this.isNew) { PC.toast('Save the record first.', 'warn'); return; }
    if (field === 'id') {
      var self = this, target = null;
      Object.keys(this.record).some(function (name) {
        var m = self.meta[name];
        if (m && m.type === 'many2one' && m.relation === model && self.record[name] && self.record[name][0]) {
          target = self.record[name][0]; return true;
        }
        return false;
      });
      if (target) { PC.openRecord(model, target); return; }
      if (model === this.model) { PC.openRecord(model, this.resId); return; }
      var xmlid = PC.modelActionMap[model];
      if (xmlid) PC.openAction(xmlid); else PC.toast('No view registered for ' + model, 'warn');
      return;
    }
    var title = label + (this.record.name ? ' · ' + this.record.name : '');
    PC.openRelatedList(model, [[field, '=', this.resId]], title);
  };

  /* ------------------------------------------------ groups / notebook */
  FormView.prototype.renderGroup = function (el, parent) {
    var self = this;
    var subs = children(el).filter(function (c) { return c.tagName.toLowerCase() === 'group'; });
    if (subs.length) {
      var grid = PC.h('div', 'o_group');
      subs.forEach(function (sub) {
        var col = PC.h('div', 'o_group_col');
        var title = sub.getAttribute('string');
        if (title) col.appendChild(PC.h('div', 'o_group_col_title', title));
        self.renderGroupColumn(sub, col);
        grid.appendChild(col);
      });
      // direct non-group children (unusual) appended after
      var extra = children(el).filter(function (c) { return c.tagName.toLowerCase() !== 'group'; });
      if (extra.length) {
        var col2 = PC.h('div', 'o_group_col');
        extra.forEach(function (ch) { self.renderNode(ch, col2, {}); });
        grid.appendChild(col2);
      }
      parent.appendChild(grid);
    } else {
      var g = PC.h('div', 'o_group');
      var col = PC.h('div', 'o_group_col');
      var title = el.getAttribute('string');
      if (title && parent && parent.classList && parent.classList.contains('o_form_sheet')) col.appendChild(PC.h('div', 'o_group_col_title', title));
      this.renderGroupColumn(el, col);
      g.appendChild(col);
      parent.appendChild(g);
    }
  };

  FormView.prototype.renderGroupColumn = function (groupEl, col) {
    var self = this;
    children(groupEl).forEach(function (ch) {
      var tag = ch.tagName.toLowerCase();
      if (tag === 'field') {
        var b = self.buildField(ch, {});
        col.appendChild(b.el);
      } else {
        self.renderNode(ch, col, {});
      }
    });
  };

  FormView.prototype.renderNotebook = function (el, parent) {
    var self = this;
    var nb = PC.h('div', 'o_notebook');
    var tabs = PC.h('div', 'o_notebook_tabs');
    var pagesWrap = PC.h('div', 'o_notebook_pages');
    var entries = [];
    children(el).forEach(function (page) {
      if (page.tagName.toLowerCase() !== 'page') return;
      if (!PC.groupsOk(page.getAttribute('groups'))) return;
      var btn = PC.h('button', 'o_notebook_tab', page.getAttribute('string') || page.getAttribute('name') || 'Page');
      btn.type = 'button';
      var pageDiv = PC.h('div', 'o_notebook_page');
      pageDiv.style.display = 'none';
      tabs.appendChild(btn); pagesWrap.appendChild(pageDiv);
      entries.push({ btn: btn, page: pageDiv, name: page.getAttribute('name') || '', dom: page });
    });
    var active = 0;
    if (this.model === 'padcare.onboarding' && this.record.stage) {
      var want = this.record.stage === 'done' ? 'completion' : this.record.stage;
      var idx = entries.findIndex(function (e) { return e.name === want; });
      if (idx >= 0) active = idx;
    }
    function activate(i) {
      entries.forEach(function (e, k) {
        e.btn.classList.toggle('active', k === i);
        e.page.style.display = k === i ? '' : 'none';
      });
    }
    entries.forEach(function (e, i) {
      e.btn.addEventListener('click', function () { activate(i); });
      self.renderChildren(e.page, e.dom, {});
    });
    nb.appendChild(tabs); nb.appendChild(pagesWrap);
    parent.appendChild(nb);
    if (entries.length) activate(active);
    else nb.style.display = 'none';
  };

  /* ------------------------------------------------ fields */
  FormView.prototype.buildField = function (el, opts) {
    var self = this;
    opts = opts || {};
    var name = el.getAttribute('name');
    var meta = PC.fieldMeta(this.meta, name, el);
    var widgetName = el.getAttribute('widget') || '';
    if (widgetName === 'statusbar') {
      // statusbar field inside body: render as simple readonly text widget
      widgetName = '';
    }
    var isBool = meta.type === 'boolean' && widgetName !== 'badge';
    var initRo = !!meta.readonly || this.evalBool(el, 'readonly', false);
    var widget = PC.createInput({
      model: this.model, name: name, meta: meta, value: this.record[name], readonly: initRo,
      attrs: { placeholder: el.getAttribute('placeholder') || '', class: el.getAttribute('class') || '', widget: widgetName },
      label: el.getAttribute('string') || '',
      onChange: function (val) { self.onFieldChange(name, val, widget); },
    });
    var inst = {
      name: name, meta: meta, widget: widget, el: el, labelEl: null, rowEl: null,
      title: !!opts.title, isTitle: !!opts.title,
    };
    var archCls = el.getAttribute('class') || '';
    if (opts.title) {
      var root = widget.el;
      archCls.split(/\s+/).filter(Boolean).forEach(function (c) { root.classList.add(c); });
      root.classList.add(opts.sub ? 'o_title_sub' : 'o_title_field');
      inst.rowEl = root;
      (this.instances[name] = this.instances[name] || []).push(inst);
      this.applyInstance(inst);
      return { el: root, widget: widget, inst: inst };
    }
    var row = PC.h('div', 'o_field_row');
    if (isBool) {
      row.classList.add('o_field_bool_row');
      row.appendChild(widget.el);
    } else {
      var label = PC.h('label', 'o_form_label', el.getAttribute('string') || meta.string || name);
      if (meta.required) label.classList.add('o_required');
      row.appendChild(label); row.appendChild(widget.el);
      inst.labelEl = label;
    }
    inst.rowEl = row;
    (this.instances[name] = this.instances[name] || []).push(inst);
    this.applyInstance(inst);
    return { el: row, widget: widget, inst: inst };
  };

  FormView.prototype.applyInstance = function (inst) {
    var meta = inst.meta;
    var ro = !!meta.readonly || this.evalBool(inst.el, 'readonly', false);
    inst.widget.setReadonly(ro);
    var hidden = this.evalBool(inst.el, 'invisible', false);
    inst.rowEl.classList.toggle('invisible', hidden);
    if (inst.labelEl) {
      var req = !!meta.required || this.evalBool(inst.el, 'required', false);
      inst.labelEl.classList.toggle('o_required', req);
    }
  };

  FormView.prototype.onFieldChange = function (name, value, sourceWidget) {
    var self = this;
    this.record[name] = value;
    var meta = this.meta[name] || { type: 'char' };
    if (this.isNew) this.dirty.add(name);
    else {
      var now = JSON.stringify(PC.toBackend(meta, value));
      var before = JSON.stringify(PC.toBackend(meta, this.original[name]));
      if (now !== before) this.dirty.add(name); else this.dirty.delete(name);
    }
    (this.instances[name] || []).forEach(function (inst) {
      if (inst.widget !== sourceWidget) { try { inst.widget.setValue(value); } catch (e) { /* ignore */ } }
    });
    this.applyDynamic();
    this.updateFooter();
    clearTimeout(this._hookTimer);
    this._hookTimer = setTimeout(function () {
      if (self._destroyed) return;
      self.changeHooks.forEach(function (fn) { try { fn(self.record); } catch (e) { console.warn(e); } });
    }, 300);
  };

  FormView.prototype.applyDynamic = function () {
    var self = this;
    Object.keys(this.instances).forEach(function (name) {
      (self.instances[name] || []).forEach(function (inst) { self.applyInstance(inst); });
    });
    this.buttons.forEach(function (b) {
      var hidden = !PC.groupsOk(b.def.groups) || (b.def.invisible !== null && PC.evalExpr(b.def.invisible, self.record, false));
      b.el.style.display = hidden ? 'none' : '';
    });
    this.genericDynamic.forEach(function (g) {
      var hidden = (g.groups !== null && !PC.groupsOk(g.groups)) || (g.invisible !== null && PC.evalExpr(g.invisible, self.record, false));
      g.el.classList.toggle('invisible', hidden);
    });
    this.updateStatusbars();
    this.customWidgets.forEach(function (h) { if (h._pcRefresh) { try { h._pcRefresh(); } catch (e) { console.warn(e); } } });
  };

  FormView.prototype.mountCustomWidget = function (tag, el, parent) {
    var holder = document.createElement('div');
    holder.className = 'pc_cw pc_cw_' + tag.replace(/-/g, '_');
    parent.appendChild(holder);
    this.customWidgets.push(holder);
    var fn = PC.formWidgets && PC.formWidgets[tag];
    if (!fn) { holder.textContent = 'Widget ' + tag + ' is not available.'; return; }
    try {
      fn({ holder: holder, el: el, attrs: attrMap(el), form: this, model: this.model, resId: this.isNew ? false : this.resId });
    } catch (e) {
      console.error('Widget ' + tag + ' failed', e);
      holder.textContent = 'Widget error: ' + (e.message || e);
    }
  };

  /* ------------------------------------------------ footer / save */
  FormView.prototype.buildFooter = function (main) {
    var self = this;
    var footer = PC.h('div', 'o_form_footer');
    var left = PC.h('div', 'left');
    var right = PC.h('div', 'right');
    this.saveBtn = PC.h('button', 'btn btn-primary', 'Save');
    this.saveBtn.type = 'button';
    this.saveBtn.addEventListener('click', function () { self.save(); });
    this.discardBtn = PC.h('button', 'btn btn-secondary', 'Discard');
    this.discardBtn.type = 'button';
    this.discardBtn.addEventListener('click', function () { self.discard(); });
    this.dirtySpan = PC.h('span', 'small muted');
    left.appendChild(this.saveBtn); left.appendChild(this.discardBtn); left.appendChild(this.dirtySpan);
    var auditParts = [];
    if (this.record.create_date) auditParts.push('Created ' + PC.fmtDateTime(this.record.create_date) + (this.record.create_uid ? ' by ' + this.record.create_uid[1] : ''));
    if (this.record.write_date) auditParts.push('Last updated ' + PC.fmtDateTime(this.record.write_date));
    if (auditParts.length) right.appendChild(PC.h('span', 'small muted', auditParts.join(' · ')));
    footer.appendChild(left); footer.appendChild(right);
    main.appendChild(footer);
  };

  FormView.prototype.updateFooter = function () {
    if (!this.saveBtn) return;
    var n = this.dirty.size;
    this.saveBtn.disabled = this.saving || (!this.isNew && n === 0);
    this.saveBtn.textContent = this.saving ? 'Saving…' : 'Save';
    this.discardBtn.disabled = this.saving || (!this.isNew && n === 0 && !this.isNew);
    if (this.isNew) this.dirtySpan.innerHTML = n ? '<span class="o_dirty_dot"></span>New record — not saved yet' : 'New record';
    else if (n) this.dirtySpan.innerHTML = '<span class="o_dirty_dot"></span>' + n + ' unsaved change' + (n > 1 ? 's' : '');
    else this.dirtySpan.textContent = 'All changes saved';
  };

  FormView.prototype.save = async function () {
    if (this.saving) return;
    var vals = {};
    var self = this;
    if (this.isNew) {
      Object.keys(this.instances).forEach(function (name) {
        var inst = (self.instances[name] || [])[0];
        if (!inst) return;
        var meta = inst.meta;
        if (meta.type === 'one2many') return;
        var ro = !!meta.readonly || self.evalBool(inst.el, 'readonly', false);
        if (ro) return;
        vals[name] = PC.toBackend(meta, self.record[name]);
      });
    } else {
      this.dirty.forEach(function (name) {
        var meta = self.meta[name] || { type: 'char' };
        vals[name] = PC.toBackend(meta, self.record[name]);
      });
      if (!Object.keys(vals).length) { PC.toast('No changes to save', 'info'); return; }
    }
    this.saving = true; this.updateFooter();
    try {
      if (this.isNew) {
        var id = await PC.api.create(this.model, vals);
        var newId = Array.isArray(id) ? id[0] : id;
        this.saving = false;
        PC.toast('Record created', 'good');
        PC.openRecord(this.model, newId);
        return;
      }
      await PC.api.write(this.model, [this.resId], vals);
      PC.toast('Changes saved', 'good');
      await this.reloadRecord();
      if (this.chatter) this.chatter.reload();
    } catch (e) { PC.showError(e); }
    finally { this.saving = false; this.updateFooter(); }
  };

  FormView.prototype.discard = async function () {
    if (this.isNew) {
      var changed = this.dirty.size > 0;
      if (changed && !(await PC.confirm('Discard new record?', 'All values entered on this new record will be lost.', 'Discard', { danger: true }))) return;
      if (this.action && this.action.xml_id) PC.openAction(this.action.xml_id);
      else if (this.action && this.action.res_model) PC.openAction(PC.modelActionMap[this.action.res_model] || 'padcareone.action_dashboard');
      else PC.openAction('padcareone.action_dashboard');
      return;
    }
    if (!this.dirty.size) return;
    if (!(await PC.confirm('Discard changes?', 'Your unsaved changes will be reverted to the last saved values.', 'Discard changes', { danger: true }))) return;
    await this.reloadRecord();
    PC.toast('Changes discarded', 'info');
  };

  FormView.prototype.reloadRecord = async function () {
    if (this.isNew || !this.resId) return;
    var self = this;
    var rows = await PC.api.webRead(this.model, [this.resId]);
    if (!rows || !rows.length) { PC.toast('The record is no longer accessible.', 'warn'); return; }
    this.record = rows[0];
    this.original = JSON.parse(JSON.stringify(this.record));
    this.dirty.clear();
    Object.keys(this.instances).forEach(function (name) {
      (self.instances[name] || []).forEach(function (inst) { try { inst.widget.setValue(self.record[name]); } catch (e) { /* ignore */ } });
    });
    this.applyDynamic();
    this.customWidgets.forEach(function (h) {
      var fn = h._pcReload || h._pcRefresh;
      if (fn) { try { fn(); } catch (e) { console.warn(e); } }
    });
    this.refreshStats();
    this.updateFooter();
    if (PC.refreshBreadcrumbRecord) PC.refreshBreadcrumbRecord(this.record);
  };

  FormView.prototype.afterServerChange = async function () {
    await this.reloadRecord();
    if (this.chatter) this.chatter.reload();
  };

  FormView.prototype.addChangeHook = function (fn) { this.changeHooks.push(fn); };

  PC.FormView = FormView;
  PC.renderForm = async function (container, opts) {
    var fv = new FormView(container, opts);
    try {
      await fv.init();
    } catch (e) {
      if (PC._handleAuthError && e && (e.status === 401 || (e.data && e.data.name === 'odoo.http.SessionExpiredException'))) throw e;
      container.innerHTML = '';
      var box = PC.h('div', 'pc_card');
      box.innerHTML = '<h3>Unable to open the form</h3><div class="pc_note pc_note_danger"><div>' + PC.esc(PC.errText(e)) + '</div></div>' +
        '<div style="margin-top:12px"><button class="btn btn-secondary" id="pc_form_back">Back</button></div>';
      container.appendChild(box);
      var bb = box.querySelector('#pc_form_back');
      if (bb) bb.addEventListener('click', function () { history.back(); });
      return null;
    }
    PC.currentForm = fv;
    return fv;
  };
})(window.PC);
