# Energiegebiedsprofielen — viewer voor heel Nederland

Een lokale webpagina met een kaart van Nederland. Kies een laag (buurten,
gemeenten, RES-regio's of provincies), kleur de kaart naar jaarverbruik of piek,
en klik op een gebied om de profielen te zien: kwartier- of uurwaarden,
daggemiddelde, dagpiek of belastingduurkromme. Dat kan voor elektriciteit (afname
boven de nul en invoeding eronder, of netto) en voor gas. Zonder selectie, na een
klik naast de kaart of met Esc toont het paneel het totaal van heel Nederland.

Bron: de landelijke **Energiegebiedsprofielen** per buurt van de netbeheerders
(<https://data.partnersinenergie.nl/producten/energiegebiedsprofielen>), periode
1-10-2025 t/m 30-9-2026. Wat daarin gemeten en wat berekend is staat in de repo
Zenmo/Drechtsteden_RES, in
`Zenmo-ZERO-Drechtsteden/data_Drechtsteden/data_drechtsteden/gebiedsprofielen/README.md`.

Deze viewer komt uit die repo (map `gebiedsprofielen_nl/`) en staat hier apart, zodat hij
als website gepubliceerd kan worden op <https://gebiedsprofielen.lux.energy>.

## Starten

Eenmalig de data klaarzetten (ongeveer 3 minuten, ruim 4 GB in `data/`, niet in git):

```
python build_data.py                  # zoekt de twee RPT_*-bestanden in ~/Downloads
python build_data.py --src D:\map     # of ergens anders
python build_data.py --cbs D:\cbs     # CBS-buurtgrenzen ergens anders dan bron/cbs_wijkenbuurten
```

Daarna elke keer:

```
python serve.py                       # http://127.0.0.1:8766
```

Nodig: Python met `numpy`, `pandas`, `pyarrow` en `shapely`. `build_data.py` haalt
één keer de wijknamen en de contouren van gemeenten, RES-regio's en provincies op bij
PDOK (CBS-gebiedsindelingen 2025); de buurtcontouren komen uit de CBS-buurtgrenzen
hieronder.

### CBS-buurtgrenzen

`build_data.py` heeft de CBS Wijk- en Buurtkaart van 2025 en 2024 nodig als GeoPackage, laag
`buurten`, in `bron/cbs_wijkenbuurten/2025/buurten.gpkg` en `bron/cbs_wijkenbuurten/2024/buurten.gpkg`
(niet in git; een andere map kan met `--cbs`). Bron: de PDOK-WFS
`https://service.pdok.nl/cbs/wijkenbuurten/<jaar>/wfs/v1_0`, featuretype
`wijkenbuurten:buurten`. Die WFS geeft maximaal 1000 features per verzoek, dus haal
ze in tegels op (bbox) of neem ze over uit de data_loader van Zenmo/Drechtsteden_RES
(`data_Generic/RES/data_loader/raw/cbs_wijkenbuurten/`, gemaakt door `download_sources.py`).

Waarom een server en geen los HTML-bestand: alle buurtprofielen samen zijn ruim 4 GB.
De pagina laadt alleen de kaart en de kerncijfers, en vraagt per klik één profiel op
(ongeveer 300 kB).

## Wat er in deze repo staat

| Bestand | Rol |
|---|---|
| `build_data.py` | landelijke parquetbestanden → profielen per laag, kerncijfers en contouren in `data/` |
| `serve.py` | lokale server: pagina, kaart- en metabestanden, en `/api/profiel?laag=…&code=…` |
| `index.html` | de viewer (geen externe bibliotheken, werkt offline) |
| `maak_pdf.py` | screenshots van de viewer per gebied en weergave, samengevoegd tot een pdf |

## Hoe de getallen ontstaan

- **Buurten** komen rechtstreeks uit de bron. De bron noemt buurten bij naam; die
  worden gekoppeld aan de CBS-buurtcodes 2025: op gemeente + wijk + buurtnaam, daarna
  met namen zonder apostrofs en accenten, daarna op gemeente + buurtnaam.
- **Vangnet indeling 2024.** Wat dan nog niet koppelt, wordt gezocht in de
  CBS-indeling 2024 (`bron/cbs_wijkenbuurten/2024/buurten.gpkg`):
  - een buurt met een code die ook in 2025 bestaat, is alleen hernoemd en telt gewoon
    mee onder die code;
  - een code die in 2025 niet meer bestaat, betekent dat de bron voor die gemeente nog
    de oude buurtindeling volgt. Dan krijgt de hele gemeente op de buurtkaart de codes
    en contouren van 2024, met "CBS-indeling 2024" achter de gemeentenaam. Welke
    gemeenten dat zijn staat in `data/gemeenten_indeling_2024.json`.

  Wat ook dan niet koppelt staat in `data/niet_gekoppeld.csv`. Zulke buurten tellen
  wel mee in hun gemeente, maar staan niet op de buurtkaart.
- **Lege buurten op de kaart** zijn meestal echt leeg: water, parken, bossen en
  sportparken zonder of met minder dan 10 aansluitingen (dan onderdrukt). Ze zijn
  grijs gearceerd.
- **Heel Nederland** (`nl_*`) is de som van alle gemeenten. Opnieuw maken zonder de
  rest: `python build_data.py --alleen-nl`.
- **Gemeenten, RES-regio's en provincies** zijn de som van hun buurten, kwartier voor
  kwartier. De piek is dus de gelijktijdige piek van het gebied. Welke gemeente bij
  welke RES-regio en provincie hoort, volgt uit de CBS-gebiedsindelingen 2025.
- **Piek** = hoogste kwartierwaarde in kW (elektriciteit) of hoogste uurwaarde in m³/u
  (gas). Netto = afname − invoeding.
- **Tijd**: de bron geeft Nederlandse kloktijd. Hier staat alles op een doorlopende
  tijdas; het dubbele uur van 26-10-2025 telt twee keer, het ontbrekende uur van
  29-3-2026 niet. De pagina toont Nederlandse tijd.
- Gas is alleen per uur beschikbaar. Gas in kW gebruikt 8,79 kWh/m³, net als de
  gebiedsdashboards.

## Let op: gas vóór 1 juni 2026

In de bron zakt het gas op **gasdag 1 juni 2026 06:00** in één uur met een factor 10 of
meer (factor boven 3 in 2.182 van de 12.908 buurten met gas, boven 10 in 1.388):
buurten met veel grootverbruik, zoals
glastuinbouw, bedrijventerreinen en ziekenhuizen. In een gewone woonbuurt is er geen
sprong (mediaan: laatste week mei / eerste week juni = 0,9). In de Drechtsteden gaat
het om 32 buurten, waaronder Antoniapolder (×18) en Albert Schweitzerplaats (×34). Landelijk telt het gas van oktober tot en met mei op tot ruim
100 miljard m³, terwijl Nederland in totaal zo'n 30 miljard m³ per jaar gebruikt; juni
tot en met september lijkt wel plausibel. Het grootverbruik-gas vóór juni klopt in de
bron dus niet. De factor loopt op tot zo'n 25–35, dicht bij het aantal MJ per m³
aardgas; mogelijk is het GV-gas vóór juni in MJ geleverd in plaats van m³ (vermoeden,
niet bevestigd).

De viewer laat de data zoals ze is, maar meet die sprong per gebied (`gsprong` in
`*_meta.json`). Bij een factor boven 3 staat er een waarschuwing in het profiel en in de
tooltip, en een gestippelde lijn in de grafiek. Jaartotaal en winterpiek gas zijn voor
die gebieden niet bruikbaar. Elektriciteit heeft zo'n sprong niet.

## Link naar een weergave

De adresbalk onthoudt wat je ziet, zodat je een weergave kunt delen of terugvinden:
`#gemeente/GM0505?k=af&m=piek&p=elk&r=afinv&e=m3&w=dpiek`. Daarin is `k` de kaartkleur
(`af`, `inv`, `net`, `gas`), `m` jaar of piek, `p` het profiel (`elk`, `gas`), `r` afname en
invoeding of netto, `e` de gaseenheid (`m3`, `kw`) en `w` de weergave (`kw` = kwartier, `uur`,
`dgem`, `dpiek`, `ldc` = duurkromme). Met `&z=0.5` zoomt de kaart bij het openen in op het gebied,
met die marge eromheen. Bij heel Nederland (`#nl/NL?…`) staat ook de kaartlaag erbij, bijvoorbeeld
`&l=buurt`.

## Pdf met voorbeelden

Met `serve.py` draaiend maakt `python maak_pdf.py` een pdf in `pdf/` (niet in git) met screenshots
van de viewer. Eerst heel Nederland: per laag (provincies, RES-regio's, gemeenten, buurten) vijf
kaartkleuringen met het NL-totaal in het paneel (overslaan met `--zonder-nl`). Daarna per gebied zes
pagina's (elektriciteit en gas, elk als uurprofiel, dagpiek en duurkromme). Standaard zijn dat Crabbehof-Zuid, Dordrecht, RES-regio Drechtsteden en Zuid-Holland;
andere gebieden met `--gebied laag:code` (mag vaker), bijvoorbeeld
`python maak_pdf.py --gebied buurt:BU05050108 --gebied gemeente:GM0590 --uit pdf/papendrecht.pdf`.
Nodig: Edge of Chrome, en de Python-pakketten `Pillow` en `websockets`.

## Delen

- **Lokaal bij een collega**: deze map plus de twee downloads, en `build_data.py`
  draaien. Werkt meteen, maar iedereen bouwt zelf de 4 GB.
- **Op een website**: de pagina heeft alleen statische bestanden nodig als het profiel
  per klik niet via `serve.py` komt maar met een HTTP Range-verzoek rechtstreeks uit
  `<laag>_elk.f32` en `<laag>_gas.f32` wordt gelezen. Dat kan elke gewone webserver of
  objectopslag (S3, Azure Blob, nginx, Apache). Nog niet ingebouwd.
- **Als één bestand**: alleen haalbaar zonder de volledige buurtprofielen, bijvoorbeeld
  kwartierwaarden voor NL, provincies, RES-regio's en gemeenten, en voor buurten alleen
  kaart, kerncijfers en dagwaarden. Nog niet ingebouwd.

## Formaat van `data/`

| Bestand | Inhoud |
|---|---|
| `<laag>_elk.f32` | float32, per gebied 2 × 35.040 waarden: afname en invoeding in kWh per kwartier |
| `<laag>_gas.f32` | float32, per gebied 8.760 waarden: gas in m³ per uur |
| `<laag>_meta.json` | codes (rijvolgorde), namen, bovenliggend gebied, aantal buurten, kerncijfers |
| `<laag>_geo.json` | contouren in RD, hele meters, per ring `[x0, y0, dx1, dy1, …]` (niet voor `nl`) |
| `tijd.json` | begin (UTC) en stap van beide tijdassen |

NaN betekent geen gegevens (onderdrukt bij minder dan 10 aansluitingen, of niet geleverd).
