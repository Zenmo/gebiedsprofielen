#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
serve.py — lokale server voor de viewer, gelijk aan wat nginx online doet.

    python serve.py                 # http://127.0.0.1:8766
    python serve.py --port 9000

Serveert index.html en de statische data uit ./site/data (van split_data.py) onder
/data/. Van de data staan alleen .gz-bestanden op schijf; een verzoek om
data/series/buurt/BU05050101.json krijgt BU05050101.json.gz met Content-Encoding: gzip
(of uitgepakt, als de client geen gzip aanneemt).

Draai eerst build_data.py en split_data.py. Alleen de standaardbibliotheek nodig.
"""

import argparse
import gzip
import mimetypes
import posixpath
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
TYPES = {".json": "application/json", ".geojson": "application/geo+json", ".html": "text/html; charset=utf-8"}


class Handler(BaseHTTPRequestHandler):
    site = HERE / "site" / "data"

    def log_message(self, fmt, *args):  # alleen fouten tonen
        if len(args) > 1 and str(args[1]).startswith(("4", "5")):
            super().log_message(fmt, *args)

    def stuur(self, body, ctype, gz=False, head=False):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        if gz:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if not head:
            self.wfile.write(body)

    def do_HEAD(self):
        self.do_GET(head=True)

    def do_GET(self, head=False):
        pad = posixpath.normpath(urllib.parse.unquote(urllib.parse.urlparse(self.path).path))
        if pad in ("/", "/index.html"):
            return self.stuur((HERE / "index.html").read_bytes(), TYPES[".html"], head=head)
        if not pad.startswith("/data/") or ".." in pad:
            return self.send_error(404)
        f = self.site / pad[len("/data/"):]
        ctype = TYPES.get(f.suffix, mimetypes.guess_type(f.name)[0] or "application/octet-stream")
        if f.is_file():
            return self.stuur(f.read_bytes(), ctype, head=head)
        fgz = f.with_name(f.name + ".gz")
        if fgz.is_file():
            body = fgz.read_bytes()
            if "gzip" in self.headers.get("Accept-Encoding", ""):
                return self.stuur(body, ctype, gz=True, head=head)
            return self.stuur(gzip.decompress(body), ctype, head=head)
        self.send_error(404)


def main():
    ap = argparse.ArgumentParser(description="Lokale server voor de viewer.")
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--site", default=str(Handler.site), help="uitvoer van split_data.py")
    args = ap.parse_args()
    Handler.site = Path(args.site)
    if not (Handler.site / "time.json").exists():
        raise SystemExit("Geen data in %s. Draai eerst: python build_data.py && python split_data.py" % Handler.site)
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print("Viewer: http://%s:%d   (Ctrl+C om te stoppen)" % (args.host, args.port), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
