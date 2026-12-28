/* PadCareOne ERP — light interaction layer: ripple feedback + login artwork parallax. */
(function () {
  'use strict';
  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var RIPPLE_SELECTOR = '.btn, .pc_demo_chip, .o_menu_btn, .o_app_card, .o_stat_btn, .pc_kpi';

  function ripple(ev) {
    if (reduceMotion || (ev.button !== undefined && ev.button !== 0)) return;
    var target = ev.target && ev.target.closest ? ev.target.closest(RIPPLE_SELECTOR) : null;
    if (!target || target.disabled || target.getAttribute('aria-disabled') === 'true') return;
    var rect = target.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    var size = Math.max(rect.width, rect.height) * 2.1;
    var span = document.createElement('span');
    span.className = 'pc_ripple';
    span.style.width = size + 'px';
    span.style.height = size + 'px';
    span.style.left = (ev.clientX - rect.left) + 'px';
    span.style.top = (ev.clientY - rect.top) + 'px';
    target.appendChild(span);
    var remove = function () { if (span.parentNode) span.parentNode.removeChild(span); };
    span.addEventListener('animationend', remove);
    window.setTimeout(remove, 750);
  }
  document.addEventListener('pointerdown', ripple, { passive: true });

  /* Subtle pointer parallax for the leaf artwork on the login canvas. */
  var loginPage = document.querySelector('.pc_login_page');
  if (loginPage && !reduceMotion) {
    var frame = null, px = 0, py = 0;
    window.addEventListener('pointermove', function (ev) {
      if (ev.pointerType === 'touch') return;
      px = (ev.clientX / Math.max(window.innerWidth, 1)) - 0.5;
      py = (ev.clientY / Math.max(window.innerHeight, 1)) - 0.5;
      if (frame) return;
      frame = window.requestAnimationFrame(function () {
        frame = null;
        loginPage.style.setProperty('--pc-px', px.toFixed(3));
        loginPage.style.setProperty('--pc-py', py.toFixed(3));
      });
    }, { passive: true });
  }
})();
