# Third-party notices

ACR Map Generator is licensed under MIT OR Apache-2.0 (see [LICENSE-MIT](LICENSE-MIT) and
[LICENSE-APACHE](LICENSE-APACHE)). This file lists the software it uses and the data it downloads.
Licences were read from the installed packages' metadata for the versions pinned in `uv.lock`, not
from memory.

**This repository contains no game files** (no assets, archives or mappings from *Assetto Corsa Rally* or any
other game) and no downloaded geodata. Data is fetched at run time into the git-ignored `data/` folder. The only
game imagery is three menu screenshots in `builder/docs/media/`, part of the upstream builder documentation.

### Spain (IGN/CNIG and FEGA)
- PNOA-LiDAR 3rd coverage, MDT50 cm 3rd coverage, MDT05: CC BY 4.0.
- SIOSE AR 2016–2018 and SIGPAC declared crops: CC BY 4.0.

## Bundled source: `builder/`

`builder/` is **ACR Extra Stages** by cherrymcgerry ([cherrymcgerry/acr-extrastages](https://github.com/cherrymcgerry/acr-extrastages)),
MIT OR Apache-2.0, included as a git subtree from the fork
[icq4ever/acr-extrastages](https://github.com/icq4ever/acr-extrastages) (branch `feature/ir-stages`, which adds
building from a Stage IR). Its own licence files ([builder/LICENSE-MIT](builder/LICENSE-MIT),
[builder/LICENSE-APACHE](builder/LICENSE-APACHE)) and third-party notices
([builder/THIRD_PARTY_NOTICES.md](builder/THIRD_PARTY_NOTICES.md)) apply to everything under `builder/`.

## Python packages (run time)

Installed by `uv` from PyPI; none of their code is copied into this repository.

| Package | Version | Licence | Used for |
|---|---|---|---|
| [NumPy](https://numpy.org) | 2.5.4 | BSD-3-Clause (bundled parts: 0BSD, MIT, Zlib, CC0-1.0) | arrays throughout |
| [SciPy](https://scipy.org) | 1.18.1 | BSD-3-Clause | KD-trees, Delaunay, distance transforms, filters |
| [Matplotlib](https://matplotlib.org) | 3.11.2 | Matplotlib License (PSF-based) | preview and menu images |
| [rasterio](https://github.com/rasterio/rasterio) | 1.5.2 | BSD-3-Clause | GeoTIFF reading and writing |
| [pyproj](https://github.com/pyproj4/pyproj) | 3.8.0 | MIT | coordinate transforms |
| [lazrs](https://github.com/laz-rs/laz-rs-python) | 0.9.0 | MIT | decompressing LiDAR point cloud chunks (COPC/LAZ) |
| [Requests](https://requests.readthedocs.io) | 2.34.2 | Apache-2.0 | HTTP downloads |
| [pydantic](https://github.com/pydantic/pydantic) (+ pydantic-core 2.50.4) | 2.14.3 | MIT | stage file schema |

Native libraries inside the binary wheels: rasterio's wheels bundle **GDAL 3.12.2** (MIT) and its dependencies;
pyproj's wheels bundle **PROJ 9.8.1** (MIT). Their licence files ship inside the wheels.

## GUI (optional, `--extra gui`)

| Package | Version | Licence | Used for |
|---|---|---|---|
| [pywebview](https://pywebview.flowrl.com) | 6.2.1 | BSD-3-Clause | the desktop window |
| [Bottle](https://bottlepy.org) | 0.13.5 | MIT | pywebview's local web server |
| [Send2Trash](https://github.com/arsenetar/send2trash) | 2.2.0 | BSD-3-Clause | Delete stage: its folder into the recycle bin |
| [pythonnet](https://github.com/pythonnet/pythonnet) / clr-loader | 3.2.1 / 0.3.1 | MIT / MIT | pywebview on Windows (WebView2) |
| proxy_tools, cffi, pycparser, typing_extensions | 0.1.0, 2.1.1, 3.12, 4.16.0 | MIT, MIT-0, BSD-3-Clause, PSF-2.0 | their dependencies |
| [PySide6](https://doc.qt.io/qtforpython-6/) (+ shiboken6, Qt WebEngine) / [QtPy](https://github.com/spyder-ide/qtpy) | 6.12.1 / 2.4.3 | LGPL-3.0-only (of LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only) / MIT | pywebview on Linux (Qt) |
| [piper-tts](https://github.com/OHF-Voice/piper1-gpl) | 1.8.0 | GPL-3.0-or-later | the co-driver's voice on Linux (`gui/speech.py`, `tts.py`) |
| [ONNX Runtime](https://onnxruntime.ai) (+ protobuf, flatbuffers, packaging, pathvalidate) | 1.32.0 | MIT (BSD-3-Clause, Apache-2.0, Apache-2.0 OR BSD-2-Clause, MIT) | piper-tts's model runtime |

On Linux the GUI loads piper-tts, which is GPL-3.0-or-later, into its own process. Nothing of it is in this repository
and no binaries are distributed from it: `uv` installs it from PyPI on your machine. Anyone who bundles the GUI with
piper-tts into a program they distribute has to follow the GPL for that bundle. Piper's voice models are not installed
with it: `acr-map-generator tts-voice` fetches them from [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices)
into `data/tts/` (git-ignored), each under the licence in its model card.

**Bundled:** [Inter](https://rsms.me/inter/) 4.1 (SIL Open Font License 1.1, © The Inter Project Authors), the type of
the GUI page, is copied unchanged into `src/acr_map_generator/gui/web/vendor/inter/` (`InterVariable.woff2`) with its
`LICENSE.txt`. [JetBrains Mono](https://www.jetbrains.com/lp/mono/) 2.304 (SIL Open Font License 1.1, © The JetBrains
Mono Project Authors), the GUI page's fixed-width type, is copied unchanged into
`src/acr_map_generator/gui/web/vendor/jetbrains-mono/` (`JetBrainsMono-Regular.woff2`, `JetBrainsMono-Bold.woff2`) with
its `OFL.txt` as `LICENSE.txt`. [Barlow](https://github.com/jpt/barlow) 1.408 (SIL Open Font License 1.1, © 2017 The
Barlow Project Authors), the title of the printed pacenotes, is copied unchanged into
`src/acr_map_generator/gui/web/vendor/barlow/` (`Barlow-Bold.ttf`, from Google Fonts) with its `OFL.txt` as
`LICENSE.txt`. [Leaflet](https://leafletjs.com) 1.9.4 (BSD-2-Clause, © Volodymyr Agafonkin, CloudMade), the map
library of the GUI page, is copied unchanged into `src/acr_map_generator/gui/web/vendor/leaflet/` with its
`LICENSE`. [three.js](https://threejs.org) 0.160.0 (MIT, © three.js authors), the 3D view of a Stage IR, is copied
unchanged into `src/acr_map_generator/gui/web/vendor/three/` (`three.module.min.js` and, under `addons/`, the
GLTFLoader, OrbitControls and BufferGeometryUtils modules) with its `LICENSE`. [Twemoji Country Flags](https://github.com/talkjs/country-flag-emoji-polyfill)
0.1.10 (the font: MIT, © 2022 TalkJS; its flag art from [Twemoji](https://github.com/twitter/twemoji), CC BY 4.0,
© Twitter, Inc and other contributors), the countries' flags beside their codes, is copied unchanged into
`src/acr_map_generator/gui/web/vendor/twemoji-flags/` (`TwemojiCountryFlags.woff2`) with its `LICENSE.md`. [i18next](https://www.i18next.com) 27.2.12 (MIT, © 2011-present i18next), the app's
text in more than one language, is copied unchanged into `src/acr_map_generator/gui/web/vendor/i18next/`
(`i18next.min.js`, its UMD build) with its `LICENSE`.

The GUI map shows tiles from OpenStreetMap (© OpenStreetMap contributors, under the OSM tile usage policy) and
IGN's Géoplateforme WMTS (BD ORTHO and BD ORTHO IRC, Etalab Licence Ouverte 2.0), loaded by the window as you
look at the map.

## Development tools

| Tool | Version | Licence |
|---|---|---|
| [pytest](https://pytest.org) | 9.2.0 | MIT |
| [Ruff](https://docs.astral.sh/ruff) | 0.17.5 | MIT |
| [uv](https://docs.astral.sh/uv/) / uv_build | – | MIT OR Apache-2.0 |

## Formats and specifications

- **Stage IR** (`acrxs/stage-ir` v2) is defined by [acr-extrastages](https://github.com/cherrymcgerry/acr-extrastages)
  (MIT OR Apache-2.0). This tool writes files in that format. The surface codes and physical material names in
  `export/stage_ir.py` follow its `config/surface-map.toml`. The builder itself is bundled in `builder/` (see above);
  the Python generator in `src/` does not use its code.
- **glTF 2.0** (Khronos Group) is written by our own minimal writer (`export/gltf.py`).

## Data downloaded at run time

| Data | Provider | Licence | Attribution |
|---|---|---|---|
| Terrain (LiDAR HD MNT) | IGN, via the Géoplateforme WMS-R | Etalab Licence Ouverte 2.0 | © IGN – LiDAR HD (Etalab 2.0) |
| Roads | OpenStreetMap, via the Overpass API (overpass-api.de, else overpass.openstreetmap.fr and other public instances) | ODbL 1.0 | © OpenStreetMap contributors |
| Aerial imagery (BD ORTHO) | IGN, via the Géoplateforme WMS-R | Etalab Licence Ouverte 2.0 | © IGN – BD ORTHO (Etalab 2.0) |
| Aerial imagery of other countries | swisstopo, basemap.at, IGN Spain, ČÚZK, Estonian Land Board, USGS, GSI Japan, MRNF Québec | each its own: [docs/data-sources.md](docs/data-sources.md#aerial-imagery) | as listed there |
| Land cover in France (BD TOPO, BD CARTO, BD Forêt V2, RPG, BCAE 2) | IGN; ASP (RPG); the ministry of agriculture (BCAE 2); via IGN's Géoplateforme WFS | Etalab Licence Ouverte 2.0 | © IGN – BD TOPO, BD CARTO, BD Forêt; ASP/IGN – RPG; Ministère de l'Agriculture/IGN – BCAE 2; with the date (Etalab 2.0) |
| Land cover in Estonia (ETAK) | Maa- ja Ruumiamet (Estonian Land and Spatial Development Board) | the board's open data licence | Estonian Topographic Database, with the date and the licence link: [docs/licensing.md](docs/licensing.md#source-data) |
| Satellite imagery | Copernicus Sentinel-2, via Earth Search on AWS | Copernicus Sentinel data (free, with attribution) | Contains modified Copernicus Sentinel data |

Bundled data: `src/acr_map_generator/core/borders.geojson`, simplified from [Natural Earth](https://www.naturalearthdata.com/)
1:10m admin-0 and admin-1 boundaries (public domain; no attribution required, credited here).

See [docs/licensing.md](docs/licensing.md) for what this means for stages you build.

## Optional external programs

- [Blender](https://www.blender.org) (GPL-2.0-or-later) runs `scripts/blender_view_package.py` for previews.
  The script only uses Blender's Python API and is not part of Blender.
