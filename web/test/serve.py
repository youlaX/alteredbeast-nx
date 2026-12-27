"""Test server, this PC only: the page, and a place for its results. serve.py PORT DOCS OUT_FOLDER"""
import hashlib, http.server, sys, urllib.parse
from pathlib import Path
DOCS, OUT = Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve()
TYPES = {".js": "text/javascript", ".wasm": "application/wasm", ".html": "text/html", ".css": "text/css", ".json": "application/json", ".jpg": "image/jpeg"}


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def send(self, code, data=b"", kind="application/octet-stream"):
        self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(data)
    def do_POST(self):  # /out/<path>, body appended; ?new starts the file
        u = urllib.parse.urlparse(self.path); p = (OUT / urllib.parse.unquote(u.path)[5:]).resolve()
        data = self.rfile.read(int(self.headers["Content-Length"]))
        if not p.is_relative_to(OUT): return self.send(403)
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.suffix == ".iso":  # large and known: only its SHA-256 is kept
            if "new" in u.query: H.disc = hashlib.sha256()
            H.disc.update(data); p.with_suffix(".sha256").write_text(H.disc.hexdigest())
            return self.send(200)
        with open(p, "wb" if "new" in u.query else "ab") as f: f.write(data)
        self.send(200)
    def do_GET(self):
        path = urllib.parse.unquote(urllib.parse.urlparse(self.path).path)
        p = (DOCS / path.lstrip("/")).resolve()
        if not p.is_relative_to(DOCS): return self.send(403)
        if p.is_dir(): p = p / "index.html"
        self.send(200, p.read_bytes(), TYPES.get(p.suffix, "application/octet-stream")) if p.is_file() else self.send(404)


http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
