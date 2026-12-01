# Energiegebiedsprofielen — viewer voor heel Nederland

Een webpagina met een kaart van Nederland, online op <https://gebiedsprofielen.lux.energy>. Kies een laag (buurten,
gemeenten, RES-regio's of provincies), kleur de kaart naar jaarverbruik of piek,
en klik op een gebied om de profielen te zien: kwartier- of uurwaarden,
daggemiddelde, dagpiek of belastingduurkromme. Dat kan voor elektriciteit (afname
boven de nul en invoeding eronder, of netto) en voor gas. Zonder selectie, na een
klik naast de kaart of met Esc toont het paneel het totaal van heel Nederland.

Bron: de landelijke **Energiegebiedsprofielen** per buurt van de netbeheerders
(<https://data.partnersinenergie.nl/producten/energiegebiedsprofielen>), periode
1-10-2025 t/m 30-9-2026. Wat daarin gemeten en wat berekend is, en de valkuilen van de
data, staat in [`docs/bron.md`](docs/bron.md).

De viewer is begonnen in de repo Zenmo/Drechtsteden_RES. Alles wat nodig is staat in deze
repo, behalve de twee landelijke downloads (te groot voor git).

## Starten

Eenmalig (en bij nieuwe brondata) de data klaarzetten, in twee stappen. Eerst
`build_data.py` (ongeveer 3 minuten, ruim 4 GB in `data/`, niet in git):

```
python build_data.py                  # zoekt de twee RPT_*-bestanden in ~/Downloads
python build_data.py --src D:\map     # of ergens anders
python build_data.py --cbs D:\cbs     # andere CBS-buurtgrenzen dan bron/cbs_wijkenbuurten
```

Dan `split_data.py` (ongeveer 2,5 minuut): zet `data/` om in de statische website-data in
`site/data/` (0,7 GB, niet in git), zie [Formaat van de website-data](#formaat-van-de-website-data):

```
python split_data.py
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

De CBS Wijk- en Buurtkaart 2025 en 2024 (laag `buurten`) staat in deze repo, slank en
xz-gecomprimeerd: `bron/cbs_wijkenbuurten/<jaar>/buurten.gpkg.xz` (23 MB per jaar).
`build_data.py` pakt ze bij het eerste gebruik zelf uit. Herkomst en hoe je ze ververst:
[`bron/cbs_wijkenbuurten/README.md`](bron/cbs_wijkenbuurten/README.md).

Waarom een server en geen los HTML-bestand: alle buurtprofielen samen zijn honderden MB's.
De pagina laadt per laag één kaartbestand en vraagt per klik één profiel op (één JSON-bestand,
gezipt ongeveer 50 kB). Elke statische webserver kan dat; `serve.py` is de lokale variant.

## Wat er in deze repo staat

| Bestand | Rol |
|---|---|
| `build_data.py` | landelijke parquetbestanden → profielen per laag, kerncijfers en contouren in `data/` |
| `bron/cbs_wijkenbuurten/` | CBS-buurtgrenzen 2025 en 2024 (xz), voor de koppeling en de buurtkaart |
| `bron/slank_gpkg.py` | maakt die slanke CBS-bestanden uit een volledige download |
| `docs/bron.md` | achtergrond bij de bron: wat gemeten is, wat berekend, en de valkuilen |
| `split_data.py` | `data/` → statische website-data in `site/data/`: GeoJSON per laag en één JSON-bestand per gebied |
| `serve.py` | lokale server: `index.html` en `site/data/` onder `/data/`, zoals nginx online |
| `index.html` | de viewer (geen externe bibliotheken, werkt offline) |
| `deploy/` | image (nginx + viewer + data) en deploy naar prodpods, zie [Online zetten](#online-zetten) |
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
`*_meta.json` en in de GeoJSON). Bij een factor boven 3 staat er een waarschuwing in het profiel en in de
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

## Online zetten

<https://gebiedsprofielen.lux.energy> is een nginx-container op `prodpods.zenmo.com`, achter
Traefik, op dezelfde manier als `docs.lux.energy` (repo Zenmo/lux-docs). De image bevat de
viewer én alle data (ongeveer 0,8 GB) en staat op `ghcr.io/zenmo/gebiedsprofielen` (publiek).
`*.lux.energy` wijst al naar prodpods en gebruikt het wildcardcertificaat via `DNSimpleChallenge`.

| Bestand in `deploy/` | Rol |
|---|---|
| `Containerfile` | `nginx:stable-alpine` + `site/data` + `index.html` + config; context is de repo-root (zie `.containerignore`) |
| `nginx.conf.template` | `gzip_static` + `gunzip` voor de `.gz`-data, cache-headers, en `frame-ancestors` |
| `build.sh` | bouwt de image; met `--push` ook naar ghcr.io (tags `latest` en `<datum>-<commit>`) |
| `gebiedsprofielen.container` | Podman Quadlet: Traefik-labels voor `gebiedsprofielen.lux.energy` |
| `deploy.sh` | kopieert de Quadlet naar prodpods, pullt de image en herstart de dienst |

`.github/workflows/deploy.yml` draait `deploy.sh` op GitHub, met het repo-secret
`SSH_PRIVATE_KEY` (sleutel voor `root@prodpods.zenmo.com`), en controleert daarna of de site
de viewer en de data serveert. Alleen op status 200 letten is niet genoeg: een onbekend
`*.lux.energy`-subdomein valt terug op de lux.energy-website, die overal 200 geeft. Hij start alleen met de hand en bouwt niets: de image komt van je eigen machine,
omdat de data niet in git staat.

**Bijwerken** (nieuwe brondata, ongeveer eens per kwartaal; of een wijziging in de viewer):

```
python build_data.py                  # alleen bij nieuwe brondata
python split_data.py                  # idem
sh deploy/build.sh                    # image bouwen (~10 minuten)
podman run --rm -p 127.0.0.1:8080:80 ghcr.io/zenmo/gebiedsprofielen:latest   # testen op http://127.0.0.1:8080
podman login ghcr.io                  # eenmalig, met een token met write:packages voor Zenmo
sh deploy/build.sh --push             # bouwen en pushen
```

Dan online zetten: op GitHub, Actions → **Deploy naar prodpods** → *Run workflow*. Of
`gh workflow run deploy.yml --repo Zenmo/gebiedsprofielen`. (Met eigen SSH-toegang als root tot
prodpods kan ook `sh deploy/deploy.sh`.)

Na de eerste push staat een nieuw package op GitHub soms op privé; zet het dan in de
package-instellingen op publiek, anders kan prodpods het niet pullen.

**Insluiten.** De viewer is een losse site. lux.energy linkt ernaar of toont hem in een
iframe. Alleen pagina's op `lux.energy` en `*.lux.energy` mogen hem in een iframe tonen
(`Content-Security-Policy: frame-ancestors`). Een andere site toestaan kan zonder nieuwe image:
zet `Environment="FRAME_ANCESTORS='self' https://lux.energy https://*.lux.energy https://andere.site"`
in `gebiedsprofielen.container` en start de deploy-workflow. De keuze in de viewer (laag, gebied,
weergave) staat in de URL-hash van de viewer zelf; in een iframe ziet de bezoeker die niet in
de adresbalk.

## Formaat van de website-data

`split_data.py` schrijft naar `site/data/`; online staat dat onder
`https://gebiedsprofielen.lux.energy/data/`. Van de kaart en de reeksen staan alleen
`.gz`-bestanden op schijf; vraag ze op zonder `.gz` (nginx en `serve.py` sturen ze gezipt mee).

| Bestand | Inhoud |
|---|---|
| `map/<laag>.geojson` | GeoJSON-FeatureCollection per laag (`buurt`, `gemeente`, `res`, `provincie`, `nl`), WGS84, 5 decimalen (contouren vereenvoudigd op 6–80 m) |
| `series/<laag>/<code>.json` | per gebied `{"code", "af", "inv", "gas"}`: `af` en `inv` in kWh per kwartier (35.040 waarden), `gas` in m³ per uur (8.760), afgerond op 4 significante cijfers, `null` = geen gegevens |
| `time.json` | begin (UTC) en stap van beide tijdassen (= `data/tijd.json`) |

Per feature in de GeoJSON: `id` en `code` (CBS-code, `RES`-code, of `NL`), `naam`, `ouder`
(bovenliggende gebieden), `nbuurt` (aantal buurten), en de kerncijfers: `af`, `inv`, `net`
(jaartotaal in MWh), `afp`, `invp`, `netp` (piek in kW), `netm` (laagste netto in kW), `gas` (m³
per jaar), `gasp` (piek in m³/u), `dek_e`, `dek_g` (aandeel kwartieren/uren met gegevens) en
`gsprong` (gassprong op 1-6-2026, zie hierboven). `geometry` is een MultiPolygon, of `null`
voor heel Nederland. Buurten op de kaart zonder gegevens hebben alleen `code`.

## Formaat van `data/`

| Bestand | Inhoud |
|---|---|
| `<laag>_elk.f32` | float32, per gebied 2 × 35.040 waarden: afname en invoeding in kWh per kwartier |
| `<laag>_gas.f32` | float32, per gebied 8.760 waarden: gas in m³ per uur |
| `<laag>_meta.json` | codes (rijvolgorde), namen, bovenliggend gebied, aantal buurten, kerncijfers |
| `<laag>_geo.json` | contouren in RD, hele meters, per ring `[x0, y0, dx1, dy1, …]` (niet voor `nl`) |
| `tijd.json` | begin (UTC) en stap van beide tijdassen |

NaN betekent geen gegevens (onderdrukt bij minder dan 10 aansluitingen, of niet geleverd).
