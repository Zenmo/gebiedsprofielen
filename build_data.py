#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_data.py — zet de landelijke energiegebiedsprofielen klaar voor de NL-viewer.

Leest de twee landelijke downloads van data.partnersinenergie.nl en schrijft naar
./data (niet in git, ruim 4 GB):

  <laag>_elk.f32    float32 [n, 2, 35040]: afname en invoeding, kWh per kwartier
  <laag>_gas.f32    float32 [n, 8760]    : gasafname, m³ per uur
  <laag>_meta.json  codes, namen, bovenliggende gebieden en kerncijfers per gebied
  <laag>_geo.json   vereenvoudigde contouren (RD, hele meters, delta-gecodeerd)

voor de lagen buurt, gemeente, res (RES-regio) en provincie. Buurten komen uit de
bron; de andere lagen zijn de som van hun buurten, kwartier voor kwartier. De piek
van een gemeente is dus de gelijktijdige piek, niet de som van de buurtpieken.

Tijdas: de bron geeft Nederlandse kloktijd (met het label UTC). Hier staat elke
reeks op een doorlopende as: plaats i = 1-10-2025 00:00 lokale tijd + i kwartier
(gas: 1-10-2025 06:00 + i uur). Het dubbele 02:00-uur van 26-10-2025 krijgt twee
plaatsen, het ontbrekende uur van 29-3-2026 geen.

Koppeling: de bron noemt buurten bij naam (gemeente, wijk, buurt). Die worden
gekoppeld aan de CBS-indeling 2025 (buurten.gpkg van de CBS Wijk- en Buurtkaart, in
bron/cbs_wijkenbuurten/, + wijknamen via PDOK). Een buurt die niet koppelt telt wel mee in zijn gemeente, maar staat niet
op de buurtkaart.

Gebruik:
    python build_data.py                    # bronbestanden in ~/Downloads
    python build_data.py --src D:\\map
    python build_data.py --cbs D:\\cbs      # map met 2025/ en 2024/buurten.gpkg(.xz)
    python build_data.py --alleen-geo       # alleen contouren en indeling opnieuw

Nodig: numpy, pandas, pyarrow, shapely. Netwerk voor PDOK (één keer; daarna gecachet).
"""

import argparse
import json
import lzma
import re
import sqlite3
import unicodedata
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import shapely
from shapely.geometry import shape

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
# CBS Wijk- en Buurtkaart als GeoPackage: <cbs>/2025/buurten.gpkg en <cbs>/2024/buurten.gpkg.
# In git staan ze xz-gecomprimeerd in ./bron/cbs_wijkenbuurten (buurten.gpkg.xz); gpkg() pakt
# ze bij het eerste gebruik uit naast het .xz-bestand. Een andere map kan met --cbs.
CBS = HERE / "bron" / "cbs_wijkenbuurten"
RAW = CBS / "2025"
RAW24 = CBS / "2024"
WFS_WB = "https://service.pdok.nl/cbs/wijkenbuurten/2025/wfs/v1_0"
WFS_GI = "https://service.pdok.nl/cbs/gebiedsindelingen/2025/wfs/v1_0"

ELK_BRON = "RPT_ELK_BUURT_GEBIEDSPROFIELEN.snappy.parquet"
GAS_BRON = "RPT_GAS_BUURT_GEBIEDSPROFIELEN.snappy.parquet"
ELK_N, GAS_N = 35040, 8760
LAGEN = ["buurt", "gemeente", "res", "provincie"]
# Vereenvoudiging van de contouren in meters (RD).
TOL = {"buurt": 6, "gemeente": 25, "res": 60, "provincie": 80}
GI_LAAG = {"gemeente": "gemeente_gegeneraliseerd", "res": "regionale_energiestrategie_gegeneraliseerd",
           "provincie": "provincie_gegeneraliseerd"}


def ms(s):
    return int(np.datetime64(s, "ms").astype(np.int64))


ELK_START, GAS_START = ms("2025-10-01T00:00"), ms("2025-10-01T06:00")
TERUG, VOORUIT = ms("2025-10-26T02:00"), ms("2026-03-29T02:00")
UUR = 3600000
# Gasuren op de doorlopende as (plaats 0 = 1-10-2025 06:00 lokaal = 04:00 UTC).
_G0 = ms("2025-10-01T04:00")
_g = lambda utc: (ms(utc) - _G0) // UUR
SPRONG_A = slice(_g("2026-05-25T04:00"), _g("2026-06-01T04:00"))   # 25-5 t/m 31-5 (gasdagen)
SPRONG_B = slice(_g("2026-06-01T04:00"), _g("2026-06-08T04:00"))   # 1-6 t/m 7-6


# ---------------------------------------------------------------- PDOK / CBS

def wfs(url, laag, velden=None, geometrie=False):
    feats, start = [], 0
    while True:
        q = {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": laag,
             "outputFormat": "application/json", "count": "1000", "startIndex": str(start)}
        if velden and not geometrie:
            q["propertyName"] = ",".join(velden)
        req = urllib.request.Request(url + "?" + urllib.parse.urlencode(q), headers={"User-Agent": "python-urllib"})
        with urllib.request.urlopen(req, timeout=300) as r:
            got = json.load(r)["features"]
        feats += got
        if len(got) < 1000:
            return feats
        start += 1000


def gpkg_wkb(blob):
    """GeoPackage-geometrie -> WKB (kop van 8 bytes plus envelop overslaan)."""
    env = (blob[3] >> 1) & 7
    return bytes(blob[8 + {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[env]:])


def gpkg(map_):
    """Pad naar <map_>/buurten.gpkg; pakt buurten.gpkg.xz uit als alleen dat er is."""
    pad = Path(map_) / "buurten.gpkg"
    xz = pad.with_name(pad.name + ".xz")
    if not pad.exists() and xz.exists():
        print("  uitpakken: %s" % xz)
        tmp = pad.with_name(pad.name + ".tmp")
        with lzma.open(xz) as src, open(tmp, "wb") as dst:
            while True:
                blok = src.read(1 << 22)
                if not blok:
                    break
                dst.write(blok)
        tmp.replace(pad)
    return pad


def gpkg_tabel(con):
    return con.execute("select table_name from gpkg_contents where data_type = 'features'").fetchone()[0]


def indeling():
    """CBS-buurtindeling 2025 voor heel NL, met wijknamen. Gecachet in data/."""
    pad = DATA / "cbs_indeling_2025_nl.csv"
    if pad.exists():
        return pd.read_csv(pad, dtype=str)
    con = sqlite3.connect(gpkg(RAW))
    bu = pd.read_sql("select buurtcode, buurtnaam, wijkcode, gemeentecode, gemeentenaam from \"%s\" "
                     "where water != 'B'" % gpkg_tabel(con), con)
    wk = pd.DataFrame([f["properties"] for f in wfs(WFS_WB, "wijkenbuurten:wijken", ["wijkcode", "wijknaam"])])
    out = bu.merge(wk[["wijkcode", "wijknaam"]], on="wijkcode", how="left")
    out = out[["gemeentecode", "gemeentenaam", "wijkcode", "wijknaam", "buurtcode", "buurtnaam"]].sort_values("buurtcode")
    out.to_csv(pad, index=False, encoding="utf-8")
    print("  indeling: %d buurten, %d gemeenten" % (len(out), out.gemeentecode.nunique()))
    return out.astype(str)


def indeling_2024():
    """CBS-buurtindeling 2024 (codes en namen), voor bronbuurten die nog de oude indeling volgen."""
    con = sqlite3.connect(gpkg(RAW24))
    tab = gpkg_tabel(con)
    return pd.read_sql('select buurtcode, buurtnaam, gemeentecode, gemeentenaam from "%s" where water != \'B\'' % tab,
                       con).astype(str)


def gpkg_buurten(pad, waar):
    con = sqlite3.connect(pad)
    tab = gpkg_tabel(con)
    rows = con.execute('select geom, buurtcode, gemeentecode from "%s" where water != \'B\'' % tab).fetchall()
    rows = [r for r in rows if waar(r[2])]
    return [(r[1], g) for r, g in zip(rows, shapely.from_wkb([gpkg_wkb(r[0]) for r in rows]))]


def maak_buurtgeo(g24):
    """Buurtcontouren: indeling 2025, behalve gemeenten waarvan de bron nog de indeling 2024 volgt."""
    items = gpkg_buurten(gpkg(RAW), lambda g: g not in g24)
    if g24:
        items += gpkg_buurten(gpkg(RAW24), lambda g: g in g24)
    schrijf_geo("buurt", items)


def schrijf_geo(laag, items):
    tol = TOL[laag]
    feats, xs, ys = [], [], []
    for code, g in items:
        r = codeer(g, tol, (3 * tol) ** 2)
        if r:
            feats.append({"c": code, "r": r})
            b = g.bounds
            xs += [b[0], b[2]]
            ys += [b[1], b[3]]
    out = {"laag": laag, "bbox": [min(xs), min(ys), max(xs), max(ys)], "features": feats}
    pad = DATA / ("%s_geo.json" % laag)
    with open(pad, "w", encoding="utf-8") as fh:
        json.dump(out, fh, separators=(",", ":"))
    print("  %s_geo.json: %d vlakken, %.1f MB" % (laag, len(feats), pad.stat().st_size / 1048576))


def codeer(geom, tol, min_opp):
    """Geometrie -> lijst ringen, elk [x0, y0, dx1, dy1, ...] in hele meters."""
    g = shapely.simplify(geom, tol, preserve_topology=True)
    delen = [p for p in shapely.get_parts(g) if p.geom_type == "Polygon" and not p.is_empty]
    if len(delen) > 1:
        groot = [p for p in delen if p.area >= min_opp]
        delen = groot or [max(delen, key=lambda p: p.area)]
    ringen = []
    for p in delen:
        for ring in [p.exterior, *p.interiors]:
            xy = np.round(np.asarray(ring.coords)[:, :2]).astype(np.int64)
            keep = np.ones(len(xy), bool)
            keep[1:] = (np.diff(xy, axis=0) != 0).any(axis=1)
            xy = xy[keep]
            if len(xy) < 4:
                continue
            d = np.vstack([xy[:1], np.diff(xy, axis=0)])
            ringen.append(d.ravel().tolist())
    return ringen


def maak_geo(ind):
    """Contouren per laag en de indeling gemeente -> RES-regio en provincie."""
    DATA.mkdir(exist_ok=True)
    pad_lid = DATA / "gemeente_regio.csv"
    gi = {}
    for laag, wlaag in GI_LAAG.items():
        print("  PDOK: %s" % wlaag)
        feats = wfs(WFS_GI, "gebiedsindelingen:" + wlaag, geometrie=True)
        gi[laag] = [(f["properties"]["statcode"], f["properties"]["statnaam"], shape(f["geometry"])) for f in feats]

    # Gemeente -> RES-regio en provincie: punt binnen de gemeente in welk vlak.
    lid = []
    for code, naam, g in gi["gemeente"]:
        pt = g.representative_point()
        res = next((c for c, _, rg in gi["res"] if rg.contains(pt)), None)
        prov = next((c for c, _, pg in gi["provincie"] if pg.contains(pt)), None)
        lid.append({"gemeentecode": code, "gemeentenaam": naam, "res": res, "provincie": prov})
    lid = pd.DataFrame(lid)
    if lid[["res", "provincie"]].isna().any().any():
        print("  LET OP: gemeenten zonder RES/provincie:", lid[lid.isna().any(axis=1)].gemeentenaam.tolist())
    lid.to_csv(pad_lid, index=False, encoding="utf-8")
    namen = {laag: {c: n for c, n, _ in gi[laag]} for laag in ("res", "provincie")}
    with open(DATA / "regionamen.json", "w", encoding="utf-8") as fh:
        json.dump(namen, fh, ensure_ascii=False)

    # Buurten komen in maak_buurtgeo, als bekend is welke gemeenten de indeling 2024 volgen.
    for laag in ("gemeente", "res", "provincie"):
        schrijf_geo(laag, [(c, g) for c, _, g in gi[laag]])
    return lid, namen


# ---------------------------------------------------------------- profielen

def lees(pad, kols, start, stap_min, n):
    """Landelijk parquet -> (sleutels, [array per kolom]) op de doorlopende tijdas."""
    pf = pq.ParquetFile(pad)
    stap = stap_min * 60000
    per_uur = 60 // stap_min
    cap = 16000
    arrs = [np.full((cap, n), np.nan, np.float32) for _ in kols]
    gezien = np.zeros((cap, per_uur), np.uint8)
    sleutels = {}
    buiten = 0
    t0 = time.time()
    for i in range(pf.metadata.num_row_groups):
        t = pf.read_row_group(i, columns=["Datumtijd", "Gemeente", "Wijk", "Buurt"] + kols)
        key = pc.binary_join_element_wise(t["Gemeente"], t["Wijk"], t["Buurt"], "|").combine_chunks()
        d = pc.dictionary_encode(key)
        lut = np.array([sleutels.setdefault(k, len(sleutels)) for k in d.dictionary.to_pylist()], np.int64)
        if len(sleutels) > cap:
            raise SystemExit("Meer dan %d buurten; verhoog cap." % cap)
        rij = lut[d.indices.to_numpy()]
        klok = t["Datumtijd"].combine_chunks().cast(pa.int64()).to_numpy()
        s = (klok - start) // stap
        s += np.where(klok >= TERUG + UUR, per_uur, 0) - np.where(klok >= VOORUIT + UUR, per_uur, 0)
        dub = np.nonzero((klok >= TERUG) & (klok < TERUG + UUR))[0]
        for j in dub:                      # tweede keer 02:xx op 26-10 -> een uur later op de as
            r, q = rij[j], (klok[j] - TERUG) // stap
            if gezien[r, q]:
                s[j] += per_uur
            gezien[r, q] += 1
        ok = (s >= 0) & (s < n)
        buiten += int((~ok).sum())
        for a, k in zip(arrs, kols):
            v = t[k].combine_chunks().to_numpy(zero_copy_only=False).astype(np.float32)
            a[rij[ok], s[ok]] = v[ok]
        if i % 25 == 0 or i == pf.metadata.num_row_groups - 1:
            print("\r  %s: rijgroep %d/%d, %d buurten, %.0f s" % (pad.name[:7], i + 1, pf.metadata.num_row_groups,
                                                                  len(sleutels), time.time() - t0), end="", flush=True)
    print()
    if buiten:
        print("  LET OP: %d waarden buiten de tijdas" % buiten)
    nb = len(sleutels)
    return list(sleutels), [a[:nb] for a in arrs]


def norm(s):
    """Naam zonder accenten, apostrofs, spaties en kapotte tekens: "'t Spikkert" == "�t Spikkert"."""
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^0-9a-z]", "", s)


def koppel(sleutels, ind):
    """(gemeente|wijk|buurt) -> (gemeentecode, buurtcode of None).

    Eerst exact op gemeente + wijk + buurt, dan hetzelfde met genormaliseerde namen,
    dan op gemeente + buurt als die combinatie maar één keer voorkomt.
    """
    drie = {(r.gemeentenaam, r.wijknaam, r.buurtnaam): r.buurtcode for r in ind.itertuples()}
    drie_n = {(norm(r.gemeentenaam), norm(r.wijknaam), norm(r.buurtnaam)): r.buurtcode for r in ind.itertuples()}
    twee = {}
    for r in ind.itertuples():
        twee.setdefault((norm(r.gemeentenaam), norm(r.buurtnaam)), []).append(r.buurtcode)
    gem = dict(zip(ind.gemeentenaam, ind.gemeentecode))
    gem_n = {norm(k): v for k, v in gem.items()}
    uit = []
    for k in sleutels:
        g, w, b = k.split("|", 2)
        code = drie.get((g, w, b)) or drie_n.get((norm(g), norm(w), norm(b)))
        if code is None:
            l = twee.get((norm(g), norm(b)))
            code = l[0] if l and len(l) == 1 else None
        uit.append((gem.get(g) or gem_n.get(norm(g)), code))
    return uit


def koppel_2024(lijsten, ind24, codes25):
    """Vangnet met de CBS-indeling 2024 voor wat niet op 2025 koppelt.

    lijsten: [(sleutels, koppeling)] voor ELK en GAS. Een buurt die in 2024 een code
    heeft die ook in 2025 bestaat, is alleen hernoemd: die code telt gewoon. Een code
    die in 2025 niet meer bestaat betekent dat de bron voor die gemeente de oude
    indeling volgt; dan krijgt de hele gemeente codes en contouren van 2024.
    Geeft de bijgewerkte koppelingen en de set gemeentecodes met indeling 2024.
    """
    paar = {}
    for r in ind24.itertuples():
        paar.setdefault((norm(r.gemeentenaam), norm(r.buurtnaam)), []).append(r.buurtcode)

    def c24(s):
        g, _, b = s.split("|", 2)
        l = paar.get((norm(g), norm(b)))
        return l[0] if l and len(l) == 1 else None

    g24, uit, hernoemd = set(), [], 0
    for sleutels, k in lijsten:
        k = list(k)
        for i, (s, (g, b)) in enumerate(zip(sleutels, k)):
            if b is None and g:
                c = c24(s)
                if c and c in codes25:
                    k[i] = (g, c)
                    hernoemd += 1
                elif c:
                    g24.add(g)
        uit.append(k)
    for (sleutels, _), k in zip(lijsten, uit):
        for i, (s, (g, b)) in enumerate(zip(sleutels, k)):
            if g in g24:
                k[i] = (g, c24(s) or b)
    print("  indeling 2024: %d hernoemde buurten gekoppeld; %d gemeenten volgen in de bron nog de indeling 2024"
          % (hernoemd, len(g24)))
    return uit, g24


def som(arr, groepen):
    """Rijen optellen per groep; een groep zonder enige waarde blijft leeg."""
    uit = np.full((len(groepen),) + arr.shape[1:], np.nan, np.float32)
    for i, rijen in enumerate(groepen):
        sub = arr[rijen]
        if np.isfinite(sub).any():
            uit[i] = np.nansum(sub, axis=0, dtype=np.float64)
    return uit


def kerncijfers(af, inv, gas):
    def r(x, nd=1):
        return [None if not np.isfinite(v) else round(float(v), nd) for v in x]
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            leeg_e = ~np.isfinite(af).any(axis=1)
            leeg_g = ~np.isfinite(gas).any(axis=1)
            net = np.nan_to_num(af) - np.nan_to_num(inv)
            k = {
                "af": np.nansum(af, axis=1, dtype=np.float64) / 1000,            # MWh
                "inv": np.nansum(inv, axis=1, dtype=np.float64) / 1000,          # MWh
                "net": net.sum(axis=1, dtype=np.float64) / 1000,                  # MWh
                "afp": np.nanmax(af, axis=1) * 4,                                 # kW
                "invp": np.nanmax(inv, axis=1) * 4,                               # kW
                "netp": net.max(axis=1) * 4,                                      # kW
                "netm": net.min(axis=1) * 4,                                      # kW (negatief = terug)
                "gas": np.nansum(gas, axis=1, dtype=np.float64),                  # m³
                "gasp": np.nanmax(gas, axis=1),                                   # m³/u
                "dek_e": np.isfinite(af).mean(axis=1),
                "dek_g": np.isfinite(gas).mean(axis=1),
                # Sprong in de bron op gasdag 1-6-2026 06:00: gemiddelde laatste week mei
                # gedeeld door eerste week juni. Rond 1 bij een gewone buurt; veel groter
                # waar het grootverbruik vóór juni niet klopt (zie README).
                "gsprong": np.nanmean(gas[:, SPRONG_A], axis=1) / np.nanmean(gas[:, SPRONG_B], axis=1),
            }
    k["gsprong"][~np.isfinite(k["gsprong"])] = np.nan
    for x in ("af", "inv", "net", "afp", "invp", "netp", "netm", "dek_e"):
        k[x][leeg_e] = np.nan
    for x in ("gas", "gasp", "dek_g", "gsprong"):
        k[x][leeg_g] = np.nan
    return {x: r(v, 3 if x.startswith("dek") else 2 if x == "gsprong" else 1) for x, v in k.items()}


def schrijf(laag, codes, namen, ouder, af, inv, gas, nbuurt):
    e = np.stack([af, inv], axis=1).astype("<f4")
    e.tofile(DATA / ("%s_elk.f32" % laag))
    gas.astype("<f4").tofile(DATA / ("%s_gas.f32" % laag))
    meta = {"laag": laag, "codes": codes, "namen": namen, "ouder": ouder, "nbuurt": nbuurt,
            "stats": kerncijfers(af, inv, gas)}
    with open(DATA / ("%s_meta.json" % laag), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, separators=(",", ":"))
    print("  %-9s %5d gebieden" % (laag, len(codes)))


def maak_nl():
    """Heel Nederland = som van alle gemeenten (dus inclusief niet-gekoppelde buurten)."""
    m = json.loads((DATA / "gemeente_meta.json").read_text(encoding="utf-8"))
    n = len(m["codes"])
    e = np.fromfile(DATA / "gemeente_elk.f32", "<f4").reshape(n, 2, ELK_N)
    g = np.fromfile(DATA / "gemeente_gas.f32", "<f4").reshape(n, GAS_N)
    tot = lambda a: np.nansum(a, axis=0, dtype=np.float64)[None].astype(np.float32)
    schrijf("nl", ["NL"], ["Nederland"], ["%d gemeenten" % n], tot(e[:, 0]), tot(e[:, 1]), tot(g),
            [int(sum(m["nbuurt"]))])


def maak_profielen(src, ind, lid, rnamen):
    sl_e, (af, inv) = lees(src / ELK_BRON, ["Verbruik afname (KWH)", "Verbruik invoeding (KWH)"],
                           ELK_START, 15, ELK_N)
    sl_g, (gas,) = lees(src / GAS_BRON, ["Verbruik afname (M3)"], GAS_START, 60, GAS_N)

    # Eén rij per (gemeentecode, buurtcode) over ELK en GAS samen.
    k_e, k_g = koppel(sl_e, ind), koppel(sl_g, ind)
    ind24 = indeling_2024()
    (k_e, k_g), g24 = koppel_2024([(sl_e, k_e), (sl_g, k_g)], ind24, set(ind.buurtcode))
    (DATA / "gemeenten_indeling_2024.json").write_text(json.dumps(sorted(g24)), encoding="utf-8")
    maak_buurtgeo(g24)
    for naam, sl, k in (("ELK", sl_e, k_e), ("GAS", sl_g, k_g)):
        geen_gem = sorted({s.split("|")[0] for s, (g, _) in zip(sl, k) if g is None})
        geen_bu = sum(1 for g, b in k if g and b is None)
        print("  %s: %d buurten, %d niet gekoppeld aan een buurtcode, gemeente onbekend: %s"
              % (naam, len(sl), geen_bu, geen_gem or "-"))
    mis = sorted({s for sl, k in ((sl_e, k_e), (sl_g, k_g)) for s, (g, b) in zip(sl, k) if b is None})
    pd.DataFrame([s.split("|", 2) for s in mis], columns=["Gemeente", "Wijk", "Buurt"]).to_csv(
        DATA / "niet_gekoppeld.csv", index=False, encoding="utf-8")

    bnaam = dict(zip(ind.buurtcode, ind.buurtnaam))
    gnaam = dict(zip(ind.gemeentecode, ind.gemeentenaam))
    b2g = dict(zip(ind.buurtcode, ind.gemeentecode))
    sub24 = ind24[ind24.gemeentecode.isin(g24)]
    bnaam.update(zip(sub24.buurtcode, sub24.buurtnaam))
    b2g.update(zip(sub24.buurtcode, sub24.gemeentecode))
    g2r = dict(zip(lid.gemeentecode, lid.res))
    g2p = dict(zip(lid.gemeentecode, lid.provincie))

    def groepen(sleutelfunctie):
        """Per laagcode de rijen in ELK en in GAS."""
        ge, gg = {}, {}
        for i, (g, b) in enumerate(k_e):
            c = sleutelfunctie(g, b)
            if c:
                ge.setdefault(c, []).append(i)
        for i, (g, b) in enumerate(k_g):
            c = sleutelfunctie(g, b)
            if c:
                gg.setdefault(c, []).append(i)
        codes = sorted(set(ge) | set(gg))
        return codes, [ge.get(c, []) for c in codes], [gg.get(c, []) for c in codes]

    lagen = {
        "buurt": lambda g, b: b,
        "gemeente": lambda g, b: g,
        "res": lambda g, b: g2r.get(g) if g else None,
        "provincie": lambda g, b: g2p.get(g) if g else None,
    }
    for laag, f in lagen.items():
        codes, re, rg = groepen(f)
        a1, a2, a3 = som(af, re), som(inv, re), som(gas, rg)
        nb = [max(len(x), len(y)) for x, y in zip(re, rg)]
        if laag == "buurt":
            namen = [bnaam.get(c, c) for c in codes]
            ouder = [gnaam.get(b2g.get(c), "") + (" · CBS-indeling 2024" if b2g.get(c) in g24 else "")
                     for c in codes]
        elif laag == "gemeente":
            namen = [gnaam.get(c, c) for c in codes]
            ouder = ["%s · %s" % (rnamen["res"].get(g2r.get(c), "?"), rnamen["provincie"].get(g2p.get(c), "?"))
                     for c in codes]
        else:
            namen = [rnamen[laag].get(c, c) for c in codes]
            ouder = ["" for _ in codes]
        schrijf(laag, codes, namen, ouder, a1, a2, a3, nb)
    maak_nl()

    with open(DATA / "tijd.json", "w", encoding="utf-8") as fh:
        json.dump({"elk": {"start_utc": "2025-09-30T22:00:00Z", "stap_min": 15, "n": ELK_N},
                   "gas": {"start_utc": "2025-10-01T04:00:00Z", "stap_min": 60, "n": GAS_N},
                   "bron": "Energiegebiedsprofielen per buurt, data.partnersinenergie.nl",
                   "gebouwd": time.strftime("%Y-%m-%d")}, fh)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--src", default=str(Path.home() / "Downloads"), help="map met de twee RPT_*-parquetbestanden")
    ap.add_argument("--cbs", default=str(CBS), help="map met 2025/ en 2024/buurten.gpkg of buurten.gpkg.xz (CBS Wijk- en Buurtkaart)")
    ap.add_argument("--alleen-geo", action="store_true", help="alleen indeling en contouren")
    ap.add_argument("--alleen-nl", action="store_true", help="alleen het NL-totaal uit de gemeenten opnieuw")
    args = ap.parse_args()
    global RAW, RAW24
    RAW, RAW24 = Path(args.cbs) / "2025", Path(args.cbs) / "2024"
    if args.alleen_nl:
        maak_nl()
        return
    src = Path(args.src)
    if not args.alleen_geo:
        for f in (ELK_BRON, GAS_BRON):
            if not (src / f).exists():
                sys.exit("Ontbreekt: %s" % (src / f))
    for m in (RAW, RAW24):
        if not any((m / f).exists() for f in ("buurten.gpkg", "buurten.gpkg.xz")):
            sys.exit("Ontbreekt: %s (zie README, 'CBS-buurtgrenzen'; of geef --cbs)" % (m / "buurten.gpkg(.xz)"))
    DATA.mkdir(exist_ok=True)
    print("Indeling en contouren")
    ind = indeling()
    lid, rnamen = maak_geo(ind)
    if args.alleen_geo:
        p24 = DATA / "gemeenten_indeling_2024.json"
        maak_buurtgeo(set(json.loads(p24.read_text(encoding="utf-8"))) if p24.exists() else set())
    else:
        print("Profielen")
        maak_profielen(src, ind, lid, rnamen)
    print("Klaar: %s" % DATA)


if __name__ == "__main__":
    main()
