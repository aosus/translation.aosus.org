/*
 * اتجاه النص: أي فقرة أو عنصر قائمة أو عنوان أو خلية جدول يبدأ بحرف لاتيني يُعرض LTR،
 * وما يبدأ بالعربية يبقى RTL (dir="auto"). يُستثنى من ذلك وسوم البطاقات في المعجم وعناوين المصطلحات وفهرسه.
 */
(function () {
  'use strict';
  var SEL = '.md-typeset p, .md-typeset h1, .md-typeset h2, .md-typeset h3, .md-typeset h4, ' +
    '.md-typeset h5, .md-typeset h6, .md-typeset td, .md-typeset th, .md-typeset dt, .md-typeset dd, ' +
    '.md-typeset summary, .md-typeset figcaption';
  var SKIP = '.gl-terms h2, .gl-toc, .gl-stages, .gl-other, .gl-terms .seealso, .gl-terms .seealso + ul, .gl-search, .gl-def';

  // عدّ الحروف: الاتجاه يُقرَّر بالغالبية لا بأول حرف، وتُهمَل الأرقام والرموز والأسماء داخل <code>
  var AR = /[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]/g, LA = /[A-Za-z]/g;
  function own(el) {
    // نص العنصر دون القوائم والاقتباسات المتداخلة وعناصر الشيفرة
    var c = el.cloneNode(true);
    c.querySelectorAll('ul, ol, blockquote, pre, code, kbd').forEach(function (x) { x.remove(); });
    return c.textContent;
  }
  function score(t) { return [(t.match(AR) || []).length, (t.match(LA) || []).length]; }
  // يعيد 'ltr' أو 'rtl' أو null إن لم توجد حروف (فيرث الاتجاه من الأصل)
  function decide(text, lang) {
    var s = score(text);
    if (!s[0] && !s[1]) return lang ? (/^(en|fr|de|es)/i.test(lang) ? 'ltr' : 'rtl') : null;
    return s[1] > s[0] ? 'ltr' : 'rtl';
  }

  // القوائم الذكية: اتجاه القائمة بغالبية حروف عناصرها كلها (فتبقى النقاط/الأرقام في جهة واحدة)،
  // وكل عنصر يُحاذى من جهة البداية، والقوائم المتداخلة تقرّر لنفسها
  function lists(root) {
    var all = Array.prototype.slice.call((root || document).querySelectorAll('.md-typeset ul, .md-typeset ol'));
    // من الداخل إلى الخارج كي لا يتأثر عدّ القائمة الخارجية بما قررته الداخلية
    all.reverse().forEach(function (ul) {
      if (ul.hasAttribute('data-dir-set') || (ul.closest && ul.closest(SKIP))) return;
      if (ul.hasAttribute('dir') && !ul.hasAttribute('data-dir-auto')) return;   // اتجاه كتبه المحرّر صراحةً
      var items = Array.prototype.filter.call(ul.children, function (x) { return x.tagName === 'LI'; });
      if (!items.length) return;
      var ar = 0, la = 0;
      items.forEach(function (li) { var s = score(own(li)); ar += s[0]; la += s[1]; });
      var d = (ar || la) ? (la > ar ? 'ltr' : 'rtl') : null;
      if (!d) {   // أرقام فقط: يرث من أقرب أصل له اتجاه
        var up = ul.parentElement && ul.parentElement.closest('[dir]');
        d = up ? up.getAttribute('dir') : 'rtl';
        if (d !== 'ltr' && d !== 'rtl') d = 'rtl';
      }
      ul.setAttribute('dir', d);
      ul.setAttribute('data-dir-auto', '');
      ul.setAttribute('data-dir-set', '');
    });
  }

  // الاقتباسات: يُضبط اتجاه الاقتباس صراحةً بالغالبية (أو بـlang إن خلا من الحروف)،
  // فيقع الشريط في جهة البداية الصحيحة؛ وإن كان بداخله فقرات تقرّر كل فقرة لنفسها
  function quotes(root) {
    var all = Array.prototype.slice.call((root || document).querySelectorAll('.md-typeset blockquote'));
    all.reverse().forEach(function (bq) {
      if (bq.hasAttribute('data-dir-set') || (bq.closest && bq.closest(SKIP))) return;
      if (bq.hasAttribute('dir') && !bq.hasAttribute('data-dir-auto')) return;
      var d = decide(own(bq), bq.getAttribute('lang'));
      if (!d) { var up = bq.parentElement && bq.parentElement.closest('[dir]'); d = up ? up.getAttribute('dir') : 'rtl'; }
      if (d !== 'ltr' && d !== 'rtl') d = 'rtl';
      bq.setAttribute('dir', d);
      bq.setAttribute('data-dir-auto', '');
      bq.setAttribute('data-dir-set', '');
    });
  }

  function apply(root) {
    lists(root);
    quotes(root);
    (root || document).querySelectorAll(SEL).forEach(function (el) {
      if (el.hasAttribute('dir') || (el.closest && el.closest(SKIP))) return;
      if (el.closest && el.closest('blockquote[dir]') && el.tagName !== 'P') return;
      el.setAttribute('dir', 'auto');
    });
  }
  var pending = false;
  function schedule() {
    if (pending) return;
    pending = true;
    requestAnimationFrame(function () { pending = false; apply(); });
  }
  function start() {
    apply();
    // التنقّل الفوري يستبدل المحتوى دون إعادة تحميل
    new MutationObserver(schedule).observe(document.body, { childList: true, subtree: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
