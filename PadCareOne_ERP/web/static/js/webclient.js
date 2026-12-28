/* PadCareOne ERP — Odoo-style web client shell: navbar, apps launcher, menus, breadcrumbs, router. */
(function (PC) {
  'use strict';

  var APP_ICONS = { onboarding: '🚀', customers: '🏢', sales: '🛒', masters: '🗂', fieldos: '🧰', settings: '⚙️' };
  var APP_ICONS_FALLBACK = ['✦', '◆', '●', '▲', '■'];
  var MENU_ICONS = {
    'padcareone.action_dashboard': '📊', 'padcareone.action_onboardings': '📋', 'padcareone.action_ceo_inbox': '⚖️',
    'padcareone.action_activity': '🕘', 'padcareone.action_logos': '🎨', 'padcareone.action_ifms': '🤝',
    'padcareone.action_customers': '🏢', 'padcareone.action_customer_wizard': '➕',
    'padcareone.action_sale_orders': '🛒', 'padcareone.action_so_wizard': '➕',
    'padcareone.action_renewal_orders': '♻️', 'padcareone.action_void_orders': '⛔',
    'padcareone.action_short_closes': '✂️', 'padcareone.action_products': '📦',
    'padcareone.action_agreements': '📄', 'padcareone.action_addresses': '📍',
    'padcareone.action_users': '👥', 'padcareone.action_groups': '🔐', 'padcareone.action_acls': '🛡️',
    'padcareone.action_rules': '📜', 'padcareone.action_sequences': '🔢', 'padcareone.action_demo': '🧪',
    'padcareone.action_fieldos': '🏠', 'padcareone.action_fieldos_calendar': '📅',
    'padcareone.action_fieldos_myday': '📍', 'padcareone.action_fieldos_trackers': '📈',
    'padcareone.action_installations': '🏗️', 'padcareone.action_service_tickets': '🎫',
    'padcareone.action_field_days': '🚐', 'padcareone.action_field_stops': '📌',
    'padcareone.action_service_cards': '🧾', 'padcareone.action_field_beats': '🗺️',
    'padcareone.action_field_beat_lines': '🧭', 'padcareone.action_field_technicians': '🧑‍🔧',
    'padcareone.action_field_vehicles': '🛵', 'padcareone.action_waste_bags': '⚖️', 'padcareone.action_trip_logs': '⛽',
  };

  function appIcon(app) {
    if (app && APP_ICONS[app.icon || app.id]) return APP_ICONS[app.icon || app.id];
    var i = (app && app.name ? app.name.charCodeAt(0) : 0) % APP_ICONS_FALLBACK.length;
    return APP_ICONS_FALLBACK[i];
  }
  function menuIcon(menu) {
    if (!menu) return '•';
    if (MENU_ICONS[menu.action]) return MENU_ICONS[menu.action];
    if ((menu.name || '').toLowerCase().indexOf('new ') === 0) return '➕';
    return '•';
  }
  function safe(fn, arg) { try { return fn(arg); } catch (e) { console.warn(e); } }

  PC.recordTitle = function (model, rec, resId) {
    if (resId === 'new' || (rec && rec.id === false && !rec.name)) return 'New';
    if (!rec) return resId ? ('#' + resId) : 'New';
    if (rec.name) return String(rec.name);
    if (rec.display_name) return String(rec.display_name);
    if (rec.label) return String(rec.label);
    if (rec.code) return String(rec.code);
    if (rec.login) return String(rec.login);
    if (rec.id) return '#' + rec.id;
    return 'New';
  };

  PC.Client = {
    el: null, viewEl: null, crumbsEl: null, currentAction: null, currentApp: null,
    currentList: null, adhoc: null, adhocSeq: 0, navToken: 0, crumbModel: null, crumbCurrentEl: null,

    /* ------------------------------------------------ boot */
    boot: function () {
      var el = this.el = document.getElementById('pc_app');
      if (!el) return;
      el.innerHTML =
        '<div class="o-navbar" role="banner">' +
          '<div class="o-navbar_brand" id="pc_brand" title="PadCareOne home" aria-label="PadCareOne ERP home"><img class="pc_nav_logo" src="/web/static/img/padcare-logo.png" alt="PadCare"><span class="pc_nav_brand_one">One</span><span class="pc_nav_brand_erp">ERP</span></div>' +
          '<button type="button" class="o-apps_btn" id="pc_apps_btn" title="Apps" aria-label="Apps">▦</button>' +
          '<span class="o-navbar_appname" id="pc_appname" style="display:none"></span>' +
          '<nav class="o-navbar_menus" id="pc_nav_menus" aria-label="Application menus"></nav>' +
          '<div class="o-navbar_right">' +
            '<button type="button" class="o_nav_icon_btn" id="pc_nav_activity" title="Activity feed" aria-label="Activity">🕘</button>' +
            '<div class="o_menu" id="pc_user_menu">' +
              '<button type="button" class="o_user_btn" id="pc_user_btn" aria-haspopup="true">' +
                '<span class="o_avatar" id="pc_user_avatar"></span>' +
                '<span class="o_user_meta"><b id="pc_user_name"></b><span id="pc_user_role"></span></span>' +
                '<span style="font-size:10px;color:#8b8295">▼</span>' +
              '</button>' +
              '<div class="o_menu_dropdown" id="pc_user_menu_dd" style="right:0;left:auto;min-width:250px"></div>' +
            '</div>' +
          '</div>' +
        '</div>' +
        '<div class="o_apps_menu" id="pc_apps_menu" role="dialog" aria-label="Applications"></div>' +
        '<div class="o-content" id="pc_content"><div class="o_breadcrumb" id="pc_breadcrumb"></div><div id="pc_view"></div></div>';
      this.viewEl = el.querySelector('#pc_view');
      this.crumbsEl = el.querySelector('#pc_breadcrumb');
      var self = this;

      el.querySelector('#pc_brand').addEventListener('click', function () { self.goHome(); });
      el.querySelector('#pc_apps_btn').addEventListener('click', function (ev) {
        ev.stopPropagation();
        self.closeNavMenus();
        self.closeUserMenu();
        el.querySelector('#pc_apps_menu').classList.toggle('open');
      });
      el.querySelector('#pc_nav_activity').addEventListener('click', function () {
        if (PC.session && PC.session.actions && PC.session.actions['padcareone.action_activity']) PC.openAction('padcareone.action_activity');
        else PC.toast('Activity feed is not available for your role.', 'info', 2000);
      });
      el.querySelector('#pc_user_btn').addEventListener('click', function (ev) {
        ev.stopPropagation();
        el.querySelector('#pc_apps_menu').classList.remove('open');
        self.closeNavMenus();
        self.renderUserMenu();
        el.querySelector('#pc_user_menu').classList.toggle('open');
      });
      document.addEventListener('click', function (ev) {
        var am = el.querySelector('#pc_apps_menu');
        if (am.classList.contains('open') && !am.contains(ev.target) && ev.target.id !== 'pc_apps_btn') am.classList.remove('open');
        if (!el.querySelector('#pc_user_menu').contains(ev.target)) self.closeUserMenu();
        if (!ev.target.closest || !ev.target.closest('.o_app_menu')) self.closeNavMenus();
      });
      document.addEventListener('keydown', function (ev) {
        if (ev.key === 'Escape') { el.querySelector('#pc_apps_menu').classList.remove('open'); self.closeNavMenus(); self.closeUserMenu(); }
      });
      this.updateUserChip();
      this.setActiveApp((PC.session.apps || [])[0] || null, null);
      window.addEventListener('hashchange', function () { self.route(); });
    },

    closeAppsMenu: function () { var el = this.el; if (el) el.querySelector('#pc_apps_menu').classList.remove('open'); },
    closeUserMenu: function () { var el = this.el; var m = el && el.querySelector('#pc_user_menu'); if (m) m.classList.remove('open'); },
    closeNavMenus: function () {
      var el = this.el; if (!el) return;
      Array.prototype.forEach.call(el.querySelectorAll('.o_app_menu.open'), function (m) { m.classList.remove('open'); });
    },

    updateUserChip: function () {
      var s = PC.session || {};
      var av = document.getElementById('pc_user_avatar'); if (av) av.textContent = PC.initials(s.name || s.login || '?');
      var nm = document.getElementById('pc_user_name'); if (nm) nm.textContent = s.name || s.login || '';
      var rl = document.getElementById('pc_user_role'); if (rl) rl.textContent = s.role_label || 'User';
    },

    renderUserMenu: function () {
      var dd = document.getElementById('pc_user_menu_dd'); if (!dd) return;
      var s = PC.session || {}, acts = s.actions || {};
      var self = this;
      function item(key, ic, label) {
        return '<button type="button" class="o_dropdown_item" data-mi="' + key + '"><span class="ic">' + ic + '</span><span>' + PC.escape(label) + '</span></button>';
      }
      var html = '<div style="padding:8px 10px 6px"><b style="display:block;font-size:13.5px">' + PC.escape(s.name || '') + '</b>' +
        '<span class="small muted">' + PC.escape(s.login || '') + ' · ' + PC.escape(s.role_label || 'User') + '</span></div><div class="o_dropdown_sep"></div>';
      html += item('profile', '👤', 'Profile & API Keys');
      if (acts['padcareone.action_activity']) html += item('activity', '🕘', 'Activity');
      if (s.is_admin) {
        if (acts['padcareone.action_users']) html += item('users', '👥', 'Users & Roles');
        if (acts['padcareone.action_groups']) html += item('groups', '🔐', 'Access Groups');
        if (acts['padcareone.action_rules']) html += item('rules', '📜', 'Record Rules');
        if (acts['padcareone.action_demo']) html += item('demo', '🧪', 'Demo Data');
      }
      html += '<div class="o_dropdown_sep"></div>' + item('logout', '⎋', 'Log out');
      dd.innerHTML = html;
      Array.prototype.forEach.call(dd.querySelectorAll('[data-mi]'), function (b) {
        b.addEventListener('click', async function () {
          var k = b.getAttribute('data-mi');
          self.closeUserMenu();
          if (k === 'profile') { PC.openProfileDialog(); return; }
          if (k === 'activity') { PC.openAction('padcareone.action_activity'); return; }
          if (k === 'users') { PC.openAction('padcareone.action_users'); return; }
          if (k === 'groups') { PC.openAction('padcareone.action_groups'); return; }
          if (k === 'rules') { PC.openAction('padcareone.action_rules'); return; }
          if (k === 'demo') { PC.openAction('padcareone.action_demo'); return; }
          if (k === 'logout') {
            try { await PC.rawRpc('/web/session/logout', {}); } catch (e) { /* ignore */ }
            location.href = '/web/login';
          }
        });
      });
    },

    homeAction: function () {
      var s = PC.session || {};
      if (s.actions && s.actions['padcareone.action_dashboard']) return 'padcareone.action_dashboard';
      var apps = s.apps || [];
      if (apps.length && apps[0].menus && apps[0].menus.length) return apps[0].menus[0].action;
      return null;
    },
    goHome: function () { var h = this.homeAction(); if (h) PC.openAction(h); },

    findAppByAction: function (xmlid) {
      if (!xmlid) return null;
      var apps = (PC.session && PC.session.apps) || [];
      for (var i = 0; i < apps.length; i++) {
        if ((apps[i].menus || []).some(function (m) { return m.action === xmlid; })) return apps[i];
      }
      return null;
    },
    findAppByModel: function (model) {
      var xmlid = model && PC.modelActionMap[model];
      return xmlid ? this.findAppByAction(xmlid) : null;
    },

    renderNavItems: function (container, items, activeXmlid) {
      var self = this;
      (items || []).forEach(function (m) {
        var b = PC.h('button', 'o_dropdown_item o_nav_item' + (m.action === activeXmlid ? ' active' : ''));
        b.type = 'button'; b.setAttribute('data-action', m.action || '');
        b.appendChild(PC.h('span', 'ic', menuIcon(m)));
        b.appendChild(PC.h('span', '', m.name));
        b.addEventListener('click', function (ev) {
          ev.stopPropagation();
          self.closeNavMenus();
          if (m.action) PC.openAction(m.action);
        });
        container.appendChild(b);
      });
    },

    setActiveApp: function (app, activeXmlid) {
      this.currentApp = app || null;
      var self = this, el = this.el; if (!el) return;
      var nameEl = el.querySelector('#pc_appname'); if (nameEl) nameEl.textContent = app ? app.name : '';
      var menusEl = el.querySelector('#pc_nav_menus'); menusEl.innerHTML = '';
      var apps = (PC.session && PC.session.apps) || [];
      apps.forEach(function (a) {
        var isCur = !!(app && a.id === app.id);
        var wrap = PC.h('div', 'o_menu o_app_menu' + (isCur ? ' active-app' : ''));
        wrap.setAttribute('data-app', a.id);
        var btn = PC.h('button', 'o_menu_btn o_app_menu_btn' + (isCur ? ' active' : ''));
        btn.type = 'button'; btn.setAttribute('data-app-btn', a.id);
        btn.setAttribute('aria-haspopup', 'true');
        btn.appendChild(PC.h('span', 'o_app_menu_icon', appIcon(a)));
        btn.appendChild(PC.h('span', '', a.name));
        btn.appendChild(PC.h('span', 'o_caret', '▾'));
        var dd = PC.h('div', 'o_menu_dropdown o_app_menu_dropdown');
        if (a.menu_groups && a.menu_groups.length) {
          a.menu_groups.forEach(function (g) {
            var grp = PC.h('div', 'o_menu_group');
            grp.appendChild(PC.h('div', 'o_dropdown_title', g.name));
            self.renderNavItems(grp, g.children || [], activeXmlid);
            dd.appendChild(grp);
          });
        } else {
          self.renderNavItems(dd, a.menus || [], activeXmlid);
        }
        btn.addEventListener('click', function (ev) {
          ev.stopPropagation();
          var wasOpen = wrap.classList.contains('open');
          self.closeNavMenus(); self.closeAppsMenu(); self.closeUserMenu();
          if (!wasOpen) wrap.classList.add('open');
        });
        wrap.appendChild(btn);
        wrap.appendChild(dd);
        menusEl.appendChild(wrap);
      });
      this.renderAppsMenu(app, (app && app.menus) || []);
    },

    renderAppsMenu: function (app, menus) {
      var el = this.el, box = el.querySelector('#pc_apps_menu');
      var apps = (PC.session && PC.session.apps) || [];
      var html = '<h4>Apps</h4><div class="o_apps_grid">';
      apps.forEach(function (a) {
        var cur = app && a.id === app.id;
        html += '<button type="button" class="o_app_card' + (cur ? ' current' : '') + '" data-app="' + PC.escape(a.id) + '">' +
          '<span class="o_app_icon" style="background:' + PC.escape(a.color || '#714B67') + '">' + appIcon(a) + '</span>' +
          '<span><b>' + PC.escape(a.name) + '</b><span>' + (a.menus || []).length + ' menu' + ((a.menus || []).length === 1 ? '' : 's') + '</span></span></button>';
      });
      html += '</div>';
      if (app && menus.length) {
        html += '<div class="o_app_launch_sub"><h5>Shortcuts · ' + PC.escape(app.name) + '</h5>' +
          menus.map(function (m) { return '<button type="button" class="btn btn-secondary btn-sm" data-shortcut="' + PC.escape(m.action) + '">' + PC.escape(m.name) + '</button>'; }).join('') + '</div>';
      }
      box.innerHTML = html;
      var self = this;
      Array.prototype.forEach.call(box.querySelectorAll('[data-app]'), function (b) {
        b.addEventListener('click', function () {
          var id = b.getAttribute('data-app');
          var a = ((PC.session && PC.session.apps) || []).find(function (x) { return x.id === id; });
          self.closeAppsMenu();
          if (a && a.menus && a.menus.length) PC.openAction(a.menus[0].action);
        });
      });
      Array.prototype.forEach.call(box.querySelectorAll('[data-shortcut]'), function (b) {
        b.addEventListener('click', function () { self.closeAppsMenu(); PC.openAction(b.getAttribute('data-shortcut')); });
      });
    },

    /* ------------------------------------------------ breadcrumb */
    setBreadcrumb: function (parts) {
      var el = this.crumbsEl; if (!el) return;
      el.innerHTML = '';
      this.crumbCurrentEl = null;
      parts = parts || [];
      parts.forEach(function (p, i) {
        if (i > 0) { var sep = PC.h('span', 'sep', '›'); el.appendChild(sep); }
        if (p.onClick && !p.current) {
          var b = PC.h('button', '', ' ' + p.label); b.type = 'button'; b.textContent = p.label;
          b.addEventListener('click', p.onClick); el.appendChild(b);
        } else {
          var s = PC.h('span', p.current ? 'current' : '', p.label);
          el.appendChild(s);
          if (p.current) PC.Client.crumbCurrentEl = s;
        }
      });
    },

    showRouteError: function (e, title) {
      var msg = (e && (e.message || (e.data && e.data.message))) || String(e);
      var view = this.viewEl; view.innerHTML = '';
      var box = PC.h('div', 'pc_card');
      box.innerHTML = '<h3>' + PC.escape(title || 'Unable to open this screen') + '</h3>' +
        '<div class="pc_note pc_note_danger"><span>✕</span><div>' + PC.escape(msg).replace(/\n/g, '<br>') + '</div></div>' +
        '<div class="o_inline_actions"><button type="button" class="btn btn-secondary" id="pc_err_home">⌂ Go to the dashboard</button></div>';
      view.appendChild(box);
      var b = box.querySelector('#pc_err_home');
      if (b) b.addEventListener('click', function () { var h = PC.Client.homeAction(); if (h) PC.openAction(h); });
    },

    /* ------------------------------------------------ router */
    route: async function () {
      var self = this, view = this.viewEl;
      if (!PC.session) return;
      this.closeAppsMenu(); this.closeUserMenu();
      var hash = location.hash || '';
      var m = hash.match(/^#\/action\/([^\/]+)(?:\/(.+))?$/);
      if (!m) {
        var home = this.homeAction();
        if (!home) { view.innerHTML = '<div class="pc_card"><h3>No applications available</h3><div class="muted">Your user has no access to any application. Contact your administrator.</div></div>'; return; }
        this.adhoc = null;
        PC.openAction(home);
        return;
      }
      var xmlid = decodeURIComponent(m[1]);
      var idPart = m[2] ? decodeURIComponent(m[2]) : '';
      this.adhoc = null;
      var token = ++this.navToken;
      var action;
      try { action = await PC.api.actionLoad(xmlid); }
      catch (e) {
        if (PC._handleAuthError(e, e && e.status)) return;
        if (token !== this.navToken) return;
        this.showRouteError(e, 'Unable to open this action');
        return;
      }
      if (token !== this.navToken) return;
      this.currentAction = action;
      var app = this.findAppByAction(xmlid) || this.findAppByModel(action.res_model) || null;
      this.setActiveApp(app, xmlid);
      var appName = app ? app.name : '';
      var homeCb = function () { self.goHome(); };
      var appCb = function () { if (app && app.menus && app.menus.length) PC.openAction(app.menus[0].action); };
      PC.currentList = null;

      if (action.type === 'ir.actions.client') {
        this.setBreadcrumb([{ label: 'Home', onClick: homeCb }, { label: appName, onClick: appCb }, { label: action.name, current: true }]);
        document.title = action.name + ' — PadCareOne ERP';
        PC.currentForm = null;
        view.innerHTML = '';
        try {
          var fn = PC.clientActions && PC.clientActions[action.tag];
          if (!fn) throw new Error('The client action "' + action.tag + '" is not available.');
          await fn(view, action.params || {}, action);
        } catch (e) {
          if (PC._handleAuthError(e, e && e.status)) return;
          if (token !== this.navToken) return;
          this.showRouteError(e, action.name);
        }
        return;
      }

      var model = action.res_model;
      var views = action.views || [];
      var listArch = (views.find(function (v) { return v.type === 'list'; }) || {}).arch || '';
      var formArch = (views.find(function (v) { return v.type === 'form'; }) || {}).arch || '';

      if (idPart) {
        var resId = idPart === 'new' ? 'new' : parseInt(idPart, 10);
        if (idPart !== 'new' && (isNaN(resId) || resId <= 0)) { this.showRouteError(new Error('Invalid record id "' + idPart + '".'), action.name); return; }
        this.setBreadcrumb([{ label: 'Home', onClick: homeCb }, { label: appName, onClick: appCb }, { label: action.name, onClick: function () { PC.openAction(xmlid); } }, { label: idPart === 'new' ? 'New' : ('#' + idPart), current: true }]);
        document.title = action.name + ' — PadCareOne ERP';
        PC.currentForm = null;
        var fv = await PC.renderForm(view, { model: model, arch: formArch, resId: resId, action: action });
        if (token !== this.navToken) return;
        if (fv) {
          this.crumbModel = model;
          var nm = PC.recordTitle(model, fv.record, resId);
          this.setBreadcrumb([{ label: 'Home', onClick: homeCb }, { label: appName, onClick: appCb }, { label: action.name, onClick: function () { PC.openAction(xmlid); } }, { label: nm, current: true }]);
          document.title = nm + ' — PadCareOne ERP';
        }
        return;
      }

      this.setBreadcrumb([{ label: 'Home', onClick: homeCb }, { label: appName, onClick: appCb }, { label: action.name, current: true }]);
      document.title = action.name + ' — PadCareOne ERP';
      PC.currentForm = null;
      view.innerHTML = '<div class="o_action_titlebar"><h2>' + PC.escape(action.name) + '</h2></div><div id="pc_list_root"></div>';
      var listRoot = view.querySelector('#pc_list_root');
      try {
        await PC.renderList(listRoot, {
          model: model, arch: listArch, action: action, domain: action.domain || [], name: action.name,
          onOpen: function (id) { PC.openRecord(model, id); },
          onCreate: function () { PC.openNew(model); },
        });
      } catch (e) {
        if (PC._handleAuthError(e, e && e.status)) return;
        if (token !== this.navToken) return;
        this.showRouteError(e, action.name);
      }
    },

    /* ------------------------------------------------ ad-hoc filtered list */
    renderAdhoc: async function () {
      var a = this.adhoc; if (!a) return;
      var self = this, seq = this.adhocSeq;
      var xmlid = PC.modelActionMap[a.model];
      if (!xmlid) { PC.toast('No list view exists for this record type.', 'info'); return; }
      var base;
      try { base = await PC.api.actionLoad(xmlid); }
      catch (e) { if (!PC._handleAuthError(e, e && e.status)) this.showRouteError(e, a.title); return; }
      if (seq !== this.adhocSeq) return;
      var app = this.findAppByAction(xmlid) || this.currentApp || ((PC.session.apps || [])[0] || null);
      this.setActiveApp(app, xmlid);
      var appName = app ? app.name : '';
      var homeCb = function () { self.goHome(); };
      var appCb = function () { if (app && app.menus && app.menus.length) PC.openAction(app.menus[0].action); };
      this.setBreadcrumb([{ label: 'Home', onClick: homeCb }, { label: appName, onClick: appCb }, { label: a.title, current: true }]);
      document.title = a.title + ' — PadCareOne ERP';
      PC.currentForm = null;
      var view = this.viewEl;
      view.innerHTML = '<div class="o_action_titlebar"><h2>' + PC.escape(a.title) + '</h2></div><div id="pc_list_root"></div>';
      var rootEl = view.querySelector('#pc_list_root');
      var listArch = ((base.views || []).find(function (v) { return v.type === 'list'; }) || {}).arch || '';
      try {
        PC.currentList = await PC.renderList(rootEl, {
          model: a.model, arch: listArch, action: base, domain: a.domain || [], name: a.title,
          onOpen: function (id) { PC.openRecord(a.model, id); },
          onCreate: function () { PC.openNew(a.model); },
        });
      } catch (e) { if (!PC._handleAuthError(e, e && e.status)) this.showRouteError(e, a.title); }
    },

    /* ------------------------------------------------ client page from record actions */
    openClient: async function (tag, params, name, xmlid) {
      var self = this, view = this.viewEl;
      if (!PC.clientActions || !PC.clientActions[tag]) { PC.toast('This action is not available.', 'warn'); return; }
      this.adhoc = null;
      this.closeAppsMenu(); this.closeUserMenu();
      var app = (xmlid && this.findAppByAction(xmlid)) || this.currentApp || ((PC.session.apps || [])[0] || null);
      this.setActiveApp(app, xmlid || null);
      var appName = app ? app.name : '';
      var homeCb = function () { self.goHome(); };
      var appCb = function () { if (app && app.menus && app.menus.length) PC.openAction(app.menus[0].action); };
      this.setBreadcrumb([{ label: 'Home', onClick: homeCb }, { label: appName, onClick: appCb }, { label: name || 'Action', current: true }]);
      document.title = (name || 'Action') + ' — PadCareOne ERP';
      PC.currentForm = null;
      view.innerHTML = '';
      try { await PC.clientActions[tag](view, params || {}, { tag: tag, params: params || {}, name: name || '' }); }
      catch (e) {
        if (PC._handleAuthError(e, e && e.status)) return;
        PC.showError(e);
        this.showRouteError(e, name || 'Action failed');
      }
    },
  };

  /* ------------------------------------------------ public navigation helpers */
  PC.openAction = function (xmlid, opts) {
    opts = opts || {};
    var suffix = opts.isNew ? 'new' : (opts.id !== undefined && opts.id !== null && opts.id !== '' ? String(opts.id) : '');
    var h = '#/action/' + encodeURIComponent(xmlid) + (suffix ? '/' + encodeURIComponent(suffix) : '');
    if (location.hash === h) { PC.Client.route(); return; }
    location.hash = h;
  };
  PC.openRecord = function (model, id) {
    var xmlid = PC.modelActionMap[model];
    if (!xmlid) { PC.toast('No screen is registered for "' + model + '".', 'info', 2500); return; }
    if (id === undefined || id === null || id === false) { PC.openAction(xmlid); return; }
    PC.openAction(xmlid, { id: id });
  };
  PC.openNew = function (model) {
    var xmlid = PC.modelActionMap[model];
    if (!xmlid) { PC.toast('No screen is registered for "' + model + '".', 'info', 2500); return; }
    PC.openAction(xmlid, { isNew: true });
  };
  PC.openAdhocList = function (model, domain, title) {
    if (!PC.modelActionMap[model]) { PC.toast('No list view exists for this record type.', 'info'); return; }
    PC.Client.adhoc = { model: model, domain: domain || [], title: title || 'Records' };
    PC.Client.adhocSeq = (PC.Client.adhocSeq || 0) + 1;
    PC.Client.renderAdhoc();
  };
  PC.openRelatedList = function (model, domain, title) { PC.openAdhocList(model, domain, title || 'Related records'); };
  PC.openRelated = function (model, id) {
    if (model === 'padcare.exception' && PC.session && PC.session.actions && PC.session.actions['padcareone.action_ceo_inbox']) { PC.openAction('padcareone.action_ceo_inbox'); return; }
    if (!PC.modelActionMap[model]) { PC.toast('This record type has no screen in the app.', 'info', 2200); return; }
    PC.openRecord(model, id);
  };
  PC.openClientPage = function (tag, params, name) {
    var acts = (PC.session && PC.session.actions) || {};
    var xmlid = null;
    if (tag === 'pc_so_wizard') xmlid = 'padcareone.action_so_wizard';
    else if (tag === 'pc_customer_wizard') xmlid = 'padcareone.action_customer_wizard';
    else if (tag === 'pc_fieldos') {
      var pg = (params && params.page) || 'dashboard';
      xmlid = pg === 'calendar' ? 'padcareone.action_fieldos_calendar' : pg === 'myday' ? 'padcareone.action_fieldos_myday' : pg === 'trackers' ? 'padcareone.action_fieldos_trackers' : 'padcareone.action_fieldos';
    }
    return PC.Client.openClient(tag, params || {}, name || 'Action', xmlid && acts[xmlid] ? xmlid : null);
  };

  PC.handleActionResult = function (res) {
    if (!res || typeof res !== 'object') return false;
    if (res.type === 'ir.actions.act_window') {
      if (res.res_id) { PC.openRecord(res.res_model, res.res_id); return true; }
      if (res.res_model && PC.modelActionMap[res.res_model]) { PC.openAction(PC.modelActionMap[res.res_model]); return true; }
      return false;
    }
    if (res.type === 'ir.actions.client' && res.tag) {
      if (PC.clientActions && PC.clientActions[res.tag]) { PC.openClientPage(res.tag, res.params || {}, res.name || 'Action'); return true; }
      PC.toast('This action is not available in the client.', 'warn', 2500);
      return true;
    }
    if (res.ok) {
      var msg = '';
      if (res.agreement_code) msg = 'Agreement ' + res.agreement_code + (res.agreement_name ? ' (' + res.agreement_name + ')' : '') + ' created for Legal.';
      else if (res.stage === 'done') msg = 'Onboarding completed.';
      else if (res.stage) msg = 'Stage approved — now at ' + res.stage + '.';
      else if (res.message) msg = res.message;
      if (msg) PC.toast(msg, 'good', 3200);
      return true;
    }
    if (res.status === 'pending' && res.stage) { PC.toast('CEO exception requested for the ' + res.stage + ' stage.', 'good', 3000); return true; }
    return false;
  };

  PC.updateNavbarApp = function () {
    var c = PC.Client;
    if (!c || !c.el) return;
    c.updateUserChip();
    c.setActiveApp(c.currentApp, c.currentAction ? c.currentAction.xml_id : null);
  };
  PC.onSessionChange = function (info) { PC.updateNavbarApp(); };
  PC.refreshBreadcrumbRecord = function (record) {
    var c = PC.Client;
    if (!c || !c.crumbCurrentEl || !c.crumbModel) return;
    var nm = PC.recordTitle(c.crumbModel, record, record && record.id);
    c.crumbCurrentEl.textContent = nm;
    document.title = nm + ' — PadCareOne ERP';
  };
})(window.PC);
