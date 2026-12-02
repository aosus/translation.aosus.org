"""
محلّل صيغة Ysmark (لغة تنسيق معجم يسمو) إلى HTML.
منقول عن .p/Parser.pm في مستودع ysmu (CC0) مع الحفاظ على سلوكه.
شرح الصيغة: https://github.com/noureddin/ysmu/blob/main/Ysmark.md
"""
import re

H = "[ \t\u00a0\u1680\u180e\u2000-\u200a\u202f\u205f\u3000]"

LINKS_SHORT = {
    "لسان": lambda x: f"https://wiki.dorar-aliraq.net/lisan-alarab/{x}",
    "سوري": lambda x: f"https://scs.org.sy/scs/qamous/search?q=scs/qamous/showterm/{x}",
    "٠٠سوري": lambda x: f"https://archive.org/details/SOI2000ENAR/page/{x}/mode/1up",
    "١٢مصري": lambda x: f"https://archive.org/details/CAI2012AREN/page/{x}/mode/1up",
    "تنسيق": lambda x: f"https://archive.org/details/BUR2000ENFRAR/page/{x}/mode/1up",
    "عربآيز": lambda x: f"https://www.arabeyes.org/techdict:{x}",
    "مصطلح": lambda x: f"https://mostalah.org/search?q={x}",
}
SHORTLINK = "|".join(sorted(LINKS_SHORT))


def parse_line(s: str) -> str:
    s = s.replace("<", "\x02").replace(">", "\x03")
    s = re.sub(r"\*\*(.*?)\*\*", lambda m: f"<strong>{m[1]}</strong>", s)
    s = re.sub(r"\x02\x02([^:>]+)::([^:>]+)\x03\x03",
               lambda m: f'<a href="#{m[2]}">{m[1]}</a>', s)
    s = re.sub(r"\x02\x02::(.*?)\x03\x03",
               lambda m: f'<a dir="ltr" href="#{m[1]}"><<title_of:{m[1]}>></a>', s)
    s = re.sub(r"\x02\x02([^|\x03]*)[|]{2}([^|\x03]*)\x03\x03",
               lambda m: f'<a rel="noreferrer noopener" href="{m[2]}">{m[1]}</a>', s)
    s = re.sub(r"\x02\x02(.*?)\x03\x03",
               lambda m: f'<a dir="ltr" rel="noreferrer noopener" href="{m[1]}">{m[1]}</a>', s)
    s = re.sub(r'(<a[^<>]*href=")(' + SHORTLINK + r'):([^"]+)',
               lambda m: m[1] + LINKS_SHORT[m[2]](m[3]), s)
    s = re.sub(r"\{\{##(.*?)##\}\}",
               lambda m: f'<span dir="ltr" style="font-variant:small-caps">{m[1]}</span>', s)
    s = re.sub(r"\{\{(.*?)\}\}", lambda m: f'<span dir="ltr">{m[1]}</span>', s)
    s = re.sub(r"``(.*?)``", lambda m: f'<code dir="ltr">{m[1]}</code>', s)
    s = re.sub(r"~~(.*?)~~", lambda m: f"<s>{m[1]}</s>", s)
    s = s.replace("\x02", "&lt;").replace("\x03", "&gt;")
    s = re.sub(r"(?<=.)\+\+(?=.)", "&nbsp;", s)
    s = re.sub(r"$", "<br>", s, count=1)
    return re.sub(H + "+", " ", s)


def transform_see_also(t: str) -> str:
    lines = t.split("\n")
    while lines and lines[-1] == "":
        lines.pop()
    items = []
    for l in lines:
        if re.search(r"#" + H, l):
            continue
        l = l.replace("<br>", "", 1).replace(" ", "_")
        items.append(f'  <li><a dir="ltr" href="#{l}"><<title_of:{l}>></a></li>')
    return '<p class="seealso">انظر أيضا:</p><ul>\n' + "\n".join(items) + "\n</ul>"


def transform_external_resources(t: str) -> str:
    lines = t.split("\n")
    while lines and lines[-1] == "":
        lines.pop()
    items = []
    for l in lines:
        parts = l.replace("<br>", "", 1).split(None, 1)
        parts += [""] * (2 - len(parts))
        items.append(f'  <li><a rel="noreferrer noopener" href="{parts[0]}">{parts[1]}</a></li>')
    return '<p class="seealso">اقرأ للاستزادة:</p><ul class="ext">\n' + "\n".join(items) + "\n</ul>"


def _blockquote(t: str, lang: str = "") -> str:
    t = re.sub(r"<br>\n\Z", "", t)
    attr = f' lang="{lang}"' if lang else ""
    return f"<blockquote{attr}>\n{t}\n</blockquote>"


def transform_list(t: str) -> str:
    t = re.sub(r"^<p>--" + H + r"+(.*)</p>$", lambda m: f"<li>{m[1]}</li>", t, flags=re.M)
    t = re.sub(r"^<p><strong></strong></p>\n(.*?)(?=\n<p><strong></strong></p>$|\n<li>|\n?\Z)",
               lambda m: f"<li>{m[1]}</li>", t, flags=re.M | re.S)
    return t


_LIST_OPEN = r'<p>(?:\[\[(?:[^";]*?)\]\]<br>\n)?(?:[#]{2}|[+]{2})\(\(</p>'
_BODY = r"((?:(?!" + _LIST_OPEN + r").)*?)"


def _list_patterns():
    def mk(open_mark, close_mark, pre):
        return re.compile(pre + re.escape(open_mark) + r"</p>" + _BODY + r"<p>" + re.escape(close_mark) + r"</p>",
                          re.M | re.S)
    pre_type_start = r'<p>\[\[([^";\[\]]*?);([0-9]+)\]\]<br>\n'
    pre_type = r'<p>\[\[([^";\[\]]*?)\]\]<br>\n'
    pre_start = r"<p>\[\[;([0-9]+)\]\]<br>\n"
    pre_none = r"<p>"
    ol, ul = ("##((", "))##"), ("++((", "))++")
    return [
        (mk(*ol, pre_type_start), lambda m: f'<ol start="{m[2]}" style="list-style-type:{m[1]}">{transform_list(m[3])}</ol>'),
        (mk(*ol, pre_type), lambda m: f'<ol style="list-style-type:{m[1]}">{transform_list(m[2])}</ol>'),
        (mk(*ol, pre_start), lambda m: f'<ol start="{m[1]}">{transform_list(m[2])}</ol>'),
        (mk(*ul, pre_type), lambda m: f'<ul style="list-style-type:{m[1]}">{transform_list(m[2])}</ul>'),
        (mk(*ol, pre_none), lambda m: f"<ol>{transform_list(m[1])}</ol>"),
        (mk(*ul, pre_none), lambda m: f"<ul>{transform_list(m[1])}</ul>"),
    ]


_LISTS = _list_patterns()


def transform_para(t: str) -> str:
    r = "<p>" + t.replace("<br>\n<br>\n", "</p>\n\n<p>") + "</p>"
    r = re.sub(r"<br>\n</p>\Z", "</p>", r)
    r = re.sub(r"<p>" + H + r"*<br>\n", "<p>", r)
    r = re.sub(r"<p>" + H + r"*</p>", "", r)
    r = r.replace("<p>----</p>", "<hr>")
    r = re.sub(r"\A\n+", "", r)
    r = re.sub(r"\n+\Z", "", r)
    r = re.sub(r"\n\n+", "\n", r)
    r = re.sub(r"<p>::::<br>\n(.*?)</p>", lambda m: transform_see_also(m[1]), r, flags=re.S)
    r = re.sub(r'<p>"{4}<br>\n(.*?)</p>', lambda m: _blockquote(m[1]), r, flags=re.S)
    r = re.sub(r"<p>'{4}<br>\n(.*?)</p>", lambda m: _blockquote(m[1], "en"), r, flags=re.S)
    r = re.sub(r"<p>(?:&gt;){4}</p>\n(.*?)\n<p>(?:&lt;){4}</p>", lambda m: _blockquote(m[1]), r, flags=re.S)
    r = re.sub(r"<p>(?:[{]){4}</p>\n(.*?)\n<p>(?:[}]){4}</p>", lambda m: _blockquote(m[1], "en"), r, flags=re.S)
    while True:
        for pat, fn in _LISTS:
            r, n = pat.subn(fn, r)
            if n:
                break
        else:
            r, n = re.subn(r"<p>@@@@</p>", '<div style="margin: -1em"></div>', r)
            if not n:
                break
    return r


def basic_html_to_big_html(t: str) -> str:
    t = re.sub(r"^<p>==" + H + r"*(.*?)</p>", lambda m: f"<h2>{m[1]}</h2>", t, flags=re.M)
    t = re.sub(r"^<p>==" + H + r"*(.*?)<br>\n", lambda m: f"<h2>{m[1]}</h2>\n<p>", t, flags=re.M)
    t = re.sub(r"^<p>\[\[(.*?)\]\]<br>\n==" + H + r"*(.*?)</p>",
               lambda m: f'<h2 id="{m[1]}"><a HREF="#{m[1]}">{m[2]}</a></h2>', t, flags=re.M)
    t = re.sub(r"^<p>\[\[(.*?)\]\]<br>\n==" + H + r"*(.*?)<br>\n",
               lambda m: f'<h2 id="{m[1]}"><a HREF="#{m[1]}">{m[2]}</a></h2>\n<p>', t, flags=re.M)
    t = re.sub(r"^<p>!!!!<br>\n(.*?)</p>", lambda m: transform_external_resources(m[1]),
               t, flags=re.M | re.S)
    return t.replace("<a HREF=", "<a href=")


def text_to_html(text: str) -> str:
    out = "".join(parse_line(l) for l in text.splitlines(keepends=True))
    return basic_html_to_big_html(transform_para(out))


class YsmarkError(Exception):
    pass


def parse_entry(text: str, name: str = "?"):
    """يعيد (html, summary) لمادة مصطلح."""
    html = text_to_html(text)
    m = re.match(r"<p>([^\0]*?)</p>", html)
    if not m:
        raise YsmarkError(f"'{name}': الملف فارغ أو لا يبدأ بفقرة الترجمة")
    s = m[1]
    s = re.sub(r'<span dir="ltr">([^<>]*)</span><br>', "\u2e28\\1\u2e29<br>", s)  # حقول (سطر كامل)
    s = re.sub(r'<span dir="ltr">([^<>]*)</span> ', "\u2e28\\1\u2e29\u2003", s)
    s = s.replace("} ", "}\u2002")
    s = re.sub(r"\{(.*?)\}", "\u2997\\1\u2998", s)  # معانٍ فرعية
    s = re.sub(r"<br>\n?", "  ", s)
    s = re.sub(r"  +", "  ", s)
    s = s.replace("  .  ", "   ")
    s = s.rstrip(" ")
    s = s.replace("(ج: ", "(ج:\u00a0")
    if not re.search(r"(?:\.|\.\)|\u2e29)(?= {2}|\Z)", s):
        bad = "\n".join("    " + x for x in re.split(r" {2,3}", s))
        raise YsmarkError(f"ترجمة '{name}' فيها سطر لا ينتهي بنقطة:\n{bad}")
    paras = ['<p class="main">' + p.replace("  ", "<br>") + "</p>" for p in s.split("   ")]
    new_first = "\n".join(paras + ['<hr class="rm">'])
    html = new_first + html[m.end():]
    return html, s
