#!/usr/bin/env python3
"""
إضافة مصطلح إلى المعجم (أو نقله بين المراحل) بأسهل طريقة.

    python scripts/new_term.py                      # بالأسئلة التفاعلية
    python scripts/new_term.py --move commit agreed # نقل مصطلح إلى مرحلة أخرى

يُنشئ ملف المصطلح في glossary/<المرحلة>/ ثم يعيد بناء صفحات المعجم.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GLOSSARY = ROOT / "glossary"
STAGES = [("agreed", "متفق عليه"), ("candidate", "مرشح للاتفاق"),
          ("experimental", "تجريبي"), ("unstaged", "مؤجل")]


def filename_from(en: str) -> str:
    """'authenticate, authentication' → 'authenticate,authentication'
       'virtual private network (VPN)' → 'virtual_private_network,,VPN'"""
    en = en.strip()
    short = ""
    m = re.match(r"^(.*?)\s*\(([^()]+)\)\s*$", en)
    if m:
        en, short = m[1], m[2].strip()
    names = [x.strip().replace(" ", "_") for x in en.split(",") if x.strip()]
    if not names:
        sys.exit("✗ اكتب المصطلح الإنجليزي")
    if len(names) > 2:
        sys.exit("✗ الصيغ المقبولة: مصطلح، أو مصطلحان مفصولان بفاصلة، مع اختصار اختياريّ بين قوسين")
    t, alt = names[0], (names[1] if len(names) > 1 else "")
    fn = t.lower() if not t.isupper() else t
    parts = [fn, alt.lower() if alt else "", short]
    while parts and parts[-1] == "":
        parts.pop()
    return ",".join(parts)


def find(term: str):
    for stage, _ in STAGES:
        for f in (GLOSSARY / stage).iterdir():
            if term in f.name.split(","):
                return stage, f
    return None, None


def ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    v = input(f"{prompt}{suffix}: ").strip()
    return v or default


def rebuild():
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_glossary.py")], check=True)


def move(term: str, stage: str):
    if stage not in dict(STAGES):
        sys.exit(f"✗ المراحل: {', '.join(s for s, _ in STAGES)}")
    cur, f = find(term)
    if not f:
        sys.exit(f"✗ لم أجد المصطلح '{term}'")
    if cur == stage:
        sys.exit(f"المصطلح في المرحلة '{stage}' أصلًا")
    shutil.move(f, GLOSSARY / stage / f.name)
    print(f"✓ نُقل {f.name}: {cur} ← {stage}")
    rebuild()


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--move":
        return move(sys.argv[2], sys.argv[3])
    if len(sys.argv) > 1:
        sys.exit(__doc__)

    print("إضافة مصطلح جديد (Ctrl+C للإلغاء)\n")
    print("اكتب المصطلح الإنجليزي. أمثلة:  commit   |   authenticate, authentication   |   virtual private network (VPN)")
    en = ask("المصطلح الإنجليزي")
    name = filename_from(en)
    first = name.split(",")[0]
    if find(first)[0]:
        sys.exit(f"✗ المصطلح '{first}' موجود في المرحلة '{find(first)[0]}'؛ عدّل ملفّه أو انقله بـ --move")

    print("\nالمراحل:")
    for i, (_, label) in enumerate(STAGES, 1):
        print(f"  {i}. {label}")
    n = ask("رقم المرحلة", "3")
    stage = STAGES[int(n) - 1][0] if n.isdigit() and 1 <= int(n) <= len(STAGES) else "experimental"

    print("\nالترجمة المختصرة، سطرًا سطرًا (كل سطر ينتهي بنقطة). مثال:")
    print("  الاسم: إيداع (ج: إيداعات).")
    print("  الفعل: أَوْدَع يُودِع إيداعًا فهو مُودِع، والأمر أَوْدِع، والمفعول: أُودِع يُودَع فهو مُودَع.")
    lines = []
    while True:
        l = input("سطر الترجمة (فارغ للانتهاء): ").strip()
        if not l:
            if lines:
                break
            print("  لا بد من سطر واحد على الأقل")
            continue
        lines.append(l)

    print("\nشرح سبب الاختيار (اختياري). فقرة واحدة، أو اترك فارغًا. (أضف المزيد لاحقًا في الملف)")
    expl = ask("الشرح")
    related = ask("مصطلحات ذات صلة، بالإنجليزية مفصولة بفاصلة (اختياري)")

    out = ["\n".join(lines)]
    if expl:
        out.append(expl)
    if related:
        out.append("::::\n" + "\n".join(r.strip().replace(" ", "_") for r in related.split(",") if r.strip()))
    path = GLOSSARY / stage / name
    path.write_text("\n\n".join(out) + "\n", encoding="utf-8")
    print(f"\n✓ أُنشئ {path.relative_to(ROOT)}")
    try:
        rebuild()
    except subprocess.CalledProcessError:
        path.unlink()
        sys.exit("✗ فشل البناء؛ حُذف الملف الجديد. راجع الرسالة أعلاه وأعد المحاولة.")
    print("\nراجع الصفحة بـ:  zensical serve    ثم ارفع التغيير (git add glossary docs && git commit).")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nأُلغي.")
