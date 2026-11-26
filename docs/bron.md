# De bron: Energiegebiedsprofielen per buurt

Achtergrond bij de landelijke **Energiegebiedsprofielen** van de gezamenlijke netbeheerders
(beheerd door EDSN, <https://data.partnersinenergie.nl/producten/energiegebiedsprofielen>):
wat erin gemeten is, wat berekend, en welke valkuilen de data heeft.

Overgenomen uit de repo Zenmo/Drechtsteden_RES (november 2026), waar dezelfde bron eerst
voor de zeven Drechtsteden-gemeenten is uitgezocht. Voorbeelden en aantallen gaan daarom
soms over de Drechtsteden; waar dat zo is staat het erbij.

Periode: 1-10-2025 t/m 30-9-2026 (gas: gasjaar, 1-10-2025 06:00 t/m 1-10-2026 05:00).

## Wat de bron is — en wat niet gemeten is

Volgens de productpagina (gepubliceerd 17-11-2026) zitten **grootverbruik (GV) en
kleinverbruik (KV) samen in dezelfde buurtreeks**. Er is geen aparte GV-lijst per
gemeente meer; het eerdere product *Energiegebiedsprofielen Grootverbruik* (per
gemeente, `GV_*_GEMEENTE.csv`) geeft
inmiddels een 404.

- **GV is gemeten**: telemetrie van de regionale netbeheerders.
- **KV is berekend, niet per buurt gemeten**: gas = standaardjaarverbruik (SJV) per
  aansluiting; elektriciteit = standaardjaarafname (SJA) en -invoeding (SJI) maal de
  profielfracties van kleinverbruikaansluitingen. De hoogte komt uit de eigen
  meterstanden van elke aansluiting, de vorm uit een profiel per netgebied (zie
  hieronder), niet uit de slimme meters in de buurt zelf. Een woonbuurt volgt daardoor
  vrijwel het profiel van zijn netgebied: tussen 22 woonbuurten in de Drechtsteden is
  de correlatie van het genormaliseerde ELK-afnameprofiel mediaan 0,98 (gas 0,996).
  Verschillen tussen buurten zitten vooral in de hoogte en in het aandeel GV.
- Niet opgenomen: GV zonder telemetrie, KV zonder bepaalbaar SJV/SJA/SJI, onbemeterde
  aansluitingen (openbare verlichting, gemalen, verkeersregelinstallaties),
  aansluitingen die niet eenduidig aan een buurt te koppelen zijn, en gebieden die om
  privacy- of securityredenen zijn uitgesloten.
- Bronnen volgens de pagina: GV-telemetrie, standaard jaarprofielen en
  jaarverbruikinschattingen van de netbeheerders, en het Centraal Aansluitingen Register.

De betekenis van de vlaggen staat niet op de productpagina. De lezing bij
[Kolommen](#kolommen) is afgeleid uit de data, niet uit documentatie.

## Hoe een KV-buurtprofiel ontstaat — en wat het weer erin doet

Een buurtreeks is ongeveer: **som over de aansluitingen van (jaarvolume van die
aansluiting × profielfractie van haar profielcategorie en netgebied) + gemeten GV**.
Het is dus geen aantal woningen × woningtype.

**Hoogte: per aansluiting, uit de eigen meterstanden.** Informatiecode elektriciteit
en gas, bijlage 1, art. B1.3.1 (Staatscourant 2021, 4581):

> SJA (of SJI) = gemeten afname (of invoeding) op de aansluiting over de kortst
> mogelijke periode van minimaal 300 dagen, gedeeld door de som van de profielfracties
> van haar profielcategorie over diezelfde periode.

- Alleen afgelezen of uitgelezen meterstanden tellen, geen geschatte. De periode loopt
  van de eerste hele dag na de eerste meteropname tot en met de dag van de laatste.
- Bijgewerkt bij elke nieuwe vastgestelde meterstand (B1.3.3).
- Zonder meting: een nieuwe aansluiting krijgt het gemiddelde SJA van haar
  afnemerscategorie (B1.3.4); wordt invoeding mogelijk, dan is SJI eerst 1008 kWh
  (B1.3.4a); bij een defecte meter het gemiddelde van het profiel (5.4.1.4).
- Gas: SJV op dezelfde manier, volgens bijlage B3.4 (art. 5.4.1.1).
- Grootverbruik met telemetrie: gemeten volume over minimaal 345 dagen, omgerekend naar
  365 dagen (B1.3.2a).
- Liander zegt het in gewone woorden: SJI is de verwachte teruglevering voor het komende
  jaar, berekend uit de gemeten teruglevering van het jaar ervoor.

Een goed geïsoleerde buurt, een buurt vol warmtepompen of een buurt met veel
zonnepanelen krijgt zo echt een ander volume.

**Vorm elektriciteit: dynamische profielfracties per netgebied.** Volgens het
codewijzigingsvoorstel *Tussenoplossing profielallocatie* van Netbeheer Nederland en
NEDU (26-10-2021, bijlage 1, p. 12–14):

- De profielfracties worden **elke dag, achteraf, per netgebied en per
  energierichting** (afname en invoeding) vastgesteld.
- Ze komen uit een **steekproef van slimme meters** met kwartierstanden, aangeleverd
  door deelnemende leveranciers. Zo zitten het echte weer en het echte gedrag van die
  steekproef erin.
- Per profielcategorie (E1/E2) en per afnametype: afname met of zonder invoeding.
  Aansluitingen zonder slimme meter (E1A, E2A) volgen die met (E1B, E1C, E2B).
- De jaarsom hoeft niet 1 te zijn: in een zonnig jaar is de som voor invoeding hoger.
- Valt de bepaling uit, dan wordt een vast standaardprofiel gebruikt, of het profiel
  van een naastgelegen netgebied.
- Aanleiding: de oude vaste landelijke profielen klopten niet meer door de groei van
  zonnepanelen. Het ontwerp-codebesluit van ACM (2022) richtte zich op invoering vanaf
  2023. De precieze ingangsdatum heb ik niet gevonden, maar het sterke regionale
  patroon in de data 2025–2026 past erbij.

**Vorm gas: temperatuurprofiel.** De profielfracties gas volgen een temperatuurmaat
(TAC) uit zes KNMI-stations: De Bilt, Beek, De Kooy, Eelde, Vlissingen en Twente
(PBL 2023). In de gasallocatie krijgt kleinverbruik per netgebied de gemeten invoer
in het netgebied min de telemetrie-grootverbruikers. Dat zou het noord–zuidverschil
in gas verklaren. Of de gebiedsprofielen die allocatiecijfers gebruiken of alleen
SJV × profiel, staat nergens.

**GV is echte meting** en heeft dus een eigen vorm en eigen weerreactie.

Verschillen in weerreactie tussen buurten komen daardoor uit: het netgebied, het
GV-aandeel, de categoriemix en de verhouding invoeding/afname. Niet uit gemeten gedrag
van de buurt zelf. De dagvorm van een buurt is het gemiddelde van de steekproef in het
netgebied, maal de eigen SJA/SJI.

### Wat de landelijke bestanden laten zien (analyse november 2026)

Woonbuurten (> 300 woningen, bedrijfsvestigingen < 15% van de woningen, CBS
kerncijfers 2024) in Leeuwarden, Groningen, Zwolle, Amsterdam, Utrecht, Dordrecht,
Middelburg en Maastricht. Per buurt het jaartotaal genormaliseerd en gekeken welk
deel van de energie op andere dagen valt.

| | Binnen één gemeente | Tussen gemeenten |
|---|---|---|
| Invoeding (zon) | 0,9% | 6–12% (Leeuwarden–Maastricht 10,5%) |
| Gas (temperatuur) | 2,0% | 9–11% |
| Elektriciteit afname | 1,9% | 2–3% |

- **Het weersignaal is regionaal, niet landelijk.** Invoeding Groningen–Zwolle
  correleert 0,9992, ook per kwartier op één dag (15-5-2026: 0,9998); Maastricht wijkt
  duidelijk af. Gas Dordrecht–Middelburg 0,995, Groningen–Leeuwarden 0,996; noord
  tegen zuid circa 10% anders verdeeld.
- **Geografisch, niet per netbeheerder.** Groningen en Maastricht (beide Enexis)
  verschillen; Dordrecht (Stedin) en Middelburg (Enexis) liggen dicht bij elkaar. Dat
  past bij profielfracties per netgebied (een netbeheerder heeft meerdere netgebieden).
- **Een paar basisvormen verklaren bijna alles.** Over 47 woonbuurten verklaren vijf
  singuliere vectoren 99,5% van het genormaliseerde kwartierverloop van de afname,
  99,4% van de invoeding en 98,3% van het gas (uur).

**Nog open:** de rekenregels van de dynamische profielfracties staan in een apart
NEDU-document dat ik niet openbaar heb gevonden. Dus onbekend: hoe groot de steekproef
per netgebied is, en of de gebiedsprofielen voor gas de allocatiecijfers gebruiken.
Navragen kan bij het Centraal Dataloket van Partners in Energie.

**Bronnen**
- Staatscourant 2021, 4581 (ACM-besluit SJA/SJI):
  <https://www.officielebekendmakingen.nl/stcrt-2021-4581.pdf>
- Netbeheer Nederland / NEDU, codewijzigingsvoorstel tussenoplossing profielallocatie
  (2021): <https://www.acm.nl/sites/default/files/documents/codewijzigingsvoorstel-tussenoplossing-profielallocatie.pdf>
- ACM, ontwerp-codebesluit tussenoplossing profielallocatie (2022):
  <https://www.acm.nl/system/files/documents/ontwerp-codebesluit-tussenoplossing-profielallocatie.pdf>
- Liander, toelichting terugleverdataset kleinverbruik:
  <https://www.liander.nl/-/media/files/open-data/terugleverdata-kleinverbruikaansluitingen/toelichting-terugleverdataset-kleinverbruik.pdf>
- PBL 2023, evaluatie aardgasverbruik kleinverbruikaansluitingen:
  <https://pbl.nl/downloads/pbl-2023-de-energiemanager-evaluatie-aardgasverbruik-kleinverbruikaansluitingen-5267pdf>

### Wat dit betekent voor gebruik

- **Wel bruikbaar:** jaarvolumes per buurt, het GV-deel, en het regionale seizoens-
  en weerpatroon.
- **Niet bruikbaar:** de KV-vorm binnen dag of week per buurt en echte pieken. De vorm
  is het gemiddelde van een steekproef in het hele netgebied. Warmtepompen, EV-laden of
  batterijen zitten daar alleen in naar hun aandeel in die steekproef, niet naar hun
  aandeel in de buurt. De vorm van het gebiedsprofiel is dus geen onafhankelijke toets
  op de vorm van het model, wel op volumes.

## Kolommen

| Kolom | Betekenis |
|---|---|
| `Datumtijd` | begin van het kwartier/uur, **Nederlandse lokale tijd** (zie valkuil 1) |
| `Gemeente`, `Wijk`, `Buurt` | namen zoals in de bron |
| `Verbruik afname (KWH)` / `(M3)` | afname van het net in dat kwartier/uur |
| `Verbruik invoeding (KWH)` | teruglevering (alleen ELK) |
| `Aantal aansluitingen => 10 afname` / `invoeding` | waarschijnlijk: 1 = minstens 10 aansluitingen, waarde gepubliceerd; 0 = onderdrukt (privacy), waarde leeg |
| `SJV Afname outlier` / `SJV Invoeding outlier` | 0/1-vlag uit de bron, niet gedocumenteerd |

De bron heeft geen CBS-codes; `build_data.py` koppelt de namen aan de CBS-buurtcodes
2025 (en als vangnet 2024), zie de README. Gebruik daarna de codes, niet de namen.

## Valkuilen

1. **Datumtijd is lokale tijd, niet UTC.** De bron labelt de kolom als UTC, maar
   op 26-10-2025 komt 02:00–03:00 dubbel voor en op 29-03-2026 ontbreekt dat uur:
   precies de zomertijdwissels. `build_data.py` behandelt de tijd als lokale tijd. De twee dubbele
   uren zijn niet van elkaar te onderscheiden (de bron is ongesorteerd). Per buurt
   zijn er wel precies 35.040 kwartieren / 8.760 uren, dus jaartotalen kloppen.
2. **Namen zijn niet uniek; codes wel.** Alleen al in de Drechtsteden komen zes
   buurtnamen in meerdere gemeenten voor (`Centrum`, `De Hoven`, `Schildersbuurt`, `Schrijversbuurt`,
   `Staatsliedenbuurt`, `Zeeheldenbuurt`). Koppel op `Buurtcode`.
3. **Leeg is niet nul.** Onderdrukte waarden (vlag 0) zijn leeg. Daarnaast zijn er
   buurten die het **hele jaar leeg** zijn terwijl de vlag 1 is: 12 bij ELK, 9 bij
   GAS in de Drechtsteden, vooral bedrijventerreinen (o.a. Baanhoek-Bedrijven, Ter Steeghe, Kijfhoek).
   Behandel die als "geen gegevens".
4. **ELK en GAS hebben niet dezelfde buurten.** In de Drechtsteden alleen in ELK: 7 buurten (o.a.
   Amstelwijck Midden/Spoorzone, Park Molenvliet). Alleen in GAS:
   `Emplacement 'Kijfhoek'` (BU06420706) — een andere CBS-buurt dan `Kijfhoek`
   (BU06420705) en `Emplacement Kijfhoek en Langeweg` (BU06420901).
   Tien CBS-buurten van 2025 zitten in geen van beide (water, enkele
   bedrijventerreinen en groengebieden).
5. **Kapiteinflats (Zwijndrecht) heeft gas tot 24-4-2026** en daarna geen regels meer.
6. **Gas vóór 1 juni 2026 is in buurten met grootverbruik niet bruikbaar.** Op gasdag
   1-6-2026 06:00 zakt het gas in de bron in één uur met een factor 4 tot 66, in 32
   Drechtsteden-buurten (o.a. Antoniapolder ×18, Albert Schweitzerplaats ×34, de
   havens en bedrijventerreinen); landelijk in 2.182 van de 12.908 buurten met gas
(factor boven 3). Een woonbuurt heeft geen sprong. Landelijk telt het gas van oktober t/m mei op tot ruim 100
   miljard m³, dus het grootverbruik vóór juni klopt in de bron niet; juni–september
   lijkt plausibel. *Vermoeden, niet bevestigd:* landelijk loopt de factor op tot zo'n
   25–35 en wordt daarboven zeldzaam. Dat ligt dicht bij het aantal MJ per m³ aardgas
   (31,65 onderwaarde, 35,17 bovenwaarde). Mogelijk is het GV-gas vóór juni in MJ
   geleverd in plaats van m³. Een buurt met alleen GV zou dan rond ×32 springen, en
   het KV-deel trekt de factor omlaag. Dit verklaart ook waarom Kruiswiel + Antoniapolder in het Drechtsteden-dashboard
   2,6× meer gas heeft dan het model. Per buurt staat de factor als `gsprong` in de
   viewer in deze repo.
