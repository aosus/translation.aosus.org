#!/usr/bin/env python3
"""خادوم محلي لمحرِّر المعجم: يعرض صفحة المحرِّر ويقرأ ملفات glossary/ ويكتبها مباشرة،
وهو الطريق الوحيد لتشغيل المحرِّر: لا فتح مجلدات من المتصفح ولا تنزيل ملفات، ويعمل في أي متصفح.

    python scripts/serve_editor.py                   # يفتح المحرِّر على http://127.0.0.1:8765/
    python scripts/serve_editor.py --port 9000 --no-open

- يتولى البناء: بعد كل حفظ يشغّل المحرِّر `POST /api/build` فيشغّل الخادوم build_glossary.py
  ويعيد النتيجة (نجاحًا أو سبب الفشل) ليعرضها المحرِّر.
- يستمع على الحلقة المحلية فقط، ويرفض الطلبات القادمة من مواقع أخرى.
- مكتبة بايثون القياسية فقط.
"""

import argparse
import json
import mimetypes
import os
import re
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

sys.dont_write_bytecode = True  # لا نُنشئ scripts/__pycache__ (غير مستبعد في .gitignore)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_glossary import OUT, SRC, STAGES  # noqa: E402

ROOT = SRC.parent
BUILD = Path(__file__).resolve().parent / "build_glossary.py"
DOCS = OUT.parent
FOLDERS = [s[1] for s in STAGES]  # agreed وcandidate وexperimental وunstaged
API = "/api/glossary"
EDITOR = "/glossary/editor/"
STATIC = (EDITOR.lstrip("/"), "stylesheets/", "javascripts/")  # ما تحتاجه الصفحة فقط من docs/
MAX_BODY = 1_000_000
BAD_NAME = re.compile(r'[\x00-\x20\x7f/\\<>:"|?*]')  # مسافات وأحرف تحكم وما يمنعه ويندوز أو يغيّر المسار
LOCK = threading.Lock()  # يُسلسل الكتابة والحذف


def valid_name(name):
    return 0 < len(name) <= 200 and not name.startswith(".") and not BAD_NAME.search(name)


def write_atomic(path, data):
    """يكتب في ملف مؤقت بجوار الهدف ثم يستبدله، فلا يبقى ملف نصف مكتوب إن انقطع الأمر.
    اسم المؤقت يبدأ بنقطة فيتجاهله المحرِّر والبناء معًا."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def run_build():
    """يشغّل build_glossary.py في عملية منفصلة (فلا يُنهي فشلُه الخادوم) ويعيد نتيجته.
    يُستدعى والقفل ممسوك، فلا تُكتب الملفات أثناء قراءتها."""
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    try:
        r = subprocess.run([sys.executable, str(BUILD)], cwd=ROOT, env=env, capture_output=True,
                           text=True, encoding="utf-8", timeout=120)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "انتهت مهلة البناء", "warnings": []}
    lines = [l.strip() for l in r.stderr.splitlines() if l.strip()]
    warnings = [l[1:].strip() for l in lines if l.startswith("⚠")]
    if r.returncode == 0:
        return {"ok": True, "summary": r.stdout.strip(), "warnings": warnings}
    errs = [l for l in lines if not l.startswith("⚠")]
    return {"ok": False, "error": " ".join(errs).lstrip("✗ ").strip() or f"رمز الخروج {r.returncode}", "warnings": warnings}


def listing():
    stages = {}
    for folder in FOLDERS:
        d, items = SRC / folder, []
        if d.is_dir():
            for p in sorted(d.iterdir()):
                if p.is_file() and not p.name.startswith("."):
                    try:
                        items.append({"name": p.name, "text": p.read_bytes().decode("utf-8")})
                    except UnicodeDecodeError:
                        raise ValueError(f"الملف {folder}/{p.name} ليس بترميز UTF-8")
        stages[folder] = items
    return {"server": "glossary-editor", "version": 1, "stages": stages}


class Handler(BaseHTTPRequestHandler):
    server_version = "GlossaryEditor"

    def log_message(self, *args):  # لا نُغرق الطرفية بطلبات الملفات الثابتة
        pass

    # ── الردود ──
    def _send(self, status, body=b"", ctype=None, headers=()):
        self.send_response(status)
        if ctype:
            self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status, obj):
        self._send(status, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def _fail(self, status, msg):
        self._json(status, {"error": msg})

    def _guard(self, mutating):
        """يرفض أسماء المضيف غير المحلية (DNS rebinding) والطلبات القادمة من مواقع أخرى (CSRF)،
        وتشترط الكتابة ترويسة مخصصة لا يرسلها متصفح عبر المواقع دون تصريح مسبق لا يمنحه هذا الخادوم."""
        hosts = self.server.hosts
        if self.headers.get("Host") not in hosts:
            self._fail(403, "اسم المضيف غير مسموح")
        elif self.headers.get("Origin") not in (None, *("http://" + h for h in hosts)):
            self._fail(403, "مصدر الطلب غير مسموح")
        elif mutating and self.headers.get("X-Glossary-Editor") != "1":
            self._fail(403, "ترويسة المحرِّر مفقودة")
        else:
            return True
        return False

    def _target(self):
        """يقرأ /api/glossary/<المرحلة>/<الاسم> فيعيد (المرحلة، الاسم)، أو None بعد إرسال الخطأ."""
        parts = urlsplit(self.path).path.split("/")  # قبل فك الترميز حتى لا يصير %2F فاصل مسار
        if len(parts) != 5 or parts[:3] != ["", *API.strip("/").split("/")]:
            return self._fail(404, "المسار غير موجود")
        stage, name = unquote(parts[3]), unquote(parts[4])
        if stage not in FOLDERS:
            return self._fail(404, "مرحلة غير معروفة")
        if not valid_name(name):
            return self._fail(400, "اسم ملف غير صالح")
        return stage, name

    # ── الطلبات ──
    def do_GET(self):
        if not self._guard(False):
            return
        path = urlsplit(self.path).path
        if path == API:
            try:
                return self._json(200, listing())
            except (ValueError, OSError) as e:
                return self._fail(500, str(e))
        self._static(path)

    def do_PUT(self):
        if not self._guard(True) or not (t := self._target()):
            return
        try:
            n = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self._fail(411, "طول المحتوى مطلوب")
        if not 0 < n <= MAX_BODY:
            return self._fail(413, "حجم النص غير مقبول")
        data = self.rfile.read(n)
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            return self._fail(400, "النص ليس بترميز UTF-8")
        stage, name = t
        with LOCK:
            try:
                write_atomic(SRC / stage / name, data)
            except OSError as e:
                return self._fail(500, f"تعذَّرت الكتابة: {e.strerror or e}")
            print(f"  حُفِظ {stage}/{name}", flush=True)
        self._send(204)

    def do_POST(self):
        if not self._guard(True):
            return
        if urlsplit(self.path).path != "/api/build":
            return self._fail(404, "المسار غير موجود")
        with LOCK:
            res = run_build()
            print("  " + (f"بُنِي المعجم: {res['summary']}" if res["ok"] else f"✗ فشل البناء: {res['error']}"), flush=True)
            for w in res["warnings"]:
                print(f"  ⚠ {w}", flush=True)
        self._json(200, res)

    def do_DELETE(self):
        if not self._guard(True) or not (t := self._target()):
            return
        stage, name = t
        with LOCK:
            try:
                (SRC / stage / name).unlink()
            except FileNotFoundError:
                return self._fail(404, "الملف غير موجود")
            except OSError as e:
                return self._fail(500, f"تعذَّر الحذف: {e.strerror or e}")
            print(f"  حُذِف {stage}/{name}", flush=True)
        self._send(204)

    def _static(self, path):
        if path in ("/", EDITOR.rstrip("/")):
            return self._send(302, headers=[("Location", EDITOR)])
        rel = unquote(path).lstrip("/")
        if rel == EDITOR.lstrip("/"):
            rel += "index.html"
        try:
            f = (DOCS / rel).resolve()
            ok = rel.startswith(STATIC) and DOCS.resolve() in f.parents and f.is_file()
        except (ValueError, OSError):
            ok = False
        if not ok:
            return self._fail(404, "غير موجود")
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        self._send(200, f.read_bytes(), ctype)


def main():
    ap = argparse.ArgumentParser(description="خادوم محلي لمحرِّر المعجم.")
    ap.add_argument("--port", type=int, default=8765, help="المنفذ (الافتراضي 8765)")
    ap.add_argument("--no-open", action="store_true", help="لا تفتح المتصفح تلقائيًّا")
    args = ap.parse_args()

    if not SRC.is_dir() or not (DOCS / EDITOR.strip("/") / "index.html").is_file():
        sys.exit("✗ شَغِّل السكربت من مستودع ترجمة أسس (لم أجد glossary/ أو صفحة المحرِّر)")
    try:
        httpd = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as e:
        sys.exit(f"✗ تعذَّر استعمال المنفذ {args.port}: {e.strerror or e}؛ جَرِّب --port برقم آخر")
    port = httpd.server_address[1]
    httpd.hosts = {f"{h}:{port}" for h in ("127.0.0.1", "localhost", "[::1]")}

    url = f"http://127.0.0.1:{port}{EDITOR}"
    print(f"✓ محرِّر المعجم يعمل على {url}")
    print(f"  المجلد: {SRC}")
    print("  اضغط Ctrl+C للإيقاف.")
    if not args.no_open:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nأُوقِف الخادوم.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
