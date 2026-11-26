#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
slank_gpkg.py — maak van een volledige CBS-buurtenkaart (GeoPackage) de slanke,
xz-gecomprimeerde versie die in bron/cbs_wijkenbuurten/<jaar>/ staat.

    python bron/slank_gpkg.py <volledig buurten.gpkg> bron/cbs_wijkenbuurten/2025/buurten.gpkg.xz

Houdt de geometrie ongewijzigd en alleen de kolommen die build_data.py gebruikt
(buurtcode, buurtnaam, wijkcode, gemeentecode, gemeentenaam, water). Het resultaat is
een geldige GeoPackage met één featuretabel `buurten` (zonder ruimtelijke index).
De volledige kaart komt van de PDOK-WFS, zie bron/cbs_wijkenbuurten/README.md.
"""

import lzma
import os
import sqlite3
import sys
import tempfile

KOL = ["buurtcode", "buurtnaam", "wijkcode", "gemeentecode", "gemeentenaam", "water"]


def slank(bron, doel_xz):
    s = sqlite3.connect(bron)
    tab, = s.execute("select table_name from gpkg_contents where data_type = 'features'").fetchone()
    fd, tmp = tempfile.mkstemp(suffix=".gpkg")
    os.close(fd)
    os.remove(tmp)
    d = sqlite3.connect(tmp)
    d.execute("pragma application_id = 1196444487")  # 'GPKG'
    d.execute("pragma user_version = 10400")
    for t in ("gpkg_spatial_ref_sys", "gpkg_contents", "gpkg_geometry_columns"):
        d.execute(s.execute("select sql from sqlite_master where name = ?", (t,)).fetchone()[0])
    d.executemany("insert into gpkg_spatial_ref_sys values (?,?,?,?,?,?)",
                  s.execute("select * from gpkg_spatial_ref_sys").fetchall())
    c = list(s.execute("select * from gpkg_contents where table_name = ?", (tab,)).fetchone())
    c[0], c[2] = "buurten", "buurten"
    d.execute("insert into gpkg_contents values (%s)" % ",".join("?" * len(c)), c)
    g = list(s.execute("select * from gpkg_geometry_columns where table_name = ?", (tab,)).fetchone())
    g[0] = "buurten"
    d.execute("insert into gpkg_geometry_columns values (%s)" % ",".join("?" * len(g)), g)
    d.execute("create table buurten (fid INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, geom MULTIPOLYGON, %s)"
              % ", ".join("%s TEXT" % k for k in KOL))
    d.executemany("insert into buurten values (%s)" % ",".join("?" * (2 + len(KOL))),
                  s.execute('select fid, geom, %s from "%s" order by fid' % (", ".join(KOL), tab)).fetchall())
    d.commit()
    d.execute("vacuum")
    d.close()
    with open(tmp, "rb") as fh:
        raw = fh.read()
    os.remove(tmp)
    with open(doel_xz, "wb") as fh:
        fh.write(lzma.compress(raw, preset=9 | lzma.PRESET_EXTREME))
    print("%s: %.1f MB -> %.1f MB xz" % (doel_xz, len(raw) / 1e6, os.path.getsize(doel_xz) / 1e6))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    slank(sys.argv[1], sys.argv[2])
