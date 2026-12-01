"""Screenshots van de viewer per gebied en weergave, samengevoegd tot één pdf.

Vereist: serve.py draait (standaard http://127.0.0.1:8766), Microsoft Edge of Chrome, en de Python-pakketten
Pillow en websockets.

    python maak_pdf.py
    python maak_pdf.py --gebied buurt:BU05050800 --gebied gemeente:GM0505 --uit pdf/dordrecht.pdf

Eerst kaarten van heel Nederland: per laag (provincies, RES-regio's, gemeenten, buurten) vijf kleuringen,
met in het paneel het NL-totaal (overslaan met --zonder-nl). Dan per gebied zes pagina's: elektriciteit en
gas, elk als uurprofiel over het hele jaar, dagpiek en belastingduurkromme. De kaart is ingezoomd op het
gebied en gekleurd naar de bijbehorende maat.
"""
import argparse
import base64
import datetime as dt
import json
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from websockets.sync.client import connect

HIER = Path(__file__).resolve().parent
LAAGNAAM = {"buurt": "Buurt", "gemeente": "Gemeente", "res": "RES-regio", "provincie": "Provincie"}
STANDAARD = ["buurt:BU05050800", "gemeente:GM0505", "res:ES18", "provincie:PV28"]
MARGE = {"buurt": 3.0, "gemeente": 1.2, "res": 1.0, "provincie": 0.5}   # ruimte rond het gebied op de kaart

# (profiel, weergave, kaartkleur, kaartmaat, titel)
WEERGAVEN = [
    ("elk", "uur", "af", "jaar", "Elektriciteit · uurprofiel hele jaar (afname boven, invoeding onder de nul)"),
    ("elk", "dpiek", "af", "piek", "Elektriciteit · dagpiek (hoogste kwartier per dag)"),
    ("elk", "ldc", "inv", "piek", "Elektriciteit · belastingduurkromme"),
    ("gas", "uur", "gas", "jaar", "Gas · uurprofiel hele jaar"),
    ("gas", "dpiek", "gas", "piek", "Gas · dagpiek (hoogste uur per dag)"),
    ("gas", "ldc", "gas", "piek", "Gas · belastingduurkromme"),
]
KAART = {("af", "jaar"): "kaart: jaarafname elektriciteit", ("af", "piek"): "kaart: piek afname elektriciteit",
         ("inv", "jaar"): "kaart: jaarinvoeding elektriciteit", ("inv", "piek"): "kaart: piek invoeding elektriciteit",
         ("gas", "jaar"): "kaart: gas per jaar", ("gas", "piek"): "kaart: piek gas"}

# Heel Nederland: per kaartlaag vijf kleuringen, met in het paneel het NL-totaal
NL_LAGEN = [("provincie", "provincies"), ("res", "RES-regio's"), ("gemeente", "gemeenten"), ("buurt", "buurten")]
NL_KAARTEN = [
    ("af", "jaar", "elk", "uur", "Elektriciteit · uurprofiel hele jaar"),
    ("af", "piek", "elk", "dpiek", "Elektriciteit · dagpiek"),
    ("inv", "jaar", "elk", "ldc", "Elektriciteit · belastingduurkromme"),
    ("gas", "jaar", "gas", "uur", "Gas · uurprofiel hele jaar"),
    ("gas", "piek", "gas", "dpiek", "Gas · dagpiek"),
]

A4 = (3508, 2480)   # liggend, 300 dpi


def browser():
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if Path(p).exists():
            return p
    for naam in ("msedge", "google-chrome", "chromium", "chrome"):
        if shutil.which(naam):
            return shutil.which(naam)
    raise SystemExit("Geen Edge of Chrome gevonden.")


def font(grootte, vet=False):
    for naam in (("segoeuib.ttf", "arialbd.ttf") if vet else ("segoeui.ttf", "arial.ttf")):
        try:
            return ImageFont.truetype(naam, grootte)
        except OSError:
            pass
    return ImageFont.load_default()


def kaart_leeg(png):
    """Een kaart die (nog) niet getekend is, is één egale kleur."""
    with Image.open(png) as im:
        w, h = im.size
        vlak = im.convert("RGB").crop((int(w * .2), int(h * .1), int(w * .62), int(h * .75)))
        return len(vlak.getcolors(1 << 22) or []) < 50


class Browser:
    """Headless Edge/Chrome via het DevTools-protocol: pagina openen, in echte tijd wachten tot kaart en
    profiel klaar zijn, dan vastleggen. (--screenshot met --virtual-time-budget miste soms de kaart.)"""

    def __init__(self, exe, profiel, breedte, hoogte, schaal):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            poort = s.getsockname()[1]
        self.proc = subprocess.Popen([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                                      f"--remote-debugging-port={poort}", f"--user-data-dir={profiel}",
                                      "--no-first-run", "about:blank"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ws = None
        for _ in range(100):
            try:
                doelen = json.load(urllib.request.urlopen(f"http://127.0.0.1:{poort}/json/list", timeout=2))
                ws = next(d["webSocketDebuggerUrl"] for d in doelen if d.get("type") == "page")
                break
            except Exception:
                time.sleep(0.2)
        if not ws:
            self.sluit()
            raise SystemExit("Kon geen verbinding maken met de headless browser.")
        self.ws = connect(ws, max_size=None, open_timeout=20).__enter__()
        self.nr = 0
        self.cmd("Page.enable")
        self.cmd("Emulation.setDeviceMetricsOverride", width=breedte, height=hoogte,
                 deviceScaleFactor=schaal, mobile=False)

    def cmd(self, methode, **params):
        self.nr += 1
        self.ws.send(json.dumps({"id": self.nr, "method": methode, "params": params}))
        while True:
            r = json.loads(self.ws.recv(timeout=120))
            if r.get("id") == self.nr:
                if "error" in r:
                    raise RuntimeError(f"{methode}: {r['error']}")
                return r.get("result", {})

    def js(self, expr):
        return self.cmd("Runtime.evaluate", expression=expr, returnByValue=True).get("result", {}).get("value")

    def schiet(self, url, doel, uit, pogingen=4):
        for poging in range(pogingen):
            self.cmd("Page.navigate", url="about:blank")
            self.cmd("Page.navigate", url=url)
            t0 = time.time()
            while self.js("document.documentElement.dataset.profiel || ''") != doel:
                if time.time() - t0 > 60:
                    raise SystemExit(f"Viewer werd niet klaar voor {url}")
                time.sleep(0.2)
            time.sleep(0.8 + poging)          # laatste tekenbeurt van kaart en grafiek
            png = base64.b64decode(self.cmd("Page.captureScreenshot", format="png")["data"])
            uit.write_bytes(png)
            if not kaart_leeg(uit):
                return
        print(f"     let op: kaart bleef leeg na {pogingen} pogingen ({url})")

    def sluit(self):
        try:
            self.ws.close()
        except Exception:
            pass
        self.proc.terminate()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def pagina(img, kop, sub, voet):
    p = Image.new("RGB", A4, "white")
    d = ImageDraw.Draw(p)
    m = 110
    d.text((m, 80), kop, font=font(64, True), fill="#1a1a1a")
    d.text((m, 175), sub, font=font(40), fill="#555555")
    ruimte = (A4[0] - 2 * m, A4[1] - 290 - 110)
    img = img.copy()
    img.thumbnail(ruimte, Image.LANCZOS)
    x, y = (A4[0] - img.width) // 2, 270
    p.paste(img, (x, y))
    d.rectangle([x - 1, y - 1, x + img.width, y + img.height], outline="#d0d0d0", width=2)
    d.text((m, A4[1] - 90), voet, font=font(30), fill="#888888")
    return p


def voorblad(gebieden, met_nl, datum):
    p = Image.new("RGB", A4, "white")
    d = ImageDraw.Draw(p)
    m = 220
    d.text((m, 300), "Energiegebiedsprofielen", font=font(120, True), fill="#1a1a1a")
    d.text((m, 470), "Voorbeelden uit de viewer: elektriciteit en gas per buurt, gemeente, RES-regio en provincie",
           font=font(52), fill="#444444")
    y = 640
    if met_nl:
        d.text((m, y), "•  Heel Nederland: kaarten per provincie, RES-regio, gemeente en buurt, met het NL-totaal",
               font=font(48), fill="#1a1a1a")
        y += 80
    for laag, code, naam in gebieden:
        d.text((m, y), f"•  {LAAGNAAM[laag]}: {naam} ({code})", font=font(48), fill="#1a1a1a")
        y += 80
    y += 60
    regels = [
        "Heel Nederland: per laag vijf kaartkleuringen (afname, piek, invoeding, gas, piek gas); het paneel toont het NL-totaal.",
        "Per gebied zes weergaven: uurprofiel over het hele jaar, dagpiek en belastingduurkromme, voor elektriciteit en gas.",
        "Elektriciteit: afname boven de nul, invoeding onder de nul. Gas in m³ per uur.",
        "Bron: Energiegebiedsprofielen per buurt van de netbeheerders (data.partnersinenergie.nl), 1 okt 2025 – 30 sep 2026.",
        "Grootverbruik is gemeten. Kleinverbruik: jaarvolume per aansluiting × profielfracties van het netgebied (dagvorm niet lokaal gemeten).",
        "Gemeenten, RES-regio's en provincies zijn de som van hun buurten per kwartier; hun piek is de gelijktijdige piek.",
        "Let op: gas vóór 1 juni 2026 is in buurten met veel grootverbruik in de bron te hoog (sprong op gasdag 1 juni).",
        "Waar dat speelt staat in het paneel een waarschuwing en in de grafiek een gestippelde lijn.",
    ]
    for r in regels:
        d.text((m, y), r, font=font(38), fill="#444444")
        y += 62
    d.text((m, A4[1] - 200), f"Gemaakt op {datum} met maak_pdf.py (github.com/Zenmo/gebiedsprofielen)", font=font(32), fill="#888888")
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gebied", action="append", help="laag:code, bijv. gemeente:GM0505 (mag vaker)")
    ap.add_argument("--url", default="http://127.0.0.1:8766/")
    ap.add_argument("--uit", default=str(HIER / "pdf" / "gebiedsprofielen_voorbeelden.pdf"))
    ap.add_argument("--breedte", type=int, default=1600)
    ap.add_argument("--hoogte", type=int, default=1000)
    ap.add_argument("--schaal", type=float, default=2.0, help="pixeldichtheid van de screenshots")
    ap.add_argument("--zonder-nl", action="store_true", help="geen kaarten van heel Nederland")
    a = ap.parse_args()

    gebieden = []
    for g in a.gebied or STANDAARD:
        laag, code = g.split(":", 1)
        if laag not in LAAGNAAM:
            raise SystemExit(f"Onbekende laag {laag}; kies uit {', '.join(LAAGNAAM)}")
        meta = json.load(open(HIER / "data" / f"{laag}_meta.json", encoding="utf-8"))
        if code not in meta["codes"]:
            raise SystemExit(f"{code} staat niet in de laag {laag}")
        i = meta["codes"].index(code)
        naam = meta["namen"][i] + (f" ({meta['ouder'][i]})" if meta["ouder"][i] else "")
        gebieden.append((laag, code, naam))

    exe = browser()
    datum = dt.date.today().strftime("%d-%m-%Y")
    paginas = [voorblad(gebieden, not a.zonder_nl, datum)]

    # (url, klaar-signaal, kop, ondertitel, voet)
    taken = []
    if not a.zonder_nl:
        for laag, mv in NL_LAGEN:
            for kleur, maat, prof, weerg, titel in NL_KAARTEN:
                taken.append((f"{a.url}#nl/NL?k={kleur}&m={maat}&p={prof}&r=afinv&e=m3&w={weerg}&l={laag}", "nl/NL",
                              f"Heel Nederland · {mv}",
                              f"{KAART[(kleur, maat)][0].upper()}{KAART[(kleur, maat)][1:]} per {LAAGNAAM[laag].lower()}"
                              f"   ·   paneel: NL-totaal, {titel[0].lower()}{titel[1:]}",
                              f"NL   ·   {a.url}#nl/NL?…&w={weerg}&l={laag}   ·   {datum}"))
    for laag, code, naam in gebieden:
        for prof, weerg, kleur, maat, titel in WEERGAVEN:
            taken.append((f"{a.url}#{laag}/{code}?k={kleur}&m={maat}&p={prof}&r=afinv&e=m3&w={weerg}&z={MARGE[laag]}",
                          f"{laag}/{code}", f"{LAAGNAAM[laag]} {naam}", f"{titel}   ·   {KAART[(kleur, maat)]}",
                          f"{code}   ·   {a.url}#{laag}/{code}?…&w={weerg}   ·   {datum}"))
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        br = Browser(exe, tmp / "profiel", a.breedte, a.hoogte, a.schaal)
        try:
            for n, (url, klaar, kop, sub, voet) in enumerate(taken, 1):
                png = tmp / f"{n:03d}.png"
                br.schiet(url, klaar, png)
                print(f"{n:3d}/{len(taken)}  {kop:<45} {sub[:70]}")
                with Image.open(png) as im:
                    paginas.append(pagina(im.convert("RGB"), kop, sub, voet))
        finally:
            br.sluit()
    uit = Path(a.uit)
    uit.parent.mkdir(parents=True, exist_ok=True)
    paginas[0].save(uit, save_all=True, append_images=paginas[1:], resolution=300, quality=88)
    print(f"{len(paginas)} pagina's -> {uit}")


if __name__ == "__main__":
    main()
