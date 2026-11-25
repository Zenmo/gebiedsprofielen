#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
serve.py — lokale server voor de NL-viewer van de energiegebiedsprofielen.

    python serve.py                 # http://127.0.0.1:8766
    python serve.py --port 9000

Serveert index.html en de kaart- en metabestanden uit ./data, en per klik één
profiel:

    GET /api/profiel?laag=buurt&code=BU05050101

geeft float32 little-endian: afname (35040 kwartieren, kWh), invoeding (35040,
kWh), gas (8760 uren, m³). NaN = geen gegevens. De tijdas staat in data/tijd.json.

Draai eerst build_data.py. Nodig: numpy.
"""

import argparse
import json
import urllib.parse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
LAGEN = ("buurt", "gemeente", "res", "provincie", "nl")
ELK_N, GAS_N = 35040, 8760


class Opslag:
    def __init__(self):
        self.index, self.elk, self.gas = {}, {}, {}
        for laag in LAGEN:
            meta = DATA / ("%s_meta.json" % laag)
            if not meta.exists():
                continue
            codes = json.loads(meta.read_text(encoding="utf-8"))["codes"]
            n = len(codes)
            self.index[laag] = {c: i for i, c in enumerate(codes)}
            self.elk[laag] = np.memmap(DATA / ("%s_elk.f32" % laag), "<f4", "r", shape=(n, 2 * ELK_N))
            self.gas[laag] = np.memmap(DATA / ("%s_gas.f32" % laag), "<f4", "r", shape=(n, GAS_N))
        if not self.index:
            raise SystemExit("Geen data in %s. Draai eerst: python build_data.py" % DATA)

    def profiel(self, laag, code):
        i = self.index.get(laag, {}).get(code)
        if i is None:
            return None
        return np.asarray(self.elk[laag][i]).tobytes() + np.asarray(self.gas[laag][i]).tobytes()


class Handler(SimpleHTTPRequestHandler):
    opslag = None

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(HERE), **kw)

    def log_message(self, fmt, *args):  # alleen fouten tonen
        if args and str(args[1]).startswith(("4", "5")):
            super().log_message(fmt, *args)

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/api/profiel":
            q = urllib.parse.parse_qs(u.query)
            body = self.opslag.profiel(q.get("laag", [""])[0], q.get("code", [""])[0])
            if body is None:
                self.send_error(404, "onbekend gebied")
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        # Alleen de pagina en de json-bestanden; de grote .f32-bestanden niet.
        if u.path.endswith(".f32") or u.path.endswith(".py") or u.path.endswith(".log"):
            self.send_error(404)
            return
        super().do_GET()


def main():
    ap = argparse.ArgumentParser(description="Lokale server voor de NL-viewer.")
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    Handler.opslag = Opslag()
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print("NL-viewer: http://%s:%d   (Ctrl+C om te stoppen)" % (args.host, args.port), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
