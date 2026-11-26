# CBS-buurtgrenzen 2025 en 2024

Slanke kopie van de **CBS Wijk- en Buurtkaart**, laag `buurten`, voor `build_data.py`:
de buurtcontouren voor de kaart en de buurtcodes en -namen voor de koppeling.

| Bestand | Jaar | Buurten | Opgehaald |
|---|---|---|---|
| `2025/buurten.gpkg.xz` | 2025 | 14.823 | 5-10-2026 |
| `2024/buurten.gpkg.xz` | 2024 | 14.668 | 5-10-2026 |

- **Bron:** CBS, via de PDOK-WFS `https://service.pdok.nl/cbs/wijkenbuurten/<jaar>/wfs/v1_0`,
  featuretype `wijkenbuurten:buurten`, in RD (EPSG:28992). Open data van CBS (CC BY 4.0).
- **Wat er is weggelaten:** alleen de kolommen `buurtcode`, `buurtnaam`, `wijkcode`,
  `gemeentecode`, `gemeentenaam` en `water` zijn bewaard; de geometrie is ongewijzigd.
  De ruimtelijke index is weggelaten. Zo is elk bestand ongeveer 87 MB, en xz-gecomprimeerd
  23 MB.
- **Uitpakken** gebeurt vanzelf: `build_data.py` zet bij het eerste gebruik
  `buurten.gpkg` naast het `.xz`-bestand (niet in git).

## Opnieuw maken

1. Haal de volledige laag op bij de PDOK-WFS. Die geeft maximaal 1000 features per
   verzoek en pagineert niet voor deze laag; haal hem dus in tegels op (bbox) en voeg die
   samen tot één GeoPackage, bijvoorbeeld met `ogr2ogr` of QGIS.
2. Maak de slanke versie:

```
python bron/slank_gpkg.py <volledig buurten.gpkg> bron/cbs_wijkenbuurten/2025/buurten.gpkg.xz
```
