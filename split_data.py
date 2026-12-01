#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
split_data.py — zet de uitvoer van build_data.py om in de statische website-data.

Leest ./data (van build_data.py) en schrijft ./site/data:

  map/<laag>.geojson.gz          kaart per laag (buurt, gemeente, res, provincie, nl):
                                 GeoJSON in WGS84 (5 decimalen), per gebied code, naam,
                                 bovenliggend gebied, aantal buurten en kerncijfers
  series/<laag>/<code>.json.gz   per gebied één bestand {"code", "af", "inv", "gas"}:
                                 af en inv in kWh per kwartier (35.040), gas in m³ per
                                 uur (8.760), afgerond op 4 significante cijfers,
                                 null = geen gegevens
  time.json                      begin (UTC) en stap van beide tijdassen

Alleen de gzip-versies worden geschreven. nginx (gzip_static + gunzip) en serve.py
serveren ze onder de naam zonder .gz.

    python split_data.py                      # data -> site/data
    python split_data.py --data D:\\data --uit D:\\site\\data
    python split_data.py --lagen gemeente,nl  # alleen deze lagen (snel testen)

Nodig: numpy, shapely.
"""

import argparse
import gzip
import json
import math
import os
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
LAGEN = ("provincie", "res", "gemeente", "buurt", "nl")
ELK_N, GAS_N = 35040, 8760
STATS = ("af", "inv", "net", "afp", "invp", "netp", "netm", "gas", "gasp", "dek_e", "dek_g", "gsprong")


# ------------------------------------------------------------------ RD -> WGS84
# Benaderingsformules van Schreutelkamp & Strang van Hees (2001); nauwkeurig tot
# ongeveer een meter binnen Nederland, ruim genoeg voor contouren die op 6-80 m
# vereenvoudigd zijn. index.html rekent met de omgekeerde formules terug naar RD.
_K = ((0, 1, 3235.65389), (2, 0, -32.58297), (0, 2, -0.24750), (2, 1, -0.84978), (0, 3, -0.06550),
      (2, 2, -0.01709), (1, 0, -0.00738), (4, 0, 0.00530), (2, 3, -0.00039), (4, 1, 0.00033),
      (1, 1, -0.00012))
_L = ((1, 0, 5260.52916), (1, 1, 105.94684), (1, 2, 2.45656), (3, 0, -0.81885), (1, 3, 0.05594),
      (3, 1, -0.05607), (0, 1, 0.01199), (3, 2, -0.00256), (1, 4, 0.00128), (0, 2, 0.00022),
      (2, 0, -0.00022), (5, 0, 0.00026))


def rd_naar_wgs84(x, y):
    dx = (np.asarray(x, float) - 155000.0) * 1e-5
    dy = (np.asarray(y, float) - 463000.0) * 1e-5
    lat = 52.15517440 + sum(k * dx ** p * dy ** q for p, q, k in _K) / 3600.0
    lon = 5.38720621 + sum(k * dx ** p * dy ** q for p, q, k in _L) / 3600.0
    return lon, lat


# ------------------------------------------------------------------ kaart
def ringen(r):
    """Delta-gecodeerde ring [x0, y0, dx1, dy1, ...] -> (n, 2)-array RD."""
    a = np.asarray(r, dtype=np.int64).reshape(-1, 2)
    return np.cumsum(a, axis=0).astype(float)


def multipolygoon(rs):
    """Losse ringen (zoals de viewer ze met even-odd vult) -> GeoJSON-MultiPolygon.

    Een ring is een gat als hij binnen een oneven aantal andere ringen van hetzelfde
    gebied ligt; hij hoort dan bij de kleinste buitenring eromheen.
    """
    from shapely import Point, Polygon
    if len(rs) == 1:
        return [rs]
    polys = [Polygon(r) for r in rs]

    def bevat(p, g):
        try:
            return p.contains(g)
        except Exception:                                       # ongeldige ring: niet meetellen
            return False
    diepte = []
    for i, r in enumerate(rs):
        d = 0
        for k in range(min(3, len(r) - 1)):                     # max over een paar hoekpunten,
            pt = Point(r[k])                                    # voor gaten die de rand raken
            d = max(d, sum(1 for j, p in enumerate(polys) if j != i and bevat(p, pt)))
        diepte.append(d)
    buiten = [i for i, d in enumerate(diepte) if d % 2 == 0]
    delen = {i: [i] for i in buiten}
    for i, d in enumerate(diepte):
        if d % 2:
            om = [j for j in buiten if bevat(polys[j], Point(rs[i][0])) or bevat(polys[j], polys[i].representative_point())]
            if om:
                delen[min(om, key=lambda j: polys[j].area)].append(i)
            else:                                               # zou niet moeten: dan maar los
                delen[i] = [i]
    return [[rs[i] for i in idx] for idx in delen.values()]


def geojson_coords(ring_rd):
    lon, lat = rd_naar_wgs84(ring_rd[:, 0], ring_rd[:, 1])
    c = np.round(np.column_stack([lon, lat]), 5)
    if not (c[0] == c[-1]).all():                               # GeoJSON: ring gesloten
        c = np.vstack([c, c[:1]])
    return c.tolist()


def schrijf_kaart(data, uit, laag):
    meta = json.loads((data / ("%s_meta.json" % laag)).read_text(encoding="utf-8"))
    geo = {"features": []} if laag == "nl" else json.loads((data / ("%s_geo.json" % laag)).read_text(encoding="utf-8"))
    vorm = {f["c"]: f["r"] for f in geo["features"]}
    feats, gezien = [], set()

    def geometrie(code):
        rs = vorm.get(code)
        if not rs:
            return None
        delen = multipolygoon([ringen(r) for r in rs])
        return {"type": "MultiPolygon", "coordinates": [[geojson_coords(r) for r in deel] for deel in delen]}

    for i, code in enumerate(meta["codes"]):                    # eerst de gebieden met data, in rijvolgorde
        props = {"code": code, "naam": meta["namen"][i], "ouder": meta["ouder"][i], "nbuurt": meta["nbuurt"][i]}
        for k in STATS:
            props[k] = meta["stats"][k][i]
        feats.append({"type": "Feature", "id": code, "properties": props, "geometry": geometrie(code)})
        gezien.add(code)
    for f in geo["features"]:                                   # dan kaartvlakken zonder data
        if f["c"] not in gezien:
            feats.append({"type": "Feature", "id": f["c"], "properties": {"code": f["c"]}, "geometry": geometrie(f["c"])})
    out = {"type": "FeatureCollection", "laag": laag, "features": feats}
    if geo.get("bbox"):
        x0, y0, x1, y1 = geo["bbox"]
        lon, lat = rd_naar_wgs84([x0, x1, x0, x1], [y0, y0, y1, y1])
        out["bbox"] = [round(float(min(lon)), 5), round(float(min(lat)), 5), round(float(max(lon)), 5), round(float(max(lat)), 5)]
    tekst = json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    pad = uit / "map" / ("%s.geojson.gz" % laag)
    pad.parent.mkdir(parents=True, exist_ok=True)
    schrijf_gz(pad, tekst)
    print("  map/%s.geojson: %d gebieden, %.1f MB (gz %.1f MB)"
          % (laag, len(feats), len(tekst) / 1e6, pad.stat().st_size / 1e6), flush=True)
    return meta["codes"]


# ------------------------------------------------------------------ reeksen
def rond4(a):
    """Afronden op 4 significante cijfers; NaN blijft NaN."""
    a = np.asarray(a, dtype=np.float64)
    uit = np.full(a.shape, np.nan)
    ok = np.isfinite(a) & (a != 0)
    uit[np.isfinite(a) & (a == 0)] = 0.0
    e = np.floor(np.log10(np.abs(a[ok]))).astype(int)
    v = a[ok]
    groot = e >= 3                                              # gehele getallen: exact via vermenigvuldigen
    r = np.empty_like(v)
    f = 10.0 ** (e[groot] - 3)
    r[groot] = np.rint(v[groot] / f) * f
    f = 10.0 ** (3 - e[~groot])
    r[~groot] = np.rint(v[~groot] * f) / f
    uit[ok] = r
    return uit


def json_reeks(a):
    s = ",".join(map(repr, rond4(a).tolist()))
    s = s.replace("nan", "null")
    s = ("," + s + ",").replace(".0,", ",")[1:-1]               # 12.0 -> 12
    return "[" + s + "]"


def schrijf_gz(pad, inhoud):
    tmp = pad.with_name(pad.name + ".tmp")
    with open(tmp, "wb") as fh, gzip.GzipFile(fileobj=fh, mode="wb", compresslevel=9, mtime=0, filename="") as gz:
        gz.write(inhoud)
    os.replace(tmp, pad)


def schrijf_reeksen(taak):
    data, uit, laag, n, rijen, codes = taak
    elk = np.memmap(data / ("%s_elk.f32" % laag), "<f4", "r", shape=(n, 2, ELK_N))
    gas = np.memmap(data / ("%s_gas.f32" % laag), "<f4", "r", shape=(n, GAS_N))
    for i, code in zip(rijen, codes):
        tekst = '{"code":%s,"af":%s,"inv":%s,"gas":%s}' % (
            json.dumps(code), json_reeks(elk[i, 0]), json_reeks(elk[i, 1]), json_reeks(gas[i]))
        schrijf_gz(uit / "series" / laag / ("%s.json.gz" % code), tekst.encode("ascii"))
    return len(rijen)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data", default=str(HERE / "data"), help="uitvoer van build_data.py")
    ap.add_argument("--uit", default=str(HERE / "site" / "data"), help="doelmap (wordt eerst leeggemaakt)")
    ap.add_argument("--lagen", default=",".join(LAGEN), help="komma-gescheiden, standaard alle")
    ap.add_argument("--processen", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    args = ap.parse_args()
    data, uit = Path(args.data), Path(args.uit)
    lagen = [l for l in args.lagen.split(",") if l]
    for l in lagen:
        if l not in LAGEN:
            sys.exit("Onbekende laag: %s" % l)
        for f in ("%s_meta.json" % l, "%s_elk.f32" % l, "%s_gas.f32" % l):
            if not (data / f).exists():
                sys.exit("Ontbreekt: %s (draai eerst build_data.py)" % (data / f))
    t0 = time.time()
    if set(lagen) == set(LAGEN) and uit.exists():
        shutil.rmtree(uit)
    uit.mkdir(parents=True, exist_ok=True)
    tijd = json.loads((data / "tijd.json").read_text(encoding="utf-8"))
    (uit / "time.json").write_text(json.dumps(tijd, ensure_ascii=False), encoding="utf-8")

    print("Kaart", flush=True)
    codes = {l: schrijf_kaart(data, uit, l) for l in lagen}

    print("Reeksen (%d processen)" % args.processen, flush=True)
    taken = []
    for l in lagen:
        d = uit / "series" / l
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        c, n = codes[l], len(codes[l])
        stuk = max(1, min(200, math.ceil(n / (args.processen * 4))))
        for s in range(0, n, stuk):
            taken.append((data, uit, l, n, list(range(s, min(n, s + stuk))), c[s:s + stuk]))
    klaar, totaal, volgende = 0, sum(len(t[4]) for t in taken), 0.1
    with ProcessPoolExecutor(args.processen) as ex:
        for k in ex.map(schrijf_reeksen, taken):
            klaar += k
            if klaar >= volgende * totaal or klaar == totaal:
                print("  %d / %d gebieden" % (klaar, totaal), flush=True)
                volgende += 0.1
    grootte = sum(p.stat().st_size for p in uit.rglob("*") if p.is_file())
    print("Klaar: %s, %.2f GB, %.0f s" % (uit, grootte / 1e9, time.time() - t0))


if __name__ == "__main__":
    main()
