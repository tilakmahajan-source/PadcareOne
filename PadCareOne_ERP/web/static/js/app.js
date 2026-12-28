/* PadCareOne ERP — application bootstrap: session fetch, shell boot, first route. */
(function (PC) {
  'use strict';

  function fatal(err) {
    var el = document.getElementById('pc_app');
    if (!el) return;
    var msg = PC.escape((err && (err.message || (err.data && err.data.message) || PC.errText(err))) || String(err)).replace(/\n/g, '<br>');
    el.innerHTML = '<div style="max-width:580px;margin:64px auto;padding:24px;border:1px solid #f0e2d2;border-radius:20px;background:#fffdf9;box-shadow:0 18px 40px -24px rgba(86,58,32,.35)">' +
      '<h2 style="margin:0 0 8px;font-size:20px;font-weight:800;color:#0b6658">PadCareOne ERP could not start</h2>' +
      '<div style="background:#fdeeee;color:#8f1e26;border:1px solid #f0c6cb;border-radius:12px;padding:10px 12px;margin:12px 0;font-size:13.5px;line-height:1.55">' + msg + '</div>' +
      '<div style="display:flex;gap:8px;flex-wrap:wrap">' +
      '<button type="button" onclick="location.reload()" class="btn btn-primary">↻ Retry</button>' +
      '<a class="btn btn-secondary" href="/web/login">Go to login</a></div></div>';
  }

  async function start() {
    if (location.protocol === 'file:') {
      fatal({ message: 'This page must be opened through the PadCareOne ERP server. Start the server with "Start PadCareOne ERP.bat" and open http://127.0.0.1:8069/ in your browser.' });
      return;
    }
    var info;
    try {
      info = await PC.rawRpc('/web/session/get_session_info', {});
    } catch (e) {
      if (PC._handleAuthError(e, e && e.status)) return;
      fatal(e);
      return;
    }
    if (!info || !info.uid) { location.href = '/web/login'; return; }
    PC.session = info;
    try {
      PC.Client.boot();
      await PC.Client.route();
    } catch (e) {
      console.error('PadCareOne boot error', e);
      fatal(e);
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})(window.PC);
