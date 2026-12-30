"""The page and its small API. Only this Mac can reach it, and only a page that knows this run's secret."""
import json
import os
import secrets
import socketserver
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import __version__, folders, junk, measure, media, photos, preview, smart, trash
from .config import cfg

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
PAGES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/style.css": ("style.css", "text/css")}
# The licence is in the source folder and in the Mac app. The app also has the notices of the software inside it.
ROOT = os.path.dirname(os.path.dirname(WEB))
if getattr(sys, "frozen", False) or os.path.exists(os.path.join(ROOT, "pyproject.toml")):
    PAGES.update({page: (os.path.join(ROOT, name), "text/plain") for page, name in
                  (("/licence.txt", "LICENSE"), ("/notices.txt", "Third-party notices.txt")) if os.path.exists(os.path.join(ROOT, name))})
MAX_BODY = 1024 * 1024


def in_reach(path):
    """Explore and Show in Finder stay within the home folder and the app folders."""
    path = os.path.realpath(path)
    return any(trash.same_or_inside(path, root) for root in [cfg.home] + cfg.app_roots)


def explore(q):
    path = q.get("path", [cfg.home])[0]
    if not in_reach(path):
        return {"path": path, "items": [], "kb": 0, "error": "This folder is outside your home folder."}
    if "fresh" in q:
        measure.forget_sizes()
    return dict(measure.list_folder(path), about=folders.about(path))


def junk_rows(q):
    measure.forget_sizes()  # the person may have run a clean-up command since the last look
    return junk.rows()


def photos_report(q):
    measure.forget_sizes()  # the person may have deleted something in Photos since the last look
    return photos.report()


def reveal(body):
    path = body.get("path", "")
    if os.path.isabs(path) and in_reach(path) and os.path.lexists(path) and not cfg.demo:
        subprocess.run(["open", "-R", path], stdin=subprocess.DEVNULL)
    return {}


def move(body):
    results = trash.move(ids_in(body))
    measure.forget_sizes()
    smart.forget({r["id"] for r in results if r["ok"]})
    return {"results": results, "disk": measure.disk()}


def start_smart(body):
    smart.start()
    return smart.status()


def ids_in(body):
    ids = body.get("ids")
    return [i for i in ids if isinstance(i, str)] if isinstance(ids, list) else []


GET = {
    "/api/start": lambda q: {"home": cfg.home, "version": __version__, "demo": cfg.demo, "disk": measure.disk(),
                             "pages": sorted(PAGES)},
    "/api/explore": explore,
    "/api/apps": lambda q: measure.apps(),
    "/api/junk": junk_rows,
    "/api/photos": photos_report,
    "/api/media": lambda q: media.files(),
    "/api/picture": lambda q: {"image": media.picture(q.get("id", [""])[0], "big" in q)},
    "/api/big": lambda q: measure.big_files(),
    "/api/smart": lambda q: smart.status(),
    "/api/preview": lambda q: preview.show(q.get("key", [""])[0]),
}
POST = {
    "/api/smart": start_smart,
    "/api/plan": lambda body: trash.plan(ids_in(body)),
    "/api/trash": move,
    "/api/reveal": reveal,
    "/api/show": lambda body: {"problem": photos.show(body.get("id"))},
    "/api/delete-photo": lambda body: photos.delete(body.get("id")),
}


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.token = secrets.token_urlsafe(24)
        self.host = f"127.0.0.1:{self.server_address[1]}"

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)  # skips http.server's name lookup, which can take seconds on a Mac
        self.server_name, self.server_port = self.server_address[:2]

    @property
    def url(self):
        # The part after # stays in the browser. It is never sent, logged or passed to other pages.
        return f"http://{self.host}/#{self.token}"

    def in_background(self):
        threading.Thread(target=self.serve_forever, daemon=True).start()
        return self


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "MacStorageCleaner", ""

    def log_message(self, *args):
        pass

    def do_GET(self):
        url = urlparse(self.path)
        if not self.for_us():
            return self.refuse()
        if url.path in PAGES:
            name, kind = PAGES[url.path]
            with open(os.path.join(WEB, name), "rb") as f:
                return self.reply(200, f.read(), kind + "; charset=utf-8")
        self.answer(GET.get(url.path), lambda: parse_qs(url.query, errors="surrogateescape"))

    def do_POST(self):
        self.answer(POST.get(urlparse(self.path).path), self.body)

    def for_us(self):
        """A website that points its own name at 127.0.0.1 still sends that name here, so it gets nothing."""
        return self.headers.get("Host") == self.server.host

    def answer(self, action, read_input):
        if not self.for_us() or not secrets.compare_digest(self.headers.get("X-Token", "").encode(), self.server.token.encode()):
            return self.refuse()
        if not action:
            return self.json(404, {"error": "Not found"})
        try:
            self.json(200, action(read_input()))
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as err:
            self.json(500, {"error": f"{type(err).__name__}: {err}"})

    def body(self):
        size = int(self.headers.get("Content-Length") or 0)
        if not 0 <= size <= MAX_BODY:
            raise ValueError("The request is too large")
        data = json.loads(self.rfile.read(size) or b"{}")
        if not isinstance(data, dict):
            raise ValueError("The request is not an object")
        return data

    def refuse(self):
        self.json(403, {"error": "Open Mac Storage Cleaner again from the app or the Terminal."})

    def json(self, code, data):
        self.reply(code, json.dumps(data).encode(), "application/json")

    def reply(self, code, data, kind):
        try:
            self.send_response(code)
            for name, value in (("Content-Type", kind), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"),
                                ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
                                ("Referrer-Policy", "no-referrer"),
                                ("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                            "connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")):
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass
