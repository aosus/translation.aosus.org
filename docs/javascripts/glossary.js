/*
 * بحث «المعجم» — يعمل داخل صفحات المعجم فقط، ولا علاقة له ببحث الموقع العام
 * (صفحات المعجم مستثناة من فهرس بحث الموقع في ترويستها: search.exclude).
 */
(function () {
  'use strict';

  var STAGE_NAMES = {
    agreed: 'متفق عليه', candidate: 'مرشح', experimental: 'تجريبي', unstaged: 'مؤجل'
  };
  var STAGE_PATHS = {
    agreed: '', candidate: 'candidate/', experimental: 'experimental/', unstaged: 'unstaged/'
  };

  // توحيد النص: إزالة التشكيل والتطويل وتوحيد الألف والياء والتاء المربوطة وعلامات الترقيم
  function norm(t, options) {
    options = options || {};
    var value = String(t || '');
    if (!options.caseSensitive) value = value.toLowerCase();
    if (options.diacritics !== false) value = value.replace(/[\u0640\u064B-\u065F\u0670]/g, '');
    value = value.replace(/[\u200c\u200d\u202a-\u202e]/g, '');
    if (options.hamza !== false) value = value.replace(/[\u0623\u0625\u0622\u0671]/g, '\u0627');
    return value.replace(/\u0649/g, '\u064A').replace(/\u0629/g, '\u0647')
      .replace(/[-\u2013_\s,\u060C.:;\u061B(){}\[\]\u00AB\u00BB\u2E26-\u2E29\u2997\u2998"\u201C\u201D]+/g, ' ').trim();
  }
  // الجمع بالصيغ الست: nplurals=6; plural= n==0 ? 0 : n==1 ? 1 : n==2 ? 2 : n%100>=3 && n%100<=10 ? 3 : n%100>=11 && n%100<=99 ? 4 : 5;
  function plural(n, forms) {
    var i = n == 0 ? 0 : n == 1 ? 1 : n == 2 ? 2 : n % 100 >= 3 && n % 100 <= 10 ? 3 : n % 100 >= 11 && n % 100 <= 99 ? 4 : 5;
    return forms[i].replace('%n', arNum(n));
  }
  // الأرقام العربية المشرقية (٠١٢٣٤٥٦٧٨٩)
  function arNum(n) {
    return String(n).replace(/[0-9]/g, function (d) { return String.fromCharCode(0x0660 + +d); });
  }
  // الصيغة 0 فارغة عمدًا: لا نتائج ← تظهر رسالة «لا توجد مصطلحات مطابقة» بدلها
  var FOUND = [
    '',
    'وُجِد مصطلح واحد في هذه المرحلة.',
    'وُجِد مصطلحان في هذه المرحلة.',
    'وُجِدت %n مصطلحات في هذه المرحلة.',
    'وُجِد %n مصطلحًا في هذه المرحلة.',
    'وُجِد %n مصطلح في هذه المرحلة.'
  ];
  function matches(hay, tokens) {
    for (var i = 0; i < tokens.length; i++) if (hay.indexOf(tokens[i]) === -1) return false;
    return true;
  }

  // تحويل النص إلى صيغة البحث مع الاحتفاظ بمواضع المحارف الأصلية لتمييز المطابقات دون تغيير النص.
  function mappedText(value, options) {
    var out = '', starts = [], ends = '', offset = 0;
    Array.from(String(value || '')).forEach(function (ch) {
      var start = offset; offset += ch.length;
      var part = norm(ch, options);
      if (!part && /[-\s,\u060C.:;\u061B(){}\[\]]/.test(ch)) part = ' ';
      for (var i = 0; i < part.length; i++) { out += part[i]; starts.push(start); ends += String(offset) + ','; }
    });
    return { text: out, starts: starts, ends: ends.split(',').filter(Boolean).map(Number) };
  }
  function clearMarks(root) {
    root.querySelectorAll('mark.gl-match').forEach(function (mark) {
      mark.replaceWith(document.createTextNode(mark.textContent));
    });
    root.normalize();
  }
  function highlightTextNode(node, tokens, options) {
    var raw = node.nodeValue;
    if (!raw || !tokens.length) return;
    var mapped = mappedText(raw, options), ranges = [];
    tokens.forEach(function (token) {
      var at = 0;
      while ((at = mapped.text.indexOf(token, at)) !== -1) {
        var endAt = at + token.length - 1;
        if (mapped.starts[at] !== undefined && mapped.ends[endAt] !== undefined)
          ranges.push([mapped.starts[at], mapped.ends[endAt]]);
        at += Math.max(1, token.length);
      }
    });
    if (!ranges.length) return;
    ranges.sort(function (a, b) { return a[0] - b[0] || a[1] - b[1]; });
    var merged = [];
    ranges.forEach(function (r) {
      var last = merged[merged.length - 1];
      if (last && r[0] <= last[1]) last[1] = Math.max(last[1], r[1]); else merged.push(r.slice());
    });
    var frag = document.createDocumentFragment(), pos = 0;
    merged.forEach(function (r) {
      if (r[0] > pos) frag.appendChild(document.createTextNode(raw.slice(pos, r[0])));
      var mark = document.createElement('mark'); mark.className = 'gl-match';
      mark.textContent = raw.slice(r[0], r[1]); frag.appendChild(mark); pos = r[1];
    });
    if (pos < raw.length) frag.appendChild(document.createTextNode(raw.slice(pos)));
    node.parentNode.replaceChild(frag, node);
  }
  function highlight(root, tokens, options, includeBody) {
    clearMarks(root);
    if (!tokens.length) return;
    var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: function (node) {
        var parent = node.parentElement;
        if (!parent || parent.closest('mark, script, style, .gl-tag, .gl-status')) return NodeFilter.FILTER_REJECT;
        if (!includeBody && !parent.closest('h2, .gl-toc a')) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      }
    });
    var nodes = [], current;
    while ((current = walker.nextNode())) nodes.push(current);
    nodes.forEach(function (node) { highlightTextNode(node, tokens, options); });
  }

  var activeMark = null;
  // حالة واجهة المعجم مشتركة بين صفحات المراحل أثناء التنقّل الفوري.
  var uiState = window.__glUiState || (window.__glUiState = {});
  function saveUiState(root) {
    if (!root) return;
    var input = root.querySelector('#gl-q');
    uiState.q = input ? input.value : (uiState.q || '');
    ['gl-body', 'gl-other-stage', 'gl-hamza', 'gl-diacritics', 'gl-case-sensitive', 'gl-pin'].forEach(function (id) {
      var el = root.querySelector('#' + id);
      if (el) uiState[id] = !!el.checked;
    });
    try { sessionStorage.setItem('gl-ui-state', JSON.stringify(uiState)); } catch (e) { /* لا يهم */ }
  }
  function restoreUiState() {
    try { Object.assign(uiState, JSON.parse(sessionStorage.getItem('gl-ui-state') || '{}')); } catch (e) { /* لا يهم */ }
  }
  restoreUiState();

  // الاحتفاظ بموضع التمرير عند التبديل بين المراحل: التنقّل الفوري يعيد الصفحة إلى أعلاها،
  // فنسجّل الموضع قبل النقر ونعيده بعد استبدال المحتوى (ويتوقف فور أن يحرّك المستخدم الصفحة بنفسه).
  var pendingScrollY = null, keepScrollY = null;
  ['wheel', 'touchstart', 'keydown', 'mousedown'].forEach(function (ev) {
    window.addEventListener(ev, function () { keepScrollY = null; }, { passive: true, capture: true });
  });
  function holdScroll(y) {
    keepScrollY = y;
    var apply = function () { if (keepScrollY !== null && Math.abs(window.scrollY - keepScrollY) > 1) window.scrollTo(0, keepScrollY); };
    apply();
    if (window.requestAnimationFrame) requestAnimationFrame(apply);
    [30, 80, 160, 300, 500].forEach(function (ms) { setTimeout(apply, ms); });
    setTimeout(function () { if (keepScrollY === y) keepScrollY = null; }, 700);
  }

  // الانتقال إلى مصطلح محدَّد بالرابط (#مصطلح) تُفسده أحيانًا حزمة القالب نفسها: فهي تستدعي scrollTo(0, 0)
  // بعد أجزاء من الثانية من تحميل الصفحة (سباق بين السكربتين، يظهر في نحو ٤٠٪ من الفتحات الباردة).
  // لذا نعيد الانتقال إلى المصطلح بضع مرات في أول ثانيتين، ونتوقف فور أن يحرّك المستخدم الصفحة بنفسه.
  var userMoved = false;
  ['wheel', 'touchstart', 'keydown', 'mousedown'].forEach(function (ev) {
    window.addEventListener(ev, function () { userMoved = true; }, { passive: true, capture: true });
  });
  function holdTarget(id) {
    userMoved = false;
    var apply = function () {
      if (userMoved) return;
      var el = document.getElementById(id);
      if (!el || !el.scrollIntoView) return;
      var art = el.closest ? el.closest('article') : null;
      if (art && art.classList.contains('hidden')) return;
      var top = el.getBoundingClientRect().top;
      var want = parseFloat(getComputedStyle(el).scrollMarginTop) || 0;
      if (Math.abs(top - want) > 2) el.scrollIntoView();
    };
    apply();
    if (window.requestAnimationFrame) requestAnimationFrame(apply);
    [30, 60, 120, 250, 500, 900, 1500].forEach(function (ms) { setTimeout(apply, ms); });
    window.addEventListener('load', function () { setTimeout(apply, 0); }, { once: true });
  }

  function init() {
    var root = document.querySelector('.glossary[data-stage]');
    if (!root || root.dataset.glInit) return;
    root.dataset.glInit = '1';

    var stage = root.dataset.stage;
    var input = root.querySelector('#gl-q');
    var bodyOpt = root.querySelector('#gl-body');
    var otherOpt = root.querySelector('#gl-other-stage');
    var hamzaOpt = root.querySelector('#gl-hamza');
    var diacriticsOpt = root.querySelector('#gl-diacritics');
    var caseSensitiveOpt = root.querySelector('#gl-case-sensitive');
    var status = root.querySelector('.gl-status');
    var other = root.querySelector('.gl-other');
    var empty = root.querySelector('.gl-empty');
    // استعادة حالة البحث وخياراته عند الانتقال إلى مرحلة أخرى.
    if (typeof uiState.q === 'string') input.value = uiState.q;
    ['gl-body', 'gl-other-stage', 'gl-hamza', 'gl-diacritics', 'gl-case-sensitive', 'gl-pin'].forEach(function (id) {
      var el = root.querySelector('#' + id);
      if (el && typeof uiState[id] === 'boolean') el.checked = uiState[id];
    });
    root.classList.add('gl-stage-enter');
    if (pendingScrollY !== null) {
      var y = pendingScrollY; pendingScrollY = null;
      if (y === 'top') {
        // كان شريط المراحل مثبَّتًا أعلى الصفحة: نعرض مصطلحات المرحلة الجديدة من بدايتها (تحت شريطي المراحل والبحث)
        var bar = root.querySelector('.gl-search'), anchor = root.querySelector('.gl-status') || root.querySelector('.gl-toc');
        if (bar && anchor) {
          var stickyH = (parseFloat(getComputedStyle(bar).top) || 0) + bar.offsetHeight;
          y = Math.max(0, anchor.getBoundingClientRect().top + window.scrollY - stickyH - 8);
        } else y = 0;
      }
      holdScroll(y);
    }
    var clear = document.createElement('button');
    clear.type = 'button';
    clear.className = 'gl-clear';
    clear.setAttribute('aria-label', 'مسح البحث');
    clear.textContent = '\u00D7';
    clear.hidden = true;
    input.parentNode.appendChild(clear);
    clear.addEventListener('click', function () { input.value = ''; run(true); input.focus(); });

    // تثبيت شريط التنقل (شريط المراحل): مفعّل مبدئيًا، ويُحفظ اختيار المستخدم في المتصفح.
    // الحالة تُحمل على <html> (data-gl-pin="off") فتبقى عبر التنقّل الفوري بين الصفحات.
    var pinOpt = root.querySelector('#gl-pin');
    if (pinOpt) {
      var pinOn = typeof uiState['gl-pin'] === 'boolean' ? uiState['gl-pin'] : true;
      try { if (typeof uiState['gl-pin'] !== 'boolean') pinOn = localStorage.getItem('gl-pin') !== 'off'; } catch (e) { /* لا يهم */ }
      var applyPin = function (on) {
        if (on) document.documentElement.removeAttribute('data-gl-pin');
        else document.documentElement.setAttribute('data-gl-pin', 'off');
      };
      pinOpt.checked = pinOn;
      applyPin(pinOn);
      pinOpt.addEventListener('change', function () {
        applyPin(pinOpt.checked);
        saveUiState(root);
        try { localStorage.setItem('gl-pin', pinOpt.checked ? 'on' : 'off'); } catch (e) { /* لا يهم */ }
      });
    }

    // إعدادات تطبيع البحث: تحفظ محليًا، وتبقى مستقلة عن خيارات العرض الأخرى.
    [[hamzaOpt, 'gl-hamza', true], [diacriticsOpt, 'gl-diacritics', true], [caseSensitiveOpt, 'gl-case-sensitive', false]].forEach(function (item) {
      var control = item[0]; if (!control) return;
      var enabled = item[2];
      try { enabled = localStorage.getItem(item[1]) !== 'off'; } catch (e) { /* لا يهم */ }
      control.checked = enabled;
      control.addEventListener('change', function () {
        try { localStorage.setItem(item[1], control.checked ? 'on' : 'off'); } catch (e) { /* لا يهم */ }
        saveUiState(root);
        run(true);
      });
    });

    var chips = Array.prototype.slice.call(root.querySelectorAll('.gl-toc a'));
    var heads = Array.prototype.slice.call(root.querySelectorAll('.gl-toc h3'));
    var articles = Array.prototype.slice.call(root.querySelectorAll('.gl-terms article'));

    // فهرس هذه المرحلة من الصفحة نفسها
    var local = chips.map(function (a) {
      // التنقّل الفوري يحوّل href إلى رابط مطلق، فنقرأ المعرّف من a.hash لا بقصّ النص
      var id = ''; try { id = decodeURIComponent((a.hash || '').slice(1)); } catch (e) { id = (a.hash || '').slice(1); }
      var art = root.querySelector('.gl-terms .anch[id="' + id.replace(/"/g, '\\"') + '"]');
      art = art ? art.closest('article') : null;
      return { chip: a, art: art, headRaw: a.textContent + ' ' + (a.dataset.spell || '') + ' ' + (a.getAttribute('title') || ''),
        bodyRaw: art ? art.textContent : '' };
    });

    var remote = null, remoteLoading = false;
    function loadRemote(cb) {
      if (remote) return cb();
      if (remoteLoading) return;
      remoteLoading = true;
      fetch(new URL(root.dataset.index, location.href))
        .then(function (r) { return r.json(); })
        .then(function (list) {
          remote = list.filter(function (e) { return e.s !== stage; });
          cb();
        })
        .catch(function () { remote = []; remoteLoading = false; });
    }

    function link(e) {
      var prefix = stage === 'agreed' ? '' : '../';
      return prefix + STAGE_PATHS[e.s] + '#' + e.id;
    }

    function run(fromUser) {
      var y0 = window.scrollY;  // موضع التمرير قبل تغيّر طول الصفحة بالتصفية
      saveUiState(root);
      var q = input.value;
      // اتجاه الحقل: يمينيّ وهو فارغ (للنص النائب)، ثم يتبع لغة ما يُكتب
      input.dir = q ? 'auto' : 'rtl';
      clear.hidden = !q;
      var options = { hamza: !hamzaOpt || hamzaOpt.checked, diacritics: !diacriticsOpt || diacriticsOpt.checked, caseSensitive: !!(caseSensitiveOpt && caseSensitiveOpt.checked) };
      var tokens = norm(q, options).split(' ').filter(Boolean);
      var useBody = bodyOpt && bodyOpt.checked;
      local.forEach(function (it) {
        it.head = norm(it.headRaw, options);
        it.full = it.head + ' ' + norm(it.bodyRaw, options);
      });
      var showOtherStages = !otherOpt || otherOpt.checked;
      // بدء البحث ينهي تمييز البطاقة المستهدفة، فلا تعود مميَّزةً وهي مخفية ثم تظهر عند مسح البحث
      if (fromUser === true) root.querySelectorAll('.gl-terms article.gl-target').forEach(function (a) { a.classList.remove('gl-target'); });
      var shown = 0;

      // تحديث روابط المراحل لتحمل نص البحث
      root.parentNode.querySelectorAll('.gl-stages a[data-gl-stage]').forEach(function (a) {
        var base = a.getAttribute('href').split('?')[0];
        a.setAttribute('href', tokens.length ? base + '?q=' + encodeURIComponent(q.trim()) : base);
      });
      try {
        var u = new URL(location.href);
        if (tokens.length) u.searchParams.set('q', q.trim()); else u.searchParams.delete('q');
        if (fromUser === true && u.hash) u.hash = '';  // البحث الجديد يلغي تحديد المصطلح بالرابط
        history.replaceState(history.state, '', u);
      } catch (e) { /* لا يهم */ }

      local.forEach(function (it) {
        var ok = !tokens.length || matches(useBody ? it.full : it.head, tokens);
        it.chip.classList.toggle('hidden', !ok);
        if (it.art) it.art.classList.toggle('hidden', !ok);
        if (ok) shown++;
      });
      // إخفاء عناوين مجموعات الحروف الفارغة
      heads.forEach(function (h) {
        var n = h.nextElementSibling, any = !tokens.length;
        while (n && n.tagName === 'A') { if (!n.classList.contains('hidden')) any = true; n = n.nextElementSibling; }
        h.classList.toggle('hidden', !any);
      });

      // إن كان المستخدم نازلًا في الصفحة فنبقي شريط البحث مكانه ونُظهر أول النتائج تحته (دون القفز لأعلى الصفحة).
      // وإن قلّت النتائج (مصطلح واحد مثلًا) فقصرت الصفحة عن موضع التمرير، فنُبقي في المحتوى ارتفاعًا كافيًا
      // كي لا يضطر المتصفح إلى إنزال المدخلة وكل ما فوقها.
      if (fromUser === true) {
        var bar = root.querySelector('.gl-search'), anchor = status;
        root.style.minHeight = '';  // الارتفاع الطبيعي للمحتوى بعد التصفية
        var docH = document.documentElement.scrollHeight;
        var stickyBottom = (parseFloat(getComputedStyle(bar).top) || 0) + bar.offsetHeight;
        var anchorTop = anchor.getBoundingClientRect().top + window.scrollY;
        var wantY = Math.max(0, Math.min(y0, anchorTop - stickyBottom - 8));
        var need = wantY + window.innerHeight;
        if (need > docH) root.style.minHeight = (root.offsetHeight + (need - docH)) + 'px';
        if (Math.abs(window.scrollY - wantY) > 1) window.scrollTo(0, wantY);
      } else {
        root.style.minHeight = '';
      }

      highlight(root.querySelector('.gl-terms'), tokens, options, !!useBody);
      highlight(root.querySelector('.gl-toc'), tokens, options, false);
      empty.hidden = !(tokens.length && shown === 0);
      status.textContent = tokens.length
        ? plural(shown, FOUND)
        : '';

      // نتائج من المراحل الأخرى
      if (!tokens.length || !showOtherStages) { other.hidden = true; return; }
      loadRemote(function () {
        if (norm(input.value, options) !== tokens.join(' ')) return;  // تغيّر النص أثناء التحميل
        var hits = remote.filter(function (e) {
          var head = norm(e.t + ' ' + e.k + ' ' + e.a, options);
          var full = head + ' ' + norm(e.b, options);
          return matches(useBody ? full : head, tokens);
        }).slice(0, 12);
        other.textContent = '';
        if (!hits.length) { other.hidden = true; return; }
        var strong = document.createElement('strong');
        strong.textContent = 'نتائج في مراحل أخرى من المعجم:';
        other.appendChild(strong);
        hits.forEach(function (e) {
          var a = document.createElement('a');
          a.href = link(e);
          var term = document.createElement('bdi');
          term.dir = 'ltr';
          term.textContent = e.t;
          a.appendChild(term);
          highlightTextNode(term.firstChild, tokens, options);
          var tag = document.createElement('span');
          tag.className = 'gl-tag';
          tag.textContent = STAGE_NAMES[e.s];
          a.appendChild(tag);
          other.appendChild(a);
        });
        other.hidden = false;
      });
    }

    function markTarget() {
      articles = Array.prototype.slice.call(root.querySelectorAll('.gl-terms article'));
      articles.forEach(function (a) { a.classList.remove('gl-target'); });
      var id = '';
      try { id = decodeURIComponent(location.hash.slice(1)); } catch (e) { return; }
      var el = id ? document.getElementById(id) : null;
      var art = el && el.closest ? el.closest('.gl-terms article') : null;
      // رابط (#مصطلح) إلى بطاقة تُخفيها تصفية البحث الحالية: نلغي البحث لتظهر البطاقة ثم ننتقل إليها،
      // وإلا بقي الرابط بلا أثر ظاهر. (البحث وتحديد المصطلح بالرابط أمران منفصلان، كما عند تحميل الصفحة.)
      if (art && art.classList.contains('hidden') && input.value) {
        input.value = ''; uiState.q = '';
        run(false);
        if (typeof el.scrollIntoView === 'function') { el.scrollIntoView(); holdTarget(id); }
      }
      if (art) art.classList.add('gl-target');
    }
    if (activeMark) window.removeEventListener('hashchange', activeMark);
    activeMark = markTarget;
    window.addEventListener('hashchange', markTarget);
    window.addEventListener('popstate', function () { setTimeout(markTarget, 0); });
    window.__glMark = markTarget;

    // عند التركيز على مدخلة البحث نمرّر الصفحة حتى يلتصق شريط البحث بموضعه أسفل الترويسة فيكون أول عنصر ظاهر.
    var lastAlign = 0;
    function alignSearch() {
      var bar = root.querySelector('.gl-search');
      if (!bar) return;
      var stick = parseFloat(getComputedStyle(bar).top) || 0;
      var d = bar.getBoundingClientRect().top - stick;
      if (d <= 1) return;
      var calm = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
      window.scrollBy({ top: d, left: 0, behavior: calm ? 'auto' : 'smooth' });
      lastAlign = Date.now();
    }
    input.addEventListener('focus', function () { alignSearch(); setTimeout(alignSearch, 450); });  // الثانية بعد ظهور لوحة المفاتيح
    // النقر يسبقه التركيز مباشرة: لا نعيد الحركة وهي جارية
    input.addEventListener('click', function () { if (Date.now() - lastAlign > 500) alignSearch(); });

    var timer;
    input.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(function () { run(true); }, 80); });
    if (bodyOpt) bodyOpt.addEventListener('change', function () { run(true); });
    if (otherOpt) otherOpt.addEventListener('change', function () { run(true); });
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && input.value) { input.value = ''; run(true); }
    });

    var m = /[?&]q=([^&]*)/.exec(location.search);
    if (m) {
      try { input.value = decodeURIComponent(m[1].replace(/\+/g, ' ')); } catch (e) { /* لا يهم */ }
    }
    // البحث وتحديد مصطلح بالرابط (#المصطلح) أمران منفصلان: إن حدّد الرابط مصطلحًا فلا يُطبَّق عليه نص بحث سابق
    // (من الرابط ?q= أو من حالة المرحلة السابقة)، فتبقى بطاقته ظاهرة ولا تُخفيها التصفية.
    if (location.hash) {
      var hid = '';
      try { hid = decodeURIComponent(location.hash.slice(1)); } catch (e) { /* لا يهم */ }
      var hel = hid ? document.getElementById(hid) : null;
      if (hel && hel.closest && hel.closest('.gl-terms article')) { input.value = ''; uiState.q = ''; }
    }
    run();
    // الانتقال إلى المصطلح بعد إظهار الصفحة كاملة (قد تُخفى بطاقته بالتصفية)
    if (location.hash) {
      var tid = '';
      try { tid = decodeURIComponent(location.hash.slice(1)); } catch (e) { tid = location.hash.slice(1); }
      var t = tid ? document.getElementById(tid) : null;
      if (t && typeof t.scrollIntoView === 'function') { t.scrollIntoView(); holdTarget(tid); }
    }
    markTarget();
  }

  // حفظ الحالة قبل أن يبدأ محرك التنقّل الفوري باستبدال محتوى المرحلة.
  document.addEventListener('click', function (e) {
    var a = e.target && e.target.closest ? e.target.closest('.gl-stages a[data-gl-stage]') : null;
    if (a) {
      saveUiState(document.querySelector('.glossary[data-stage]'));
      // هل شريط المراحل ملتصق أعلى الصفحة الآن؟ (مثبَّت، وقد نزل المستخدم حتى التصق)
      var seg = a.closest('.gl-stages'), stuck = false;
      if (seg && document.documentElement.getAttribute('data-gl-pin') !== 'off') {
        stuck = window.scrollY > 0 && seg.getBoundingClientRect().top <= (parseFloat(getComputedStyle(seg).top) || 0) + 2;
      }
      pendingScrollY = stuck ? 'top' : window.scrollY;
    }
  }, true);

  // يزول تمييز البطاقة المستهدفة عند النقر على أي شيء خارجها (روابط الانتقال تعيد التمييز بنفسها)
  document.addEventListener('click', function (e) {
    var t = e.target;
    if (!t || !t.closest) return;
    // أي رابط إلى مصطلح (الفهرس، «انظر أيضًا»، روابط الشروح) ينقل التمييز إلى بطاقته؛ التنقّل الفوري لا يطلق hashchange دائمًا
    if (t.closest('a[href*="#"]')) { setTimeout(function () { if (window.__glMark) window.__glMark(); }, 50); return; }
    var cur = document.querySelector('.gl-terms article.gl-target');
    if (cur && !cur.contains(t)) cur.classList.remove('gl-target');
  });

  // إن ضاق الشريط وخرج الزر النشط من إطاره (الكبسولة تُمرَّر أفقيًا) فنوسّطه
  function centerStage() {
    var seg = document.querySelector('.gl-seg');
    var cur = seg && seg.querySelector('a[aria-current="page"]');
    if (!cur || seg.dataset.centered) return;  // مرة واحدة لكل شريط، كي لا نقاطع تمرير المستخدم
    seg.dataset.centered = '1';
    if (seg.scrollWidth <= seg.clientWidth) return;
    var s = seg.getBoundingClientRect(), c = cur.getBoundingClientRect();
    seg.scrollLeft += (c.left + c.width / 2) - (s.left + s.width / 2);
  }

  function start() {
    init();
    centerStage();
    // التنقّل الفوري يستبدل محتوى الصفحة دون إعادة تحميل؛ نراقب ظهور صفحة معجم جديدة (init لا تعمل مرتين على العنصر نفسه)
    new MutationObserver(function () {
      var r = document.querySelector('.glossary[data-stage]');
      if (r && !r.dataset.glInit) init();
      centerStage();
    }).observe(document.body, { childList: true, subtree: true });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', start);
  } else {
    start();
  }
})();
