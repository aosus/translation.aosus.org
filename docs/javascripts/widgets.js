/* ودجات المعجم المشتركة بين صفحات المعجم (glossary.js) ومحرِّر المعجم (glossary/editor): تُحمَّل قبل ما يستعملها. */
(function (g) {
  'use strict';
  // حقل بحث (.gl-field): يُنشئ زر المسح .gl-clear إن لم يوجد، ويُظهره ما دام في الحقل نص.
  // المسح يفرّغ الحقل ثم ينفّذ onClear إن وُجد وإلا يُطلق حدث input، ويعيد التركيز إلى الحقل. يعيد الزر.
  function clearable(input, onClear) {
    var btn = input.parentNode.querySelector('.gl-clear');
    if (!btn) {
      btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'gl-clear';
      btn.setAttribute('aria-label', '\u0627\u0645\u0633\u062D \u0627\u0644\u0628\u062D\u062B');
      btn.textContent = '\u00D7';
      input.parentNode.appendChild(btn);
    }
    var sync = function () { btn.hidden = !input.value; };
    sync();
    input.addEventListener('input', sync);
    btn.addEventListener('click', function () {
      input.value = '';
      sync();
      if (onClear) onClear(); else input.dispatchEvent(new Event('input'));
      input.focus();
    });
    return btn;
  }
  g.GlWidgets = { clearable: clearable };
})(window);
