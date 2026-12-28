/* PadCareOne ERP — ORM/RPC client, session helpers and formatting utilities. */
window.PC = window.PC || {};
(function (PC) {
  'use strict';
  PC._rpcSeq = 0;
  PC._pending = 0;

  class RpcError extends Error {
    constructor(data, status) {
      super((data && data.message) || 'Server error');
      this.name = (data && data.name) || 'Error';
      this.data = data || {};
      this.status = status || 0;
    }
  }
  PC.RpcError = RpcError;

  PC.setLoading = function (on) {
    PC._pending = Math.max(0, PC._pending + (on ? 1 : -1));
    const bar = document.getElementById('pc_loading_bar');
    if (bar) bar.classList.toggle('active', PC._pending > 0);
  };

  PC._handleAuthError = function (err, status) {
    const nm = (err && err.name) || '';
    const expired = status === 401 || nm === 'odoo.http.SessionExpiredException';
    if (expired && !location.pathname.startsWith('/web/login')) {
      PC.session = null;
      location.href = '/web/login';
    }
    return expired;
  };

  PC.rawRpc = async function (path, params) {
    PC.setLoading(true);
    try {
      let res;
      try {
        res = await fetch(path, {
          method: 'POST', credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ jsonrpc: '2.0', id: ++PC._rpcSeq, params: params || {} }),
        });
      } catch (netErr) {
        throw new RpcError({ name: 'network', message: 'Cannot reach the PadCareOne server. Is it still running?' });
      }
      let json = null;
      try { json = await res.json(); } catch (e) { json = null; }
      if (!json) throw new RpcError({ name: 'server', message: 'Unexpected server response (' + res.status + ').' }, res.status);
      if (json.error) {
        const data = json.error.data || { name: 'error', message: json.error.message || 'Server error' };
        const err = new RpcError(data, res.status);
        if (PC._handleAuthError(data, res.status)) throw err;
        throw err;
      }
      return json.result;
    } finally {
      PC.setLoading(false);
    }
  };

  PC.callKw = function (model, method, args, kwargs) {
    return PC.rawRpc('/web/dataset/call_kw', { model: model, method: method, args: args || [], kwargs: kwargs || {} });
  };

  const fieldCache = {};
  PC.api = {
    call: function (model, method, args, kwargs) { return PC.callKw(model, method, args || [], kwargs || {}); },
    callIds: function (model, ids, method, args, kwargs) {
      return PC.callKw(model, method, [ids || []].concat(args || []), kwargs || {});
    },
    searchRead: function (model, domain, fields, opts) {
      return PC.callKw(model, 'search_read', [], Object.assign({ domain: domain || [], fields: fields || [] }, opts || {}));
    },
    searchCount: function (model, domain) {
      return PC.callKw(model, 'search_count', [], { domain: domain || [] });
    },
    webSearchRead: function (model, domain, fields, opts) {
      return PC.callKw(model, 'web_search_read', [], Object.assign({ domain: domain || [], fields: fields || [] }, opts || {}));
    },
    read: function (model, ids, fields) { return PC.callKw(model, 'read', [ids, fields || []]); },
    webRead: function (model, ids, fields) {
      return PC.callKw(model, 'web_read', [ids], fields ? { fields: fields } : {});
    },
    webNew: function (model) { return PC.callKw(model, 'web_new', [], {}); },
    create: function (model, vals) { return PC.callKw(model, 'create', [vals]); },
    write: function (model, ids, vals) { return PC.callKw(model, 'write', [ids, vals]); },
    unlink: function (model, ids) { return PC.callKw(model, 'unlink', [ids]); },
    nameSearch: function (model, name, domain, limit) {
      return PC.callKw(model, 'name_search', [], { name: name || '', domain: domain || [], limit: limit || 20 });
    },
    fieldsGet: function (model) {
      if (!fieldCache[model]) {
        fieldCache[model] = PC.callKw(model, 'fields_get', [], { attributes: ['string', 'type', 'required', 'readonly', 'selection', 'relation', 'help'] })
          .catch(function (err) { delete fieldCache[model]; throw err; });
      }
      return fieldCache[model];
    },
    actionLoad: function (xmlid) { return PC.rawRpc('/web/action/load', { action_id: xmlid }); },
  };

  /* ---------------- session helpers ---------------- */
  PC.session = null;
  PC.esc = PC.escape;

  /* raw (non-admin-bypass) group membership — e.g. to decide whether buttons should be offered */
  PC.hasRole = function (code) {
    var s = PC.session;
    if (!s) return false;
    return (s.groups || []).indexOf(code) >= 0;
  };
  PC.hasGroup = function (code) {
    const s = PC.session;
    if (!s) return false;
    if (s.is_admin) return true;
    return (s.groups || []).indexOf(code) >= 0;
  };
  PC.can = function (model, mode) {
    const acc = PC.session && PC.session.access && PC.session.access[model];
    if (!acc) return false;
    return !!acc[mode];
  };

  /* ---------------- formatting ---------------- */
  PC.escape = function (v) {
    return String(v === null || v === undefined || v === false ? '' : v).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  };
  PC.money = function (v) {
    const n = Number(v || 0) || 0;
    return '₹' + n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  };
  PC.num = function (v) {
    const n = Number(v || 0) || 0;
    return n.toLocaleString('en-IN', { maximumFractionDigits: 2 });
  };
  const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  PC.fmtDate = function (v) {
    if (!v) return '';
    const s = String(v).slice(0, 10).split('-');
    if (s.length !== 3) return String(v);
    return parseInt(s[2], 10) + ' ' + (MONTHS[parseInt(s[1], 10) - 1] || s[1]) + ' ' + s[0];
  };
  PC.fmtDateTime = function (v) {
    if (!v) return '';
    const s = String(v).replace('T', ' ').slice(0, 16);
    const d = s.slice(0, 10), t = s.slice(11, 16);
    return PC.fmtDate(d) + (t ? ', ' + t : '');
  };
  PC.initials = function (name) {
    const parts = String(name || '?').trim().split(/\s+/).filter(Boolean);
    if (!parts.length) return '?';
    return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : '')).toUpperCase();
  };
  PC.today = function () { return new Date().toISOString().slice(0, 10); };
  PC.avatar = function (name, extra) {
    return '<span class="o_avatar ' + (extra || '') + '">' + PC.escape(PC.initials(name)) + '</span>';
  };
  PC.sleep = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };

  /* ---------------- misc helpers ---------------- */
  PC.debounce = function (fn, ms) {
    let t = null;
    return function () {
      const args = arguments, self = this;
      clearTimeout(t);
      t = setTimeout(function () { fn.apply(self, args); }, ms || 250);
    };
  };
  PC.uid = function () { PC._rpcSeq += 1; return 'u' + PC._rpcSeq; };
  PC.parseQuery = function (str) {
    const out = {};
    if (!str) return out;
    str.split('&').forEach(function (kv) {
      if (!kv) return;
      const i = kv.indexOf('=');
      const k = decodeURIComponent((i < 0 ? kv : kv.slice(0, i)).replace(/\+/g, ' '));
      const v = i < 0 ? '' : decodeURIComponent(kv.slice(i + 1).replace(/\+/g, ' '));
      out[k] = v;
    });
    return out;
  };
  PC.deepEqual = function (a, b) { return JSON.stringify(a) === JSON.stringify(b); };
  PC.clone = function (o) { return o === undefined ? o : JSON.parse(JSON.stringify(o)); };
  PC.modelActionMap = {
    'padcare.onboarding': 'padcareone.action_onboardings',
    'padcare.customer': 'padcareone.action_customers',
    'padcare.sale.order': 'padcareone.action_sale_orders',
    'padcare.renewal.order': 'padcareone.action_renewal_orders',
    'padcare.void.order': 'padcareone.action_void_orders',
    'padcare.short.close': 'padcareone.action_short_closes',
    'padcare.logo': 'padcareone.action_logos',
    'padcare.ifm': 'padcareone.action_ifms',
    'padcare.product': 'padcareone.action_products',
    'padcare.agreement': 'padcareone.action_agreements',
    'padcare.address': 'padcareone.action_addresses',
    'padcare.installation': 'padcareone.action_installations',
    'padcare.service.ticket': 'padcareone.action_service_tickets',
    'padcare.field.day': 'padcareone.action_field_days',
    'padcare.field.stop': 'padcareone.action_field_stops',
    'padcare.service.card': 'padcareone.action_service_cards',
    'padcare.waste.bag': 'padcareone.action_waste_bags',
    'padcare.trip.log': 'padcareone.action_trip_logs',
    'padcare.field.beat': 'padcareone.action_field_beats',
    'padcare.field.beat.line': 'padcareone.action_field_beat_lines',
    'padcare.field.technician': 'padcareone.action_field_technicians',
    'padcare.field.vehicle': 'padcareone.action_field_vehicles',
    'res.users': 'padcareone.action_users',
    'res.groups': 'padcareone.action_groups',
    'ir.model.access': 'padcareone.action_acls',
    'ir.rule': 'padcareone.action_rules',
    'ir.sequence': 'padcareone.action_sequences',
  };
})(window.PC);
