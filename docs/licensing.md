# Licences and attribution

What applies to this repository and to stages built with it. This is a summary, not legal advice.

### Spain
- PNOA-LiDAR 3rd coverage and MDT50 cm 3rd coverage: CC BY 4.0, CNIG/IGN. MDT05: CC BY 4.0, CNIG/IGN.
- SIOSE AR 2016–2018: CC BY 4.0, IGN; SIGPAC declared crops: CC BY 4.0, FEGA.
- Attribution written into exports: `Obra derivada de LiDAR-PNOA-cob3 2022-2025 CC-BY 4.0 scne.es`, `Obra derivada de MDT50cm-cob3 2022-2025 y MDT05 CC-BY 4.0 scne.es`, and `Obra derivada de sioseAR 2016-2018 CC-BY 4.0 scne.es; SIGPAC CC-BY 4.0 FEGA`.

## This repository

| Part | Licence |
|---|---|
| Code (`src/`, `scripts/`, `tests/`) | MIT OR Apache-2.0, at your option ([LICENSE-MIT](../LICENSE-MIT), [LICENSE-APACHE](../LICENSE-APACHE)) |
| Stage definitions (stage and project files, `examples/*/*.acrmg`, `examples/*/*/*.toml`) | CC BY-SA 4.0 ([locations/LICENSE](../locations/LICENSE)) |
| Example routes (`examples/*/*.kml`, `examples/*/*/*.route.geojson`) | ODbL 1.0: they follow OpenStreetMap roads ("© OpenStreetMap contributors") |
| Documentation (`docs/`, README) | MIT OR Apache-2.0, like the code |
| The name "ACR Map Generator" and its logo | not covered by the code licences: a modified version you distribute uses a different name, and may say it is based on ACR Map Generator |
| Official builds (the installer on the releases page) | the code licences, plus the [terms of use](../TERMS.md): a stage distributed in any form, and a video, stream or pictures of one, must credit the tool; selling needs permission first |

The licence of a program does not cover what it produces. Stages built with this tool carry the obligations of
their **source data** and of the **stage definition** they were built from. Following them is the responsibility of
whoever distributes a stage; the authors are not responsible for a stage that does not
([terms of use](../TERMS.md#your-responsibility)).

## Source data

The stages owe their ground to these open data sources; thanks to each of them (README, "Thanks to open data").

| Source | Licence | Obligation |
|---|---|---|
| IGN LiDAR HD (terrain) | Etalab Licence Ouverte 2.0 | attribute "© IGN – LiDAR HD (Etalab 2.0)"; commercial use allowed |
| IGN BD ORTHO (ground colour) | Etalab Licence Ouverte 2.0 | attribute "© IGN – BD ORTHO (Etalab 2.0)"; commercial use allowed |
| Welsh Government LiDAR (terrain and canopy in Wales) | Open Government Licence v3.0 | attribute "Contains Welsh Government information licensed under the Open Government Licence v3.0"; commercial use allowed |
| Maa- ja Ruumiamet elevation (terrain and canopy in Estonia) | the board's open data licence (1 January 2025) | commercial use and redistribution allowed; name the source and the date the data was obtained, with the licence link: "Elevation data *dd.mm.yyyy*, Republic of Estonia Land and Spatial Development Board (https://geoportaal.maaruum.ee/opendata-licence)" (the date is the day of Fetch) |
| IGN BD TOPO, BD CARTO, BD Forêt; RPG (ASP); BCAE 2 (ministry of agriculture) (land cover in France: fields, meadows, forest) | Etalab Licence Ouverte 2.0 | attribute "© IGN – BD TOPO, BD CARTO, BD Forêt; ASP/IGN – RPG; Ministère de l'Agriculture/IGN – BCAE 2; *dd.mm.yyyy* (Etalab 2.0)", the date the data was fetched; commercial use allowed |
| Estonian Topographic Database, ETAK (land cover in Estonia: fields, meadows, forest) | the board's open data licence (1 January 2025) | as above: "Estonian Topographic Database *dd.mm.yyyy*, Republic of Estonia Land and Spatial Development Board (https://geoportaal.maaruum.ee/opendata-licence)" |
| GUGiK elevation and point cloud (Poland) | free of charge, for any purpose; no named licence | none stated; stages name "Główny Urząd Geodezji i Kartografii (GUGiK), geoportal.gov.pl" |
| ICGC LiDAR terrain model (terrain in Catalonia) | CC BY 4.0 | attribute "© Institut Cartogràfic i Geològic de Catalunya (ICGC), CC BY 4.0"; commercial use allowed |
| Copernicus DEM GLO-30 (terrain outside France) | Copernicus WorldDEM-30 licence | free: reproduction, distribution, adaptation; with a stage made from it, the notice "produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved" and, in its licence or legal notice, "The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30"; no suggestion of endorsement |
| Copernicus Sentinel-2 (ground colour outside France) | Copernicus Sentinel data terms | free, commercial use allowed; attribute "Contains modified Copernicus Sentinel data" |
| OpenStreetMap (route finding only) | ODbL 1.0 | attribute "© OpenStreetMap contributors"; OSM-derived *data* must stay ODbL |

OSM is used to draw the line (the app's Route step follows OSM roads while drawing) and for road names, surfaces and side
roads; layers derived from OSM are flagged `osm_derived` in the manifest and never exported. The road the game gets
follows the stage's line: drawn along OSM roads, then refined on the LiDAR terrain, point cloud and aerial imagery;
its heights and width are measured from LiDAR. A project holds a few OSM-derived things per stage: its line where it
still follows OSM as drawn and, when the route file has no surface placemarks, the points where the surface changes
(from OSM `surface` / `highway` tags). These are a handful of facts per stage, which we treat as an
insubstantial extract under ODbL, not an OSM database (see the OSM Foundation's
[Substantial guideline](https://osmfoundation.org/wiki/Licence/Community_Guidelines/Substantial_-_Guideline):
fewer than 100 features, not extracted systematically). So a built stage is a produced work that needs the OSM
attribution but does not have to be released under ODbL. `<stage>/build/manifest.json` lists the attribution per
stage.

## Crediting the tool

Exports carry a tool credit next to the data attribution: `sources.credit` / `sources.url` in the Stage IR and
`producer.credit` / `producer.url` in the package. In the game, the location's info box says, in this order: the
project's description, who made it (the project file's `[author]`: name, email, url), "Made with ACR Map Generator" and
the open data's credit, short (names of the data and their makers, without links or dates; the full credit is in each
stage's `CREDITS.md`). One text for all the stages of the location.

**The official builds** (the installer on the releases page) are free to use, under the [terms of use](../TERMS.md)
the installer asks you to accept: a stage made with one, whenever it is distributed (free or paid, in any form),
must keep that credit ("Made with ACR Map Generator" and the repository's link) and name ACR Map Generator with a
link to the repository where it is published (its download page, release notes or description). A video, a stream or
pictures of such a stage name the tool the same way in their description, with the open data's attribution from the
stage's `CREDITS.md`. Free distribution needs nothing more; sharing is the default, so selling needs permission first:
ask in an issue.

## CREDITS.md: the credits that go with a stage

Every stage carries its credits in one file, `CREDITS.md`, Markdown that reads as plain text too: the stage and its
location, who made it (the project's `[author]`: name, the email only when one is given, website), the tool, the
licence of the stage's design, and the open data it was built from (each attribution, the data, what it is used for,
its licence and link, from `build/manifest.json`), then what to keep when sharing it.

- **Build** writes it into the Stage IR: `<stage>/stage_ir/<IR id>/CREDITS.md`.
- **Install** writes it again from the project as it is then, beside the stage's files:
  `zz_acrmg_s_<id>_P.CREDITS.md`, named like them, so it goes into the game's `~mods` with them, comes out with
  them on Remove, and goes along when someone shares the files. 8 · Install opens it (Credits) or shows it in its
  folder.

The [terms of use](../TERMS.md) ask whoever distributes a stage to keep it with the stage.

**For a video's description:** 📋 Copy credits, beside Credits in 6 · Build (the Stage IR's row) and 8 · Install (each
stage's row), puts the same credits on the clipboard as a few plain lines to paste: the stage and its location, who
made it (name and website, no email), "Made with ACR Map Generator, an open-source tool" and the link, the design's
licence, and the open data short, as the game's info box gives it (each maker named once, each licence's link
once) but with the date the data was obtained where the licence asks for it (Estonia's), then `#AssettoCorsaRally #ACRMG #ACRMapGenerator`. No Markdown, and no angle brackets
(YouTube refuses them). The full credit stays in CREDITS.md.

## The stage design's licence

A project names the licence of its stage design (its routes, stage files and placements) in its project file,
`[project] licence`: `CC BY-SA 4.0`, `CC BY 4.0`, `CC0 1.0` or none (the Location panel, Licence of the design).
A new project starts with **CC BY-SA 4.0**, as the examples are; `CREDITS.md` names it.

## Stage definitions (CC BY-SA 4.0)

A stage file is a small dataset (route, surfaces, notes). If you publish a stage built from it, credit the stage
file and its contributors. If you publish a modified stage file, share it under CC BY-SA 4.0.

## Built mods

Building a Stage IR into Assetto Corsa Rally (acr-extrastages) uses assets from your own copy of the game.
Whether and how such mods may be distributed is governed by the game's terms, not by this repository: its end user
licence agreement (EULA), <https://store.steampowered.com/eula/3917090_eula_0>.

## Names

`[stage] name` (the menu name) uses place names only. Event names such as "Tour de Corse", "WRC" or "Rallye de France" are
trademarks. Stage files may mention them as factual references (e.g. which event used a road), but not as product names.
