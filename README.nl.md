# NS voor Home Assistant

[English version](README.md)

Een [HACS](https://hacs.xyz)-integratie voor de Nederlandse Spoorwegen (NS). Kies routes, koppel ze aan een persoon en
zie de eerstvolgende trein met vertraging, spoor, drukte en storingen, in sensoren en in een Lovelace-kaart met kaart.

Dit is een onofficieel project. Het is niet gemaakt, goedgekeurd of ondersteund door NS.

## Functies

- **Routes** tussen twee Nederlandse stations, eventueel via een derde. Zoveel als je wilt, elke route is een eigen apparaat.
- **Route koppelen aan een persoon.** De entiteiten dragen de naam en de kaart toont de foto.
- **Tijd per route:** live (de eerstvolgende treinen), of plannen op een vertrek- of aankomsttijd. De tijd kan een
  `input_datetime`-, `time`-, `calendar`- of timestamp-entiteit volgen, met een afwijking, en alleen op gekozen dagen.
- **Werkdag-sjabloon:** in één stap een route naar je werk (aankomen om een tijd) en een route terug (vertrekken om een
  tijd). Je kiest zelf beide tijden en de dagen (maandag t/m vrijdag is voorgesteld), en elke kant kan een entiteit volgen
  in plaats van een vaste tijd, bijvoorbeeld het begin van een dienst. Beide routes zijn daarna aan te passen.
- **Terugroute:** vink "ook de terugroute toevoegen" aan en de omgekeerde route wordt aangemaakt.
- **Sensoren per route:** vertrek, aankomst, reistijd, vertraging, overstappen, spoor, status, drukte en de lijst met
  volgende treinen; binaire sensoren voor "verstoord" en "spoor gewijzigd".
- **Wie er in de trein zit.** Voor elke persoon met een route weet de integratie of diegene in de trein zit, gaat instappen, op
  een station is of elders, en welke trein, welke kant op en waar die is. Zie [Wie zit er in de trein](#wie-zit-er-in-de-trein).
- **Vertrekborden** voor een station en **netwerksensoren** voor verstoringen, werkzaamheden en calamiteiten.
- **Lovelace-kaart** met de volgende reis, de reizen daarna, een stap-voor-stap weergave met haltes en sporen, een
  kaart, en routes aanpassen direct in de kaart.
- **Services** om eenmalig een reis te plannen (`ns_trains.plan_trip`) en om nu te verversen (`ns_trains.refresh`).

## Installeren

1. Voeg in HACS deze repository toe als aangepaste repository (type *Integratie*) en installeer **NS**.
2. Herstart Home Assistant.
3. Ga naar **Instellingen › Apparaten en diensten › Integratie toevoegen › NS**.

### Je eigen API-sleutel

De integratie bevat geen sleutel: je gebruikt je eigen, gratis sleutel.

1. Maak een account op het [NS API-portaal](https://apiportal.ns.nl) en log in.
2. Open het product **Ns-App** en abonneer je.
3. Kopieer een van je twee sleutels (primair of secundair) en plak die in het installatiescherm.

De sleutel wordt direct gecontroleerd en alleen in de config entry bewaard; diagnostics verbergen hem. NS staat 300
verzoeken per 5 minuten per sleutel toe; de integratie ververst elke 2 tot 5 minuten, ruim onder die grens bij een
normaal aantal routes.

## Routes toevoegen

Kies op de integratiepagina **Route toevoegen**:

1. Naam, persoon (optioneel), van, naar en via (optioneel). Typ een stationsnaam of -code.
2. Wanneer: **nu** (live), **vertrekken om** of **aankomen om**.
3. Opties: extra overstaptijd, alleen stoptreinen, geen hogesnelheidstreinen, geen treinen met reserveringsplicht,
   toegankelijk reizen, en de terugroute toevoegen. Kies bij de tijd het **werkdag**-sjabloon voor beide richtingen.

Pas een route later aan met **Opnieuw configureren**; de entiteiten houden hun id. **Vertrekbord toevoegen** voegt een
stationsbord toe.

## De kaart

De kaart wordt automatisch toegevoegd; kies hem in de kaartkiezer (**NS**) of in YAML:

```yaml
type: custom:ns-trains-card
show_map: true         # kaart naast de lijst (of eronder op een smal scherm)
show_upcoming: true    # de reizen daarna
max_upcoming: 3
show_person: true      # naam en foto van de persoon bij de route
show_details: true     # haltes, sporen, overstappen, storingen
show_edit: true        # beheerders kunnen routes toevoegen, aanpassen en verwijderen
person: person.vincent # alleen routes van deze persoon (optioneel)
my_routes_only: false  # alleen de routes van de persoon die bij de ingelogde gebruiker hoort
height: 520            # hoogte in px op brede schermen
```

Tik op een route om hem op de kaart te zien, tik op een volgende reis om die te bekijken in plaats van de eerste.
De kaart gebruikt Esri-tegels (geen sleutel nodig) en Leaflet.

## Wie zit er in de trein

Personen met een route krijgen een sensor **Trein** (`none`, `at_station`, `boarding`, `on_train`) en een binaire sensor **In de trein**.
De attributen noemen de trein, de richting, de vorige en volgende halte met tijd en spoor, het eindstation en de vertraging.
Het attribuut `exit` zegt waar de persoon uitstapt, bij een trein van de eigen routes: het station, het spoor en de kant van de deuren,
de verwachte aankomst met de vertraging, de haltes die nog komen, de afstand die nog te gaan is en hoever de rit is in procenten
(`percent`). Dat is wat automatiseringen nodig hebben voor een live notificatie, bijvoorbeeld een Live Activity (iOS) of Live Update
(Android) van de Companion-app.

Zo beslist de integratie, met de locatie van de `person`-entiteit (de Companion-app) en de live treinposities van de NS:

- **In de trein:** de telefoon beweegt mee met een live trein: binnen een paar honderd meter en op treinsnelheid. Een trein van een
  eigen route telt direct; elke andere trein na twee keer achter elkaar, zodat een auto naast het spoor niet meetelt. Een trein die uit
  de feed valt (tunnel) wordt nog een paar minuten gevolgd.
- **Gaat instappen:** de persoon is op een station, er vertrekt binnen enkele minuten een trein van een van hun routes vanaf dat
  station, en ze zijn net aangekomen of stappen daar meestal in. Wie op een station werkt is er uren en stapt er nooit in: die blijft
  `at_station`. De integratie leert dit per persoon en station uit eerdere bezoeken (bewaard in de opslag van Home Assistant).
- Live posities worden alleen gevraagd als iemand als een trein beweegt, en elke paar seconden zolang een kaart met de trein open
  wordt bekeken.

De kaart toont bovenaan wie er in de trein zit; tik op iemand om de trein live op de kaart te volgen, met alle haltes.

## Services

| Service | Wat het doet |
| --- | --- |
| `ns_trains.plan_trip` | Eenmalig een reis plannen: `from_station`, `to_station`, optioneel `via_station`, `date_time`, `arrive_by`. Stations op naam of code. Geeft de reizen terug als service-antwoord. |
| `ns_trains.refresh` | Alle routes en borden nu verversen. |

## Privacy

Stationsnamen en tijden gaan met je sleutel naar de NS API, verder verlaat niets je Home Assistant. Diagnostics
verbergen de sleutel, routenamen en personen.

## Ontwikkelen

```
pip install -r requirements_test.txt
pytest
ruff check . && ruff format .
```

## Licentie

MIT, zie [LICENSE](LICENSE). Leaflet is BSD 2-Clause, zie `custom_components/ns_trains/www/LEAFLET-LICENSE.txt`.
