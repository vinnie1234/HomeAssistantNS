# Plan: NS-integratie voor Home Assistant (HACS)

Doel: een HACS custom integration voor de NS (Nederlandse Spoorwegen) met vaste routes, vertrektijden,
vertragingen, perrons en storingen. Het plan is gebaseerd op de NS API Portal (product **Ns-App**) en op de
bestaande integraties `HomeAssistant9292` en `HomeAssisantANWBEnergyPrice`.

## 1. Wat de NS API biedt (uit de portal gelezen)

Gateway: `https://gateway.apiportal.ns.nl/<api-pad>/...`, header `Ocp-Apim-Subscription-Key`.
Product **Ns-App**: geen goedkeuring nodig, maximaal 1 abonnement per account.
Rate limit: **300 requests per 5 minuten** per sleutel (daarna `429` met `Retry-After`).

| Doel | Endpoint | Opmerking |
|---|---|---|
| Stations zoeken / lijst | `nsapp-stations/v3` (`q`, `countryCodes`, `limit`) | Geeft `code`, `UICCode`, `namen.{kort,middel,lang}`, `lat/lng`. Zonder `q` de hele lijst: één keer ophalen en cachen. |
| Reisadvies (kern) | `reisinformatie-api/api/v3/trips` | `fromStation`, `toStation`, `viaStation`, `dateTime`, `searchForArrival`, `addChangeTime`, `localTrainsOnly`, `excludeHighSpeedTrains`, `excludeTrainsWithReservationRequired`, `searchForAccessibleTrip`, `product`, `travelClass`, `lang` |
| Eén reis verversen | `reisinformatie-api/api/v3/trips/trip?ctxRecon=` | Goedkoop om één reis te verversen |
| Vertrekbord | `reisinformatie-api/api/v2/departures` (`station`, `maxJourneys`) | **Gemarkeerd als deprecated** (verwijst naar `timetable-api/v2/departures`, dat niet in dit product staat). Eerst live testen. |
| Aankomstbord | `reisinformatie-api/api/v2/arrivals` | Zelfde kanttekening |
| Storingen | `disruptions/v3` (`isActive`, `type`) en `disruptions/v3/station/{code}` | Header `Accept-Language` |
| Prijs | `reisinformatie-api/api/v3/price` | Optioneel, extra request |
| Adressen/POI zoeken | `places-api/v2/autosuggest` | Vraagt een `x-api-key`-header: eerst testen, niet nodig voor v1 |
| Later mogelijk | OV-fiets (`places-api/v2/ovfiets`), liften (`stationfacility/lifts`), drukte (`virtual-train-api`) | Buiten v1 |

Belangrijke velden in een `Trip`: `plannedDurationInMinutes`, `actualDurationInMinutes`, `transfers`, `status`
(NORMAL/CANCELLED/DISRUPTION/…), `crowdForecast`, `realtime`, `punctuality`, `ctxRecon`, `messages`, `legs[]`.
Een `Leg` heeft `origin`/`destination` (`plannedDateTime`, `actualDateTime`, `plannedTrack`, `actualTrack`),
`product` (`displayName`, `shortCategoryName`, `number`, `operatorName`, `type`), `direction`, `cancelled`,
`stops[]`, `crowdForecast`, `travelType`.

## 2. Wat de twee voorbeeldintegraties ons leren

- **9292**: route als device, sensoren per route (vertrek, aankomst, reistijd, vertraging, overstappen, lijnen),
  tijdsregels ("vertrek om"/"aankom om", weekdagen, tijd uit een entiteit, offset), koppeling aan een `person`,
  optionele Lovelace-kaart met kaart. Routes zitten in een options-flow met type-en-kies zoeken.
- **ANWB**: simpele config flow, `DataUpdateCoordinator`, `strings.json` + `translations/nl|en`, `hacs.json`,
  hassfest + HACS-validatie in GitHub Actions. Let op: ANWB maakt zelf een `aiohttp.ClientSession`; wij gebruiken
  `async_get_clientsession(hass)`.
- HA-core heeft al `nederlandse_spoorwegen`. Daarom een eigen domein: **`ns_trains`**, weergavenaam "NS".
  Onderscheid: meerdere routes met tijdsregels, perron/status/drukte, storingen, vertrekborden, services.

## 3. Ontwerp

### Configuratie
- **Eigen API-sleutel bij installatie**: de integratie bevat zelf geen sleutel en deelt er geen. Elke gebruiker
  moet een eigen sleutel invoeren (de NS staat maar 1 abonnement per account toe, dus een gedeelde sleutel
  zou ook snel tegen de rate limit lopen). Dit is de eerste stap van de config flow:
  - Stap `user`: één verplicht wachtwoordveld **API-sleutel**. De beschrijving legt uit hoe je aan een sleutel
    komt (inloggen op de NS API Portal, product *Ns-App*, *Subscribe*, primaire sleutel kopiëren) met een
    klikbare link naar <https://apiportal.ns.nl/product#product=NsApp>.
  - De sleutel wordt direct gevalideerd met een stations-call. Duidelijke foutmeldingen: `invalid_auth`
    (401/403, "controleer of je het product Ns-App hebt geabonneerd"), `rate_limited` (429),
    `cannot_connect`. Pas bij een geldige sleutel wordt de entry aangemaakt.
  - De sleutel staat in `entry.data`, komt nooit in logs, diagnostics (geredigeerd) of attributen.
  - `401/403` later tijdens gebruik start een **reauth-flow** (nieuwe sleutel invoeren), en een **reconfigure-flow**
    laat je de sleutel op elk moment vervangen.
  - Eén config entry per sleutel; een tweede entry met dezelfde sleutel wordt geweigerd (`already_configured`).
  - De README begint met deze stappen, met screenshots van de NS-portal.
- **Routes en vertrekborden als config subentries** (native "Voeg route toe" in de UI, per route bewerken en
  verwijderen). Vereist een recente HA-versie (subentries, 2025.x). Alternatief is de options-flow zoals bij 9292.
- **Stations kiezen**: de stationslijst wordt één keer opgehaald en gecachet (dagelijks vernieuwd). In de flow een
  doorzoekbare dropdown (`SelectSelector`, dropdown-modus) met stationsnaam. Dat is beter dan het type-en-kies-
  patroon van 9292. Velden: van, naar, optioneel via.
- **Route-opties**: vertrek nu / vertrek om / aankomst om (vaste tijd + weekdagen, of tijd uit een entiteit zoals
  `input_datetime` of `calendar`, met offset in minuten), extra overstaptijd, alleen stoptreinen, geen
  hogesnelheidstreinen, geen treinen met reserveringsplicht, toegankelijk reizen, reisklasse.

### Standaard routes en personen
Net als bij 9292 is een route een vaste, benoemde route die je één keer instelt en daarna altijd beschikbaar
hebt, en die je aan een persoon koppelt.

- **Route toevoegen** (subentry-flow, ook vanuit de kaart): naam (bijv. "Werk"), **persoon** (optionele
  `EntitySelector` op het domein `person`), van, naar, optioneel via, en de route-opties hierboven.
- **Persoon op de route**: het device heet `NS <naam> (<persoon>)` (bijv. `NS Werk (Vincent)`), en elke sensor van de
  route krijgt het attribuut `person` (entiteits-id van de persoon). Zo kun je in automations, dashboards en
  templates op persoon filteren. Meerdere routes per persoon en dezelfde route voor meerdere personen kunnen.
  Verwijdert iemand de persoon-entiteit, dan blijft de route werken en valt de koppeling alleen weg (geen fout).
- **Terugreis in één keer**: een schakelaar **"Ook terugreis aanmaken"** voegt de omgekeerde route toe
  (naam "Werk (terug)", zelfde persoon, van/naar omgedraaid). Je kunt een eigen tijd voor de terugreis kiezen.
- **Werkdag-sjabloon**: een snelkeuze voor het meest voorkomende geval: heenreis *aankomen om* (bijv. 09:00, ma-vr)
  en terugreis *vertrekken om* (bijv. 17:30, ma-vr), allebei op dezelfde persoon.
- **Bewerken en verwijderen**: routes zijn later te wijzigen. De route-id blijft gelijk, zodat devices,
  entiteiten, geschiedenis en dashboards behouden blijven. Verwijderen ruimt het device op.
- **Persoon in de kaart**: de kaart toont de persoon bij de route en heeft de optie `person: person.vincent`
  (of `person: current_user` voor de ingelogde gebruiker) om alleen de routes van die persoon te tonen.
- **Persoon wijzigen zonder opnieuw aanmaken**: het veld is bij bewerken aanpasbaar; de device-naam wordt
  bijgewerkt.

### Entiteiten per route (één device per route)
Sensoren: vertrek (timestamp, geplande tijd als attribuut), vertraging (min), aankomst, reistijd, overstappen,
perron (met `changed`-attribuut), status (enum), drukte (enum), treinen/lijnen (met de volgende 5 reizen als
attribuut). Binary sensors: *verstoord* (geannuleerd of storing) en *perronwijziging*. Prijs: sensor, standaard
uitgeschakeld (extra request).

Vertrekbord per station (subentry): eerstvolgende vertrek met lijst als attribuut. Globaal: aantal actieve
storingen (filter op type) met lijst als attribuut.

Services: `ns_trains.plan_trip` (geeft reizen terug als response, voor automations) en `ns_trains.refresh`.

### Lovelace-kaart (onderdeel van de eerste versie)
Eigen kaart `ns-trains-card.js`, gebaseerd op `ov-9292-card.js` van de 9292-integratie, geserveerd vanuit
`custom_components/ns_trains/www/` en automatisch geladen via `add_extra_js_url` (de gebruiker hoeft geen
Lovelace-resource toe te voegen). Een versienummer in de URL zorgt dat browsers een nieuwe kaart oppikken.

- **Overzicht**: alle routes (of een gekozen selectie) met naam, persoon, volgende vertrek met vertraging en
  perron, status (geannuleerd/storing) en de eerstvolgende reizen.
- **Detail van een reis** (klik op een route): legs met treintype, richting, stops, geplande en werkelijke tijden,
  perrons en drukte, plus storingsberichten van de NS.
- **Kaart**: de route op een kaart met Leaflet (meegeleverd, zoals bij 9292) via `coordinates` van de legs en
  `lat/lng` van de stops. Kaarttegels komen van OpenStreetMap (attributie tonen; kaart uit te zetten met
  `show_map: false`).
- **Route toevoegen en bewerken in de kaart** (alleen voor beheerders): stations zoeken met live zoeken uit de
  gecachete stationslijst via een websocket-commando; naam, persoon en tijdsregels in hetzelfde formulier. Dit
  gebruikt de subentries van de config entry. Controleren in M6 of de HA-versie dit programmatisch toestaat;
  anders opent de knop de standaard subentry-flow.
- **Kaartconfiguratie**: visuele editor (routes kiezen, kaart aan/uit, aantal reizen), donker/licht thema volgt
  Home Assistant, nl/en.
- **Websocket-API** (`websocket.py`): `ns_trains/routes`, `ns_trains/trip` (detail met cache van ~60 s, zodat
  het openen van de kaart de rate limit niet belast), `ns_trains/stations` (zoeken). Alleen lezen is voor alle
  gebruikers, bewerken alleen voor admins.

### Code-indeling (volgt de principes: scheiden van I/O, parsing en presentatie)
```
custom_components/ns_trains/
  __init__.py        setup, coordinators in entry.runtime_data
  api.py             dunne aiohttp-client, eigen fouten (NsAuthError, NsRateLimitError, NsConnectionError)
  models.py          frozen dataclasses (Station, Trip, Leg, Departure, Disruption) + parse-functies
  coordinator.py     RoutesCoordinator, StationBoardCoordinator, DisruptionsCoordinator
  timing.py          tijdsregels (port van 9292 timing.py)
  config_flow.py     entry + reauth + subentry-flows
  websocket.py       commando's voor de kaart (routes, reisdetail, stations zoeken)
  www/               ns-trains-card.js + Leaflet (met licentiebestand)
  sensor.py  binary_sensor.py  services.yaml  diagnostics.py (sleutel geredigeerd)
  const.py  manifest.json  strings.json  icons.json  translations/{nl,en}.json  brand/
tests/               pytest-homeassistant-custom-component, fixtures van echte (geanonimiseerde) responses
.github/workflows/   hassfest, HACS-validatie, pytest, ruff
```

### Verversen en rate limit
- Eén request per route per poll; routes met dezelfde van/naar/opties delen één request.
- Standaard interval 2 min voor "nu", 5 min voor routes met een vaste tijd; minimum 1 min.
- Voorbeeld: 5 routes × elke 2 min = 12,5 requests per 5 min, ruim onder de limiet van 300.
- `429`: `Retry-After` respecteren (`UpdateFailed`, geen retry-storm). Entiteiten worden `unavailable`,
  niet leeg of verkeerd.
- Een mislukte route laat de andere routes werken.

## 4. Stappen

| # | Stap | Resultaat |
|---|---|---|
| M0 | Scaffold: manifest, hacs.json, LICENSE, `.gitignore`, CI, lege README, feature branch | `hassfest` en HACS-validatie groen |
| M1 | API-client, modellen, fixtures, tests | Echte responses vastgelegd; parsing getest; punten in sectie 5 beantwoord |
| M2 | Config flow: eigen API-sleutel invoeren en valideren, stationscache, reauth en reconfigure | Integratie toe te voegen met een eigen sleutel; foute sleutel geeft een duidelijke melding |
| M3 | Route-subentries, trips-coordinator, sensoren en binary sensors | Eerste werkende route in HA |
| M4 | Tijdsregels, terugreis, werkdag-sjabloon, persoon op de route (device-naam en attribuut), route bewerken met behoud van id | Standaard routes per persoon, gelijkwaardig aan 9292 |
| M5 | Vertrekborden, storingen, services | Volledige set entiteiten |
| M6 | Lovelace-kaart: websocket-API, overzicht, reisdetail, kaart, bewerken, visuele editor | Kaart werkt in HA, ook in donker thema en op mobiel |
| M7 | Vertalingen nl/en, iconen, diagnostics, README (met stappen voor de API-sleutel), brand, tests, release `v1.0.0` | In HACS te installeren als custom repository |

M0 kan direct. Vanaf M1 is een echte API-sleutel nodig.

### Teststrategie
- **Automatisch** (pytest, zonder sleutel): parsing op vastgelegde fixtures, config flow (geldige, ongeldige en
  geratelimite sleutel, reauth, reconfigure, dubbele entry), route-flow (route met en zonder persoon, terugreis,
  werkdag-sjabloon, bewerken behoudt id, verwijderde persoon-entiteit), coordinator bij 401/429/timeouts,
  tijdsregels, websocket-commando's.
- **Live** (met `NS_API_KEY`): een rooktest-script dat de endpoints uit sectie 1 aanroept en de fixtures ververst.
- **Handmatig in HA**: installeren via HACS als custom repository (de GitHub-repo `vinnie1234/HomeAssistantNS`
  bestaat al) en de installatieflow doorlopen met een eigen sleutel. De kaart controleren in een browser met de
  Chrome-tooling, inclusief donker thema en mobiele breedte.

## 5. Open punten die alleen live te beantwoorden zijn (M1)
1. Werken `departures`/`arrivals` nog onder `reisinformatie-api`, of valt het vertrekbord weg? Zo niet: vertrekbord
   afleiden uit `trips` of weglaten.
2. Welke `dateTime`-notatie en tijdzone verwacht `trips` (ISO met offset)?
3. Is de `Authorization`-header bij `trips` nodig of optioneel? (Staat in de portal als header.)
4. Heeft `autosuggest` een eigen `x-api-key` nodig? Alleen relevant voor adres-routes (niet v1).
5. Verloopt `ctxRecon`, en is `trips/trip` een goedkope verversing?
6. Gedrag van `429` en `Retry-After` in de praktijk.

## 6. Wat ik van jou nodig heb
- **Voor gebruikers van de integratie**: ze voeren hun eigen sleutel in bij het installeren (zie sectie 3).
- **Voor de ontwikkeling (vanaf M1)**: jouw eigen sleutel. Log in op
  <https://apiportal.ns.nl/product#product=NsApp>, kies **Subscribe** (geen goedkeuring nodig; nu staat er nog
  geen abonnement) en kopieer de primaire sleutel. Plak de sleutel niet in de chat: zet hem als omgevingsvariabele
  `NS_API_KEY` in je terminal. Ik lees hem alleen in het rooktest-script; hij gaat nooit in git of in fixtures.

## 7. Werkafspraken
- Feature branch in de normale map (geen worktrees), commits alleen op jouw verzoek.
- Voor het schrijven van code lees ik de engineering-principes uit de Doc Router.
- Na elke wijziging: build/lint/tests draaien en waarschuwingen controleren voor ik iets "klaar" noem.
- Gebruik van de NS-API valt onder de voorwaarden van de NS API Portal; de README vermeldt dat dit een
  onofficiële integratie is.

## Afwijkingen van dit plan (stand na bouwen, v1.0.0)

- Elke route heeft een eigen coordinator; identieke routes delen geen verzoeken.
- Geen "eerdere reizen" en geen prijs-sensor: de prijs-API geeft HTTP 500 (`reisinformatie-api/api/v3/price`).
- `places-api/v2/autosuggest` geeft een lege lijst; stations worden daarom gezocht in de eigen lijst van `nsapp-stations/v3`.
- De terugroute is standaard live (daarna aanpasbaar), behalve bij het werkdag-sjabloon (vertrek 17:30).
- Geen apart websocket-commando `ns_trains/trip`: de kaart krijgt de volledige reizen met haltes in `ns_trains/subscribe`.
- De kaart gebruikt Esri-tegels in plaats van OpenStreetMap (OSM blokkeert de Home Assistant-app).
- Een aankomstenbord is niet gebouwd; alleen het vertrekbord.
- De unieke id van de config entry volgt niet uit de sleutel; een dubbele sleutel wordt herkend door de opgeslagen sleutels te vergelijken.
- `hacs.json` vraagt Home Assistant 2026.2.0, de versie waarop de tests draaien.

## Treinherkenning en live trein (na v1.0.0)

- Wie in de trein zit of gaat instappen: `riders.py` (zuivere logica), `rider_tracker.py` (Home Assistant), sensor Trein en binaire sensor In de trein per persoon met een route.
- Bronnen: de locatie van de `person`-entiteit, `virtual-train-api/api/vehicle` (live treinposities rond een punt) en `reisinformatie-api/api/v2/journey` (alle haltes van een trein).
- Leert per persoon en station of er wordt ingestapt, zodat iemand die op een station werkt niet als reiziger telt.
- De kaart toont de mensen in de trein bovenaan, de vertrekborden onderaan, en volgt een trein live (elke 10 seconden zolang de kaart open staat).
