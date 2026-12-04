#!/usr/bin/env python3
"""
يبني صفحات «المعجم» من ملفات المصطلحات في مجلد glossary/ .

    python scripts/build_glossary.py          # يبني الصفحات
    python scripts/build_glossary.py --check  # يتحقق من الملفات فقط

المصدر (تحرّره أنت):            glossary/{agreed,candidate,experimental,unstaged}/<مصطلح>
                                 glossary/notes.ysm   (صفحة الموارد)
الناتج (لا تعدّله يدويًا):      docs/glossary/*.md  و search-index.json  و ysmu.tsv

لإضافة مصطلح بسهولة: python scripts/new_term.py   (انظر glossary/README.md)
الصيغة والبيانات الأصلية من معجم يسمو (CC0): https://github.com/noureddin/ysmu
"""
import html as htmllib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ysmark import YsmarkError, parse_entry, text_to_html  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "glossary"
OUT = ROOT / "docs" / "glossary"
UPSTREAM_SITE = "https://www.noureddin.dev/ysmu/"
UPSTREAM_REPO = "https://github.com/noureddin/ysmu"

# المفتاح، مجلد المصدر، ملف الناتج، الرابط النسبي، العنوان القصير، عنوان الصفحة، الوصف
STAGES = [
    ("agreed", "agreed", "index.md", "", "المتفق عليها",
     "معجم يسمو للمصطلحات التقنية الحديثة",
     "معجم عربي للمصطلحات التقنية الحديثة، يشرح سبب اختيار كل لفظ عربي ويعرض أمثلة على استعماله، "
     "واختياراته من غرفة الترجمة في مجتمع أسس."),
    ("candidate", "candidate", "candidate.md", "candidate/", "المرشحة للاتفاق",
     "المصطلحات المرشحة للاتفاق",
     "مصطلحات في مرحلة التصويت أو في آخر مراحل النقاش، وتصير غالبًا «متفقًا عليها» بعد أيام."),
    ("experimental", "experimental", "experimental.md", "experimental/", "التجريبية",
     "المصطلحات التجريبية",
     "مصطلحات لم يتفق عليها المجتمع بعد، وقد يكون نقاشها في بدايته أو رُشّحت ثم لم يُتفق عليها."),
    ("unstaged", "unstaged", "unstaged.md", "unstaged/", "المؤجلة",
     "المصطلحات المؤجلة",
     "مصطلحات لن يبدأ النقاش فيها قريبًا، أُبعدت قليلًا للتركيز على غيرها."),
]
NOTES = ("notes", "notes.md", "notes/", "الموارد", "موارد وإرشادات",
         "مراجع ومعاجم وإرشادات ومعايير يعتمد عليها المعجم.")
LMMA = "<a href=\"https://www.m-a-arabia.com/site/29268.html\">ل\u200dمّا</a>"
ALERTS = {
    "candidate": f"هذه المصطلحات مرشحة للاتفاق، فهي في مرحلة التصويت أو آخر مراحل النقاش، وغالبًا ما يُتفق عليها بعد أيام؛ لكنها {LMMA} يُتفق عليها بعد.",
    "experimental": f"هذه المصطلحات تجريبية؛ لم يتفق عليها المجتمع بعد، وقد يكون نقاشها في بدايته أو رُشّحت ثم لم يُتفق عليها؛ فهي {LMMA} يُجمع عليها المجتمع.",
    "unstaged": f"هذه المصطلحات مؤجلة؛ لن يبدأ النقاش فيها قريبًا، إذ أُبعدت قليلًا للتركيز على غيرها، وهي {LMMA} تُناقش في المجتمع.",
}
# (لم تعد التسميات المختصرة تُستعمل: في الهاتف يلتف شريط المراحل إلى سطرين بتسمياته الكاملة)
SHORT = {"agreed": "المتفقة", "candidate": "المرشحة", "experimental": "التجريبية", "unstaged": "المؤجلة", "notes": "الموارد"}
STAGE_URL = {s[0]: s[3] for s in STAGES}
STAGE_URL["notes"] = NOTES[2]
# ملاحظة: Zensical يحوّل كل رابط نسبي في الصفحة بالنسبة لمسار ملف الـ Markdown المصدر (لا لرابط الصفحة الناتجة)،
# لذلك نكتب الروابط بين صفحات المعجم بأسماء الملفات المصدر (كلها في docs/glossary/) فيحوّلها هو إلى الروابط الصحيحة.
STAGE_FILE = {s[0]: s[2] for s in STAGES}
STAGE_FILE["notes"] = NOTES[1]

warnings = []

_INDIC = str.maketrans("0123456789", "\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669")


def ar_num(n) -> str:
    """الأرقام العربية المشرقية (٠١٢٣٤٥٦٧٨٩) لأرقام الواجهة."""
    return str(n).translate(_INDIC)


def rel(frm: str, to: str) -> str:
    return STAGE_FILE[to]


# ───────────────────────── تحميل المصطلحات ─────────────────────────

def load_terms():
    terms = {}
    for key, folder, *_ in STAGES:
        d = SRC / folder
        for f in sorted(p for p in d.iterdir() if p.is_file() and not p.name.startswith(".")):
            name = f.name
            if " " in name:
                raise YsmarkError(f"اسم الملف '{folder}/{name}' فيه مسافة؛ استعمل الشرطة السفلية (_)")
            parts = name.split(",")
            t, alt, short = (parts + ["", ""])[:3]
            title = t + (", " + alt if alt else "") + (" (" + short + ")" if short else "")
            title = title.replace("_", " ")
            title = re.sub(r"-(?![^\W\d_])", "\u2013", title)  # للسوابق: pre- ← pre–
            names = [x for x in (t, alt, short) if x]
            allterms = []
            for x in names:
                for y in (x, x.lower()):
                    if y not in allterms:
                        allterms.append(y)
            if t in terms:
                raise YsmarkError(f"المصطلح '{t}' موجود في أكثر من ملف: {terms[t]['file']} و {folder}/{name}")
            body, summary = parse_entry(f.read_text(encoding="utf-8"), f"{folder}/{name}")
            terms[t] = dict(id=t, stage=key, file=f"{folder}/{name}", title=title, names=names,
                            allterms=allterms, html=body, summary=summary)
    links = {}
    for t, v in terms.items():
        for a in v["allterms"]:
            links[a] = t
    for v in terms.values():
        h = re.sub(r"<<title_of:([^<>]+)>>",
                   lambda m: terms[links[m[1]]]["title"] if m[1] in links else m[1], v["html"])
        spellings = []
        m = re.search(r"<p>####<br>\n(.*?)</p>", h, re.S)
        if m:
            spellings = [x for x in m[1].split("<br>\n") if x]
            h = re.sub(r"\s*<p>####<br>.*?</p>\s*", "", h, count=1, flags=re.S)
        v["spellings"] = spellings
        anchors = "".join(f'<span class="anch" id="{a}">' for a in v["allterms"])
        closers = "</span>" * len(v["allterms"])
        v["entry"] = (f'<hr class="rm"><article>{anchors}<h2><a dir="ltr" href="#{v["id"]}">'
                      f'{v["title"]}</a></h2>{closers}\n{h}\n</article>')
    return terms, links


# ───────────────────────── بناء مرحلة ─────────────────────────

def toc_html(ids, terms):
    if not ids:
        return ""
    n = len(ids)
    seen = {}
    out = []
    for t in sorted(ids, key=str.casefold):
        c = t[0]
        if n > 100:
            c = ("0–9 A B" if re.match(r"[0-9a-b]", c) else "C" if c == "c" else "D E F G H" if re.match(r"[d-h]", c)
                 else "I J K L M N" if re.match(r"[i-n]", c) else "O P Q" if re.match(r"[opq]", c)
                 else "R S T" if re.match(r"[rst]", c) else "U V W X Y Z")
        elif n > 17:
            c = ("0–9 A B C" if re.match(r"[0-9a-c]", c) else "D E F G H I J K L M N" if re.match(r"[d-n]", c)
                 else "O P Q R S T U V W X Y Z")
        else:
            c = ""
        seen[c] = seen.get(c, 0) + 1
        head = f"<h3>{c}</h3>\n" if c and seen[c] == 1 else ""
        plain = re.sub(r"<[^>]+>", "", terms[t]["summary"]).replace("&nbsp;", "\u00a0")
        title = htmllib.escape(htmllib.unescape(plain), quote=True)
        spell = " ".join(s.replace(" ", "_") for s in terms[t]["spellings"])
        out.append(f'{head}  <a href="#{t}" title="{title}" data-spell="{spell}">{terms[t]["title"]}</a>\n')
    return "".join(out)


def restructure(head, main, rest):
    """يعيد هيكلة البطاقة: رأس (المصطلح) ← جدول تعريفات (مفتاح/قيمة) ← ملاحظات ← مصطلحات ذات صلة."""
    main = re.sub(r"</p>\s*$", "", main.strip())
    rows = []
    for para in re.split(r'</p>\s*<p class="main">', main):
        for i, line in enumerate(para.split("<br>")):
            line = line.strip()
            if not line:
                continue
            k = re.match(r'<i class="pos">([^<]*?):?</i>\s*(.*)$', line, re.S)
            cls = " gl-gap" if i == 0 and rows else ""
            if k:
                rows.append(f'<tr class="{cls.strip()}"><th scope="row">{k[1].strip()}</th><td>{k[2]}</td></tr>')
            else:
                rows.append(f'<tr class="gl-full{cls}"><td colspan="2">{line}</td></tr>')
    rest = rest[:rest.rindex("</article>")]
    rel = re.search(r'<p class="seealso">.*?</p>\s*<ul>.*?</ul>', rest, re.S)
    footer = ""
    if rel:
        footer = f'<footer class="gl-rel">{rel[0].replace("انظر أيضا:", "انظر:")}</footer>'
        rest = rest[:rel.start()] + rest[rel.end():]
    note = f'<div class="gl-note">{rest.strip()}</div>' if rest.strip() else ""
    return f'{head}<table class="gl-def"><tbody>{"".join(rows)}</tbody></table>{note}{footer}</article>'


def stage_body(key, terms, links):
    root = "" if key == "agreed" else "../"
    body = []
    ids = []
    for t, v in terms.items():
        if v["stage"] != key:
            continue
        ids.append(t)
        e = v["entry"]
        m = re.search(r'(<p class="main">)([^\0]*?)(<hr class="rm">)', e)
        s = m[2].replace("<br>", "\a")
        s = re.sub(r"(^.*?|\a.*?)([^:\a\u2003]+:)(?<!\(ج:)", r'\1<i class="pos">\2</i>', s)
        s = s.replace("\a", "<br>")
        s = re.sub("\u2997.*?\u2998", lambda x: f"<i>{x[0]}</i>", s)
        body.append(restructure(e[:m.start()], s, e[m.end():]))
    text = "\n".join(body) + ("\n" if body else "")

    def fix(m):
        lnk = m[2]
        if lnk not in links:
            warnings.append(f"رابط إلى مصطلح غير موجود: #{lnk}")
            inner = m[3]
            return inner if inner == lnk else f"{inner} ({lnk.replace('_', ' ')})"
        t = links[lnk]
        st = terms[t]["stage"]
        if st != key:
            return f'{m[1]}{STAGE_FILE[st]}#{t}">{m[3]}</a>'
        if t != lnk:
            return f'{m[1]}#{t}">{m[3]}</a>'
        return m[0]
    text = re.sub(r'(<a\b[^>]* href=")#([^"]*)">(.*?)</a>',
                  lambda m: fix(m), text)
    return ids, text


def tsv_rows(terms, links):
    rows = []
    for t, v in terms.items():
        if v["stage"] != "agreed":
            continue
        has_expl = bool(re.search(r'<hr class="rm">\n<p>', v["entry"]))
        m = re.search(r'<p class="seealso">انظر أيضا:</p><ul>([^\0]*?)</ul>', v["entry"])
        related = [links[x] for x in re.findall(r'#([^"]+)"', m[1])] if m else []
        summary = re.sub("\u2e28(.*?)\u2e29", r"{{\1}}", v["summary"])
        summary = re.sub("\u2997(.*?)\u2998", r"{\1}", summary)
        cols = [v["title"], summary, " ".join((["@"] if has_expl else []) + related),
                " ".join(v["names"]), " ".join(s.replace(" ", "_") for s in v["spellings"])]
        rows.append("\t".join(cols))
    return "\n".join(rows) + "\n"


# ───────────────────────── صفحات Markdown ─────────────────────────

def strip_tags(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s)
    s = htmllib.unescape(s).replace("\u202b", "").replace("\u202c", "")
    return re.sub(r"\s+", " ", s).strip()


def clean(fragment: str) -> str:
    return "\n".join(l for l in fragment.splitlines() if l.strip())  # الأسطر الفارغة تقطع كتل HTML في Markdown


def page(key, title, desc, counts, inner, with_search):
    stage_nav = ['<nav class="gl-stages" aria-label="مراحل المعجم">', '<div class="gl-seg">']
    for i, (k, _, _, _, short, *_) in enumerate(STAGES):
        stage_nav.append(f'<a href="{rel(key, k)}" data-gl-stage{" aria-current=page" if k == key else ""}>'
                         f'<span class="gl-stage-pill"><span class="gl-l">{short}</span><span class="gl-n">{ar_num(counts[k])}</span></span></a>')
        if i == 2:  # فاصل سطر للهاتف فقط (٣ أزرار فوق، وزرّان تحت)؛ مخفي في الشاشات الواسعة
            stage_nav.append('<i class="gl-brk" aria-hidden="true"></i>')
    stage_nav.append(f'<a href="{rel(key, "notes")}" data-gl-stage{" aria-current=page" if key == "notes" else ""}>'
                     f'<span class="gl-stage-pill"><span class="gl-l">{NOTES[3]}</span></span></a>')
    stage_nav.append("</div>")
    stage_nav.append("</nav>")
    main_title, main_desc = STAGES[0][5], STAGES[0][6]  # العنوان الرئيس موحَّد في كل الصفحات؛ والمرحلة يبيّنها شريط المراحل
    page_title = NOTES[4] if key == "notes" else main_title
    return "\n".join([
        "---", f"title: {page_title}", f"description: {NOTES[5] if key == 'notes' else main_desc}",
        "search:", "  exclude: true", "hide:", "  - toc", "---", "",
        f"# {main_title}", "", main_desc, "",
        *([f"## {NOTES[4]}", "", NOTES[5], ""] if key == "notes" else []),
        "\n".join(stage_nav), "", inner, "",
        f'<p class="gl-credit">المحتوى من <a href="{UPSTREAM_SITE}">معجم يسمو</a> (<a href="{UPSTREAM_REPO}">المستودع</a>) '
        f'برخصة <a href="https://creativecommons.org/publicdomain/zero/1.0/deed.ar">CC0</a>. '
        f'نزّل <a href="ysmu.tsv" download>الجدول المختصر (TSV)</a> للتطبيقات والمعاجم.</p>', ""])


def main():
    check_only = "--check" in sys.argv
    try:
        terms, links = load_terms()
    except YsmarkError as e:
        sys.exit(f"\n✗ {e}\n")

    counts = {k: sum(1 for v in terms.values() if v["stage"] == k) for k, *_ in STAGES}
    index = []
    pages = {}

    for key, _, fname, _, short, title, desc in STAGES:
        ids, text = stage_body(key, terms, links)
        toc = toc_html(ids, terms)
        for t in ids:
            v = terms[t]
            art = re.sub(r"<h2>.*?</h2>", "", v["entry"], flags=re.S)
            art = re.sub(r'<p class="main">.*?<hr class="rm">', "", art, flags=re.S)
            index.append({"s": key, "id": t, "t": strip_tags(v["title"]), "a": strip_tags(v["summary"]),
                          "k": " ".join(s.replace(" ", "_") for s in v["spellings"]), "b": strip_tags(art)})
        if not ids:
            inner = '<div class="glossary"><p class="gl-empty">لا توجد مصطلحات في هذه المرحلة حاليًا.</p></div>'
        else:
            alert = ""
            if key in ALERTS:
                alert = ('<div class="admonition warning gl-alert">\n<p class="admonition-title">تنبيه</p>\n'
                         f'<p>{ALERTS[key]} انظر <a href="{rel(key, "agreed")}">المصطلحات المتفق&nbsp;عليها</a></p>\n</div>')
            data_index = ("" if key == "agreed" else "../") + "search-index.json"
            inner = "\n".join([
                f'<div class="glossary" data-stage="{key}" data-index="{data_index}">', alert,
                '<div class="gl-search" role="search">',
                '<div class="gl-field"><input id="gl-q" type="search" dir="rtl" autocomplete="off" '
                'placeholder="ابحث في المعجم بالعربية أو الإنجليزية" aria-label="ابحث في المعجم" aria-controls="gl-terms"></div>',
                "</div>",
                '<details class="gl-preferences" dir="rtl">',
                '<summary class="gl-preferences-title" aria-label="إظهار أو إخفاء التفضيلات"><span>التفضيلات</span></summary>',
                '<div class="gl-pref-section-label">المظهر</div>',
                '<div class="gl-opts" dir="rtl">',
                '<label class="gl-opt"><span>تثبيت شريط التنقل</span><input id="gl-pin" class="gl-switch" type="checkbox" role="switch" checked></label>',
                "</div>",
                '<div class="gl-pref-section-label">البحث</div>',
                '<div class="gl-opts" dir="rtl">',
                '<label class="gl-opt"><span>البحث في الشروح</span><input id="gl-body" class="gl-switch" type="checkbox" role="switch"></label>',
                '<label class="gl-opt"><span>توحيد الهمزات في البحث</span><input id="gl-hamza" class="gl-switch" type="checkbox" role="switch" checked></label>',
                '<label class="gl-opt"><span>تجاهل التشكيل في البحث</span><input id="gl-diacritics" class="gl-switch" type="checkbox" role="switch" checked></label>',
                '<label class="gl-opt"><span>مطابقة حالة الأحرف (<bdi dir="ltr">Case sensitive</bdi>)</span><input id="gl-case-sensitive" class="gl-switch" type="checkbox" role="switch"></label>',
                '<label class="gl-opt"><span>عرض المصطلحات من مراحل أخرى</span><input id="gl-other-stage" class="gl-switch" type="checkbox" role="switch" checked></label>',
                "</div>",
                "</details>",
                '<p class="gl-status" aria-live="polite"></p>', '<div class="gl-other" hidden></div>',
                f'<section class="gl-toc" aria-label="فهرس المصطلحات">{clean(toc)}</section>',
                f'<div class="gl-terms" id="gl-terms">{clean(text).replace(chr(10) + chr(10), chr(10))}</div>',
                '<p class="gl-empty" hidden>لا توجد مصطلحات مطابقة في هذه المرحلة.</p>', "</div>"])
            inner = clean(re.sub(r'<hr class="rm">', "", inner))
        pages[fname] = (key, title, desc, inner)

    # الموارد
    notes_file = SRC / "notes.ysm"
    nh = text_to_html(notes_file.read_text(encoding="utf-8")) if notes_file.exists() else ""
    nh = re.sub(r'<p class="seealso">[^<>]+</p>(?=<ul class="ext">)', "", nh)
    nh = re.sub(r'<h2 id="(\w+)"><a href="#\w+">(.*?)</a></h2>', r'<h2 id="\1">\2</h2>', nh)
    pages[NOTES[1]] = ("notes", NOTES[4], NOTES[5],
                       '<div class="glossary gl-notes">\n' + clean(nh) + "\n</div>")

    for w in sorted(set(warnings)):
        print("⚠", w, file=sys.stderr)
    if check_only:
        print(f"✓ الملفات سليمة: {len(terms)} مصطلحًا")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    for fname, (key, title, desc, inner) in pages.items():
        (OUT / fname).write_text(page(key, title, desc, counts, inner, True), encoding="utf-8")
    (OUT / "search-index.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")),
                                           encoding="utf-8")
    (OUT / "ysmu.tsv").write_text(tsv_rows(terms, links), encoding="utf-8")

    print(f"✓ {len(terms)} مصطلحًا ({'، '.join(f'{counts[k]} {s[4]}' for k, s in zip(counts, STAGES))}) → {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
