# Stage file format (`acrmg/stage` version 1)

A stage is one TOML file in its own folder in the location's project, `<location>/<stage>/<stage>.toml`; the
project file `<location>.acrmg` holds the menu location (`[location]`). The stage id is `<location>_<stage>`
(`la_fauge/ss1/ss1.toml` is `la_fauge_ss1`; lowercase letters, digits, underscores). The layout and how
to get stages there: [projects.md](projects.md). The stage's line is not in this file: it is in its route file
beside it, `<stage>/<stage>.route.geojson` ([projects.md](projects.md#route-files)), and the build follows it as the
road's centre line as it is. The models in `src/acr_map_generator/core/stage.py`
are the source of truth; this page explains them. Make a file with `import-route --all <route file>`
([route-import.md](route-import.md)) or `new <id>` (copies [`locations/_template.toml`](../locations/_template.toml)),
then `validate <id>`.

The format is ACRMG's own and follows **Assetto Corsa Rally's** own structure: a menu location, a stage, three timed
sectors and a stop zone. Surfaces use ACR's physical material names. It replaces an earlier format that was
modelled on rally-maps.com stage pages (see [From the deprecated format](#from-the-deprecated-format)).

## How it maps to ACR

| Stage file | ACR |
|---|---|
| `[location]` (in the project file) | `DT_TracksLocations` row: menu location, country, surface category; the weather's region |
| `[stage]` | `DT_Tracks` / `DT_TracksVariants` row: the stage's menu name |
| `[timing] start` | `RaceSector0`: start line; the car waits and the start trigger stands just before it |
| `[timing] splits` | `RaceSector1` .. `RaceSectorN-1`: none (two at 1/3 and 2/3), or two or more, a sector more than splits; the game's own stages have 2 to 5 (#209) |
| `[timing] finish` | `RaceSectorN`: flying finish |
| `[timing] stop` | `BC_EndSequenceTrigger`: stop zone, stop marshal, post-race camera |
| `route.surface`, `[[route.surfaces]]` | physical materials `PM_SurfaceTarmacSmooth`, `PM_SurfaceGravelHard`, `PM_SurfaceGravelFine` |
| (computed) | `Length`, `Elevation`, `ElevationAtStart`, `StartLocation` (the timing start), the surface mix, the `Sectors[]` and the `DifficultyLevel` (estimated from the pacenotes, #415) and `AverageRoadWidness` (the median width of the timed gates, #418) |

Values ACR shows in the menu are measured at build time from the LiDAR road, not typed in.

## Example: route file to stage file

The route file [`tests/fixtures/la_fauge/la_fauge.kml`](../tests/fixtures/la_fauge/la_fauge.kml) has one folder per stage: its name
is the stage code and its description the place (the menu name), the line in it is just `route`, the placemarks need no stage code, and a `sideRoads` folder holds the
side roads (shortened):

```xml
<Folder><name>SS1</name><description>Maurines</description>
  <Placemark><name>route</name>         <LineString><coordinates>3.1069478,44.8680351,0 ...</coordinates></LineString></Placemark>
  <Placemark><name>start</name>         <Point><coordinates>3.1056605,44.8677550,0</coordinates></Point></Placemark>
  <Placemark><name>TarmacSmooth</name>  <Point><coordinates>3.0929007,44.8660401,0</coordinates></Point></Placemark>
  <Placemark><name>split</name>         <Point><coordinates>3.0875168,44.8676995,0</coordinates></Point></Placemark>
  <Placemark><name>split</name>         <Point><coordinates>3.0850540,44.8782800,0</coordinates></Point></Placemark>
  <Placemark><name>finish</name>        <Point><coordinates>3.0856004,44.8851241,0</coordinates></Point></Placemark>
  <Placemark><name>stop</name>          <Point><coordinates>3.0840181,44.8853458,0</coordinates></Point></Placemark>
  <Placemark><name>GravelHard</name>    <Point><coordinates>3.1034553,44.8690438,0</coordinates></Point></Placemark>
  <Placemark><name>TarmacSmooth</name>  <Point><coordinates>3.1069478,44.8680351,0</coordinates></Point></Placemark>
  <Folder><name>sideRoads</name>
    <Placemark><name>tertiary TarmacSmooth</name> <LineString><coordinates>3.1069478,44.8680351,0 ...</coordinates></LineString></Placemark>
    ...
  </Folder>
</Folder>
```

Importing it (the app's Import, or `uv run acr-map-generator import-route --all <route file>`) makes the project
`la_fauge/` and turns each folder into a stage there: its route file (the line, the placemarks, the side roads) and
its stage file. The project file `la_fauge.acrmg`:

```toml
schema = "acrmg/project"
version = 1
app_version = "0.4.0"              # the app that saved the project last

[location]                         # import: the file's name (the KML document), for a new location
id = "la_fauge"
name = "La Fauge"
country = "FR"                     # import: from the position
weather = "Alsace"                 # optional, the app's Location panel: the game region whose weather the
                                   # stages draw from (Wales, Greece, Alsace, MonteCarlo, Sweden, Livigno); none: auto,
                                   # by the country's climate, else the latitude
tile_zoom = 1.3                    # optional, 7 · Menu: where an own tile.png is cropped (docs/menu-images.md)
tile_x = 0.6

[author]                           # import, and the app's Save: the route file's author (KML atom:author)
name = "Yi donghoon"
email = "icq4ever@gmail.com"       # optional
url = "https://studio42.kr"        # optional

[install]                          # optional, the app's Install (8)
edge_posts = true                  # the builder's white posts along both road edges, a check of the road's width
                                   # (not real posts); default: none
```

and the first stage, `ss1/ss1.toml` (as in [`tests/fixtures/la_fauge/ss1/ss1.toml`](../tests/fixtures/la_fauge/ss1/ss1.toml);
shortened, comments mark who filled in what):

```toml
schema = "acrmg/stage"
version = 1
notes = ""                         # by hand

[stage]
name = "Maurines"                  # import: the folder's description (folder "SS1"), or the name after the code ("SS1 Maurines"); the place, on every Save
title = "SS1 Maurines"             # import: code and place; both follow the place on every Save

[event]
code = "SS1"                       # import: first word of the folder name

[source]                           # import
file = "la_fauge.acrmg"
line = "SS1"
imported = 2026-12-01
author = "Yi donghoon"              # import: the KML's atom:author (with author_email, author_url)

[route]
roads = ["D 413", "D 13"]          # import: OSM refs along the line
# length_km = 0.0                 # by hand: published timed length, when there is one
surface = "TarmacSmooth"           # import: 'TarmacSmooth' at the line start
# edges_from_imagery = false      # by hand: road edges from the terrain only (on: the aerial imagery's where it shows)

[[route.surfaces]]                 # import: 'GravelHard', 'TarmacSmooth' along the line
surface = "GravelHard"
# look = "wales"                   # import: 'GravelHard wales'; none: the kind's own road look
lat = 44.8690471
lon = 3.1034585

[[route.surfaces]]
surface = "TarmacSmooth"
lat = 44.8660435
lon = 3.0928983

[timing]                           # import: 'start' / 'split' x 2 / 'finish' / 'stop'
start = { lat = 44.8677550, lon = 3.1056605 }
splits = [
  { lat = 44.8676926, lon = 3.0875086 },
  { lat = 44.8782850, lon = 3.0850394 },
]
finish = { lat = 44.8851119, lon = 3.0855985 }
stop = { lat = 44.8853474, lon = 3.0840193 }

[junctions]                        # import: the folder sideRoads
from_file = true

[[junctions.side_roads]]
name = "tertiary"
surface = "TarmacSmooth"
points = [[3.1069478, 44.8680351], ...]

[terrain]                          # template defaults
crs = "EPSG:2154"

[export.stage_ir]                  # template: the stage id
id = "la_fauge_ss1"
```

## Who fills in what

| Field | Filled by | From |
|---|---|---|
| the line (route file, not this file) | the app (drawn, imported, refined in Build), `import-route` | the route file's line |
| `[route] roads` | `import-route` | the line, matched to OSM roads |
| `[route] surface`, `[[route.surfaces]]` | `import-route` | surface placemarks; without any, `--surface`, else OSM (tarmac / `--gravel`) |
| `[timing]` | `import-route` | `<code> start / split / finish / stop` placemarks |
| `[source]` | `import-route` | the file, the stage's folder or line name, the file's author |
| `[stage] name`, `title`; `[event] code` | `import-route` (new file only) | the stage's folder name (or line name) `<code> <place>` |
| project file: `[location]` id, name, country | `import-route` (new location), then you | the route file's name and position; the menu name is yours to set |
| project file: `[location] surface` | you, optional | default: measured |
| `[event]` name, year, date; `notes`; `[[links]]` | you, optional | |
| `[route] length_km` | you, optional | the published timed length, for comparison |
| `[export.package] id` | **you**, when you want one | package folder name (optional: the Blender viewer's stage package) |
| `[terrain]`, `[export.stage_ir]` | template | edit only to change the CRS, margin, IR id or variants |
| length, elevations, width, surface mix, sectors | the build | measured from LiDAR, never in the file |

Running `import-route` again on an existing stage replaces only `[route]`, `[timing]`, `[junctions]` and `[source]`,
so your fields stay; an existing project file is left as it is. A new stage file keeps `TODO` in the "you" fields until you fill them in; `validate` lists them.

## Tables

### Top level

| Key | |
|---|---|
| `schema`, `version` | `"acrmg/stage"`, `1` |
| `notes` | free text about the real stage; never used for geometry |

### `[location]`: the menu location (in the project file)

The project holds it once, in its project file `<location>.acrmg` (`schema = "acrmg/project"`, `version = 1`,
`app_version`; 0.2.0 called it `location.toml`, schema `acrmg/location`), for all its stages. A stage file from
before locations had it in the stage file itself; that still reads, as long as it agrees with the project file.

| Key | |
|---|---|
| `id` | lowercase id, the project folder's name (`validate` notes a difference); the folder holds its logo and tile ([menu-images.md](menu-images.md)) |
| `name` | menu name, e.g. "Lozère" |
| `country` | ISO 3166-1 alpha-2, e.g. "FR" |
| `surface` | optional menu category: `Gravel`, `Tarmac` or `Snow`. Default: the longer of Gravel / Tarmac over the timed length |

Stages with the same location are listed together.

The project file also has the location's `[author]` (`name`, optional `email` and `url`): who made its routes, the
route file's author. The import writes it for a new location (and for one without it), and the app's Save keeps it
the same as the route file's. Each stage file has it too, in `[source]` (`author`, `author_email`, `author_url`), so a
stage file shared on its own keeps its credit.

Its `[project]` table holds the location's `description` (the route file's) and `licence`, the licence of the stage
design: `CC BY-SA 4.0` (a new project's), `CC BY 4.0`, `CC0 1.0`, or none. Each stage's `CREDITS.md` names it
([licensing.md](licensing.md#the-stage-designs-licence)).

The `[project]` description and the `[author]` are also the first words of the location's info box in the game's menu
([licensing.md](licensing.md#crediting-the-tool)); changing them makes the installed stages out of date.

### `[stage]`

| Key | |
|---|---|
| `name` | menu name: places only, no event trademarks |
| `title` | internal name, may mention the event |

The menu name goes into the Stage IR at Build, and the game takes it from there. A stage renamed since its last Build
is built again before it is installed (only the Stage IR step reruns): 7 · Menu shows the new name with the one it was
built with, and 8 · Install does not install it until then, so the game never lists a name the project no longer has.

### `[event]` (optional)

The real event: `name`, `year`, `code` (stage code, e.g. "SS1"), `date`.

### `[source]` (written by `import-route`)

Where the route came from: `file` (file name only, never a local path), `line` (the line's name), `imported`
(date), `note`, and who made the route file: `author` (a name or nickname), `author_email` and `author_url` (a
website, a GitHub page; both optional). The author comes from the KML document's `atom:author` (set in the GUI).
They are published with the stage file: leave the email out if it should not be.

### `[route]`

| Key | |
|---|---|
| `roads` | OSM `ref`s the line follows (for reference: the line is the road) |
| `length_km` | optional published timed length (start to finish); the route step prints the difference |
| `surface` | surface at the line start, one of the surfaces below, e.g. `TarmacSmooth`, `GravelHard`, `GravelFine` |
| `look` | optional: the road's look in the game at the line start (see Road looks below); none: its kind's own |
| `[[route.surfaces]]` | `surface`, `look` (optional), `lat`, `lon`, `note`: the surface and look **from this point on**, until the next change |

The line (in the route file) runs from the **line start**, where the road begins in the game, to the **line end**.
The road before the start line is the run-up, and the road after the stop is what is left of the road. The build
uses the line as the road's centre line as it is (not snapped to OSM, not smoothed); only its heights, width and
crossfall come from the terrain.

Surfaces are ACR's registered physical materials (`PM_Surface<name>`), named as the game names them. The table is
`src/acr_map_generator/core/surfaces.py`; which stock stages use which, and every material in the game, are on the
wiki page [Surfaces](https://github.com/icq4ever/ACRMapGenerator/wiki/Surfaces).

| Value | Menu category | Co-driver call | Used by the stock stages | For a road |
|---|---|---|---|---|
| `TarmacSmooth` | Tarmac | `OnAsphalt` | Alsace, Monte Carlo, the tarmac stretch of Greece Elatia | yes |
| `GravelHard` | Gravel | `OnGravel` | Wales (Hafren North, Hafren South) | yes |
| `GravelFine` | Gravel | `OnGravel` | Greece (Elatia, Loutraki) | yes |
| `SnowSweden`, `DeepSnowSweden`, `SnowBankSweden` | Snow | `OnSnow` | Sweden (Vargåsen, Fredriksberg) | yes |
| `DeepSnowLivigno`, `IceLivigno` | Snow | `OnSnow` / `OnIce` | the Livigno ice driving school | yes |
| `Rock` | Gravel | `OnGravel` | loose rocks beside the road (Greece Loutraki), not the road | untested (a gravel-type surface) |
| `Concrete` | Tarmac | `OnConcrete` | roadside kerbs, gutters and walls (Alsace, Monte Carlo), not the road | short stretches only: the game treats it as a kerb (vibration, double tyre wear) |
| `Cobblestones` | Tarmac | `OnAsphalt` | one small object (Alsace Saverne), not the road | experimental: looks unfinished in 0.7 (snow surface type, snow dirt) |
| `Grass`, `GrassGreece`, `GrassWales`, `GrassFinland`, `Sand` | Gravel | `OnGravel` | off the road (verges, fields); `Sand` nowhere | no: marked "not a valid track" in the game |

For a gravel road choose by the stock stage it is like: Welsh forest roads → `GravelHard`, Greek roads → `GravelFine`.
`GravelHard` has a little more grip (0.77 dry against 0.74) and is firmer; `GravelFine` rolls heavier. The settings
of every surface, as read from the game: wiki page
[Surfaces](https://github.com/icq4ever/ACRMapGenerator/wiki/Surfaces#material-settings).

#### Road looks

How a stretch is drawn is separate from how it drives: each stretch of `TarmacSmooth`, `GravelHard`, `GravelFine` or
`SnowSweden` can take a `look` for its surface's kind: the road of one of the game's own stages, or a dirt road (the table is
`ROAD_LOOKS` in `core/surfaces.py`). In the route file it is a word after the surface (`GravelHard wales`); in the app,
Terrain's surface stretches and Route's surface placemarks have a look menu beside the surface's. For gravel the menu lists the
game's gravel roads under Gravel and the dirt roads under Dirt.

| Kind | `look` |
|---|---|
| Tarmac | `montecarlo`, `alsace`, `alsace_dark`, `greece` (Elatia's asphalt) |
| Gravel | `wales` (Hafren's), `greece` (Loutraki's), `elatia`; dirt roads: `dirt` (light, packed soil), `dirt_stony` (soil mixed with small stones), `dirt_dark` (a brown forest road), `dirt_red` (red-brown clay) |
| Snow | `vargasen` |

The game has no road of dirt: the four dirt looks are Elatia's gravel road with the game's own soils in its layers (the
wheel tracks, the loose soil between and beside them, the outermost edge), and like every look they change only how the
road is drawn: it drives as its surface (`GravelFine dirt` as `GravelFine`). A gravel ditch beside one is drawn in the road's soil
(that of its loose middle and sides) instead of Wales' grey gravel, and drives as gravel still; concrete and earth ditches stay as they are.
The dust and tyre marks are Greece's, with `dirt_dark` Wales' mud; the game has no red dust.
Of Loutraki's loose stones (below) `dirt_stony` gets half and `dirt` about a seventh. On `dirt_dark` and `dirt_red` those pale
patches look strewn on, so they get Hafren's single stones instead, 40 % of them (`DIRT_STONES`): Hafren's grey ones on the dark
forest road, the same stones in Alsace's warmer material on the red clay. The game's stone materials are laid as they are, not
tinted, so each soil takes the set whose colour sits best on it.

A stretch without a look takes its kind's own (the builder's): Monte Carlo's asphalt; Loutraki's gravel for a stage
that is mostly `GravelFine`, else Hafren's. Other surfaces (concrete, cobblestones, rock, grass, deep snow, ice) take
no look. The Stage IR carries each stretch's look and the builder's style for it (`surface_segments`), and the builder
draws each road triangle in its stretch's style.

A gravel stretch drawn as Loutraki's or Elatia's gets that road's loose stones (`export/pebbles.py`): the game's patches of a dozen
small stones, lying on the road up to its edge, where the grass begins, as many as on the game's stages by the distance from the edge
(dense along the sides, few in the middle). They have no collider, keep off side roads and their mouths, lined ditches and walls, and are at most 200,000,
thinned evenly past that; a twentieth to a tenth of the road is swept clean; the builder fades them out 80-100 m from the camera (`[objects] pebble_cull_m`).
A gravel stretch drawn as Hafren's gets that road's single stones under the same rules: about 2.3 per m² in loose clumps, most along both
sides, a ridge of them in the middle and few in the wheel tracks.
An asphalt stretch in either of Alsace's looks gets that region's single stones along the line where the asphalt ends (about 17,000 a
km, as Munster; on both sides for stretches of about 300 m, on half of the road), under the same rules; Monte Carlo's and Greece's asphalt none.
`[roadside] loose_stones_pct` lays fewer or more of all of them.

### `[timing]`

Points as `{ lat, lon, note }`. Every key is optional.

| Key | Default when missing |
|---|---|
| `start` | 80 m after the line start |
| `splits` | none or two; none = at 1/3 and 2/3 of the timed length |
| `finish` | 150 m before the line end |
| `stop` | the game's distance after the finish (the host stage's) |

A `start` is used where it is; the build warns when the road there is not straight, level (< 5 %) and wide
(≥ 4.5 m) for 30 m on both sides (in a first test ACR's start procedure did not trigger on a bend; a start
narrower than 4.5 m did not start either: the app shows it as an error and Install asks first, #90). Without a
`start`, the build moves it forward to the first such spot, which changes the timed length.
With a `start`, the whole road from the line start is kept. Without one, 80 m of run-up are kept. After the `stop`,
at most 150 m of road are kept (the line may run on past it: the rest is not built); without a `stop`, 150 m after
the finish.

### `[[variants]]` (optional, written by the app)

Other ways to drive the stage, at most 10, listed beside it in the game's menu under the same stage: a shorter one, the
other direction, or both (1 · Route, under the stage in the Stages list). They share the stage's level: its ground, road and scenery are built once.
Each has its own timing, calls, length, menu map and elevation.

```toml
[[variants]]
name = "reverse"
reverse = true

[[variants]]
name = "short"
label = "Maurines - Pont"
start = { lat = 44.8712345, lon = 2.9812345 }
finish = { lat = 44.8812345, lon = 2.9912345 }
```

| Key | Meaning |
|---|---|
| `name` | its folder in the Stage IR and its row in the game: lower case letters, digits and `_`; not `full` |
| `label` | its name in the menu; without it, the stage's with `name`: "Maurines (Reverse)" |
| `reverse` | true: driven from the route's end to its beginning |
| `start`, `splits`, `finish`, `stop` | as in `[timing]`, in the order this variant meets them. A `start` or `finish` left out is the full stage's; in reverse, its finish is the start and its start the finish, moved where the road leaves too little room. No splits: at 1/3 and 2/3; one alone is kept (the app adds them one at a time) and left out by the build, as the full stage's one split placemark. The app's + Opposite direction gives a new one the full stage's splits turned round, numbered in the order it meets them; + Shorter gives none. In 1 · Route, with a variant open, the tree lists these under it (the full stage's it takes faded), the map shows only them, and a start, finish, stop or split clicked on the road (E) is its own |
| `pacenotes` | its calls changed by hand, as the edits of [Pacenote edits](#pacenote-edits-stagepacenotesjson-optional-written-by-the-app). The app writes them in `<stage>.pacenotes.json` (`"variants"`), which wins over these. One in the stage's direction has the full stage's changes too, under its own, but none outside its start and finish; a shorter reversed one has those of the stage's reverse the same way ([below](#pacenote-edits-stagepacenotesjson-optional-written-by-the-app)) |
| `replay` | its own replay cameras set by hand and places turned off (5 · Cameras, with it chosen), as `[replay]` has the full stage's, in a sub-table after its keys: `[variants.replay]` with `cameras` and `off`. When it is made in the app it takes the full stage's beside its road (its start to its stop): the cameras the last build placed and those set by hand, as its own set by hand, and the places turned off; with none to take (nothing built or set) it is empty and the build places them all. From then on each is its own. Empty: its own, none set. Without it (a stage file from before): the full stage's `[replay]` |
| `rally` | its own rally day items (3 · Props, with it chosen): the control signs with the canopy tent, the radio and medical points, the vehicles, the course marking and the chicanes, as the entries of `[rally] objects` (`rally = [ { kind = "start", at = [lon, lat], heading = 328.5 }, ... ]`, one entry a line). None of the other kinds: those stand once, in `[rally] objects`, for every drive. Without it: none placed yet; `rally = []`: all taken away |

In 6 · Build, with a variant chosen in the list under the stage, the panel shows its timed length, its heights and its
start line as the last build made them, and its Stage IR (`variants/<name>/stage.json`, with the full stage's terrain
and credits); the map shows its road and timing with the rest of the road faded, and 3D its road on the full stage's
level. Its start is moved in 1 · Route, not there. One not built yet says Build first: Update builds the full stage
and every variant.

A variant needs, on the road built for the full stage, 80 m before its start, 200 m from start to finish, and 140 m after its
finish (15 m after its `stop`, when it has one). To leave room for the other direction, draw the line at least 80 m past the finish.

Each drive has its own rally day items of five groups: the control signs with the canopy tent, the radio and medical
points, the vehicles, the course marking and the chicanes. They are seen only when that drive is driven. The full stage's are in
`[rally] objects`, a variant's in its `rally`; 3 · Props places them with that drive chosen (By rules, along it and
facing its drivers, or by hand), and the build uses each list as it is: it places none of them by the rules. A new
variant gets a copy of the corner cut poles, the full stage's or those of the variant it is the other direction of, its
own from then on: a change of the one's does not change the other's. It has nothing else until it is placed. Its items
stay where they are when its points are moved or it is turned round:
the build leaves out those not beside its road and says when its start or finish signs stand more than 30 m from its
start or finish (By rules places them again). No rule places a chicane: Copy, on the Chicanes row with a variant chosen,
puts the full stage's beside the variant's road in place of its own, a reversed one's turned round and pointing left for
right (a bale or board pointing left becomes one pointing right), so that it still points the way through; they are the
variant's then, changed or removed with it only. The rest stands once, in `[rally] objects`, for every drive, and is
changed with the full stage chosen: the tape, the barriers and the no-public signs, the parked vehicles and the
spectators; and the service park. The game's own marshals
(`[rally] marshals`) stand at each drive's own start and finish: only the ones of the drive chosen in the menu are there.

### The road's edges: measured, or drawn in the route file (optional, written by the app)

The road's width is measured on each side of the line on its own (Fetch, the centreline step): the edge in the aerial
imagery where it shows (imagery of 50 cm or finer, a clear or steady change of colour, no trees over the road, not a
shadow's), else the edge in the terrain (DTM); at least 3 m wide. `[route] edges_from_imagery = false` takes the
terrain's only, for a stage whose imagery does not help (it differs by region). Where it is still wrong, the left or right edge is drawn in the
app (Route, W), as the line is refined (L): the measured edge is the guide to start from (points on it, dragged, a
smooth curve through them); once changed, the side is the line drawn, all along. Save writes it into the stage's
route file with its line and placemarks, a feature with the role `edge` ([projects.md](projects.md)). The centre
line keeps the edges as measured (`left_m` / `right_m`, and `left_source` / `right_source`: 0 DTM, 1 imagery); the
Stage IR's gates and terrain mesh (and the package's) take a side drawn in their place, where it crosses the line's
cross-sections (within 15 m of the line). A change of them makes Build update the Stage IR; Fetch is not needed.

### Pacenote edits: `<stage>.pacenotes.json` (optional, written by the app)

The co-driver's calls changed by hand (the app's Pacenotes step) live **beside** the stage file, so they can change often
without touching it. The calls are computed from the line the build uses; each edit applies to the corner at its
point (`at`, `[lon, lat]`, within 15 m along the road), so it holds after a new build. The build reads the file when it
is there.

Crests and jumps are found from the road's heights and a speed estimated from its bends and surface: in a corner they
are words after it (`OverCrest`, `JumpMaybe`, `OverJump`), elsewhere a call of words alone (`Crest`, `JumpMaybe`,
`Jump`). Words chosen by hand at a call replace the automatic ones, and none are added within 60 m of a crest or a jump
called by hand. The gentlest bends are called too: `6`, `flat`, and `kinks_starting` for gentle bends one way and the
other, close together. `"crests"` (`true` / `false`, beside `"edits"`) says whether crests, jumps and these bends are
looked for; a file without it has them only when it has no edits, so calls changed by hand before there were any stay as they were.

```json
{
  "schema": "acrmg/pacenotes",
  "version": 1,
  "stage": "la_fauge_ss2",
  "edits": [
    {"at": [3.0875622, 44.8883906], "severity": "3", "plus_minus": "minus", "cut": "dont_cut", "extras": ["AtJunction"]},
    {"at": [3.09, 44.89], "add": true, "severity": "5", "direction": "left"},
    {"at": [3.095, 44.895], "delete": true}
  ]
}
```

| key | meaning |
|---|---|
| `severity` | the game's corners: `"6"` (fastest) .. `"1"`, `"flat"`, `"kink"`, `"square"`, `"hairpin"`, `"acute_hairpin"`, `"open_hairpin"`, `"sudden"`; more than one bend: `"kinks"`, `"kinks_starting"`, `"left_right"`, `"right_left"`, `"chicane"`, `"chicane_entry"` (list in `core/pacenote_words.py`, `GRADES`) |
| `direction` | `left` / `right` (not for `kinks`, `left_right`, `right_left`) |
| `plus_minus` | `plus` / `minus` on the grade ("three minus") |
| `length` | the corner's length: `short`, `long`, `very_long` |
| `change` | how it changes: `tightens`, `tightens_late`, `opens`, `opens_late`, `tighten1`..`tighten5` ("tightens two"), `tighten1_late`..`tighten5_late`. Earlier files' shape words among the `extras` move here |
| `link_next` | how the next corner follows: `into` / `and` (in the same call, said so), `none` (a call of its own); not set: by the distance between them |
| `cut` | `dont_cut` (DC), `cut`, `small_cut`, `big_cut`, `cut_in`. Earlier files' `dont_cut: true` reads as `cut: "dont_cut"` |
| `pre` | the co-driver's words **before** the corner, in order ("caution, brake, right 4"): rows of the game's `DT_PacenoteTokens_EA` |
| `extras` | the words **after** the corner, the corner's shape first (`Tightens`, `OverCrest`, `AtJunction`, `OnGravel`, ...; list in `src/acr_map_generator/core/pacenote_words.py`). A warning here (`Brake`, `Caution`) is an early call for the corner after ("right 4, brake, into left 3", as the game's own stages do). Files written before `pre` had every word here: on reading, `Caution`, `Brake`, `HeavyBrake` and `Handbrake` move to `pre`, as they were said. A file keeps `"pre": []` when a warning is put after the corner on purpose |
| `no_words` | no words at this corner, also where the app finds a crest or a jump. An edit with no `pre`, `extras` or `no_words` leaves the automatic words |
| `delete` | no call here (a corner, or a crest found on a straight) |
| `add` | a call where none was found: a corner (`severity`, and `direction` when the grade has a side; it spans 10 m either side), or words alone with no `severity` (`extras` needed; it spans 4 m either side) |

A call moved in the app is a `delete` where it was found and an `add` where it was dropped. In the app, each change
goes into `<stage>.pacenotes.~draft.json` (the build does not read it) until the project's Save (Ctrl+S) puts it in
`<stage>.pacenotes.json`, the edits the build uses; Ctrl+Z undoes a change. The stage's other versions of its calls are in
the same file: `"name"` is the one in use, whose `"edits"` the build reads, `"others"` the rest (each `{"name": "Automatic",
"crests": true, "edits": [...]}`), `"at"` the place of the one in use in the app's list. The named versions an earlier
app kept beside it (`<stage>.pacenotes.<name>.json`) stay on disk but are not read, and a project exported as a zip
leaves them out; to use one, copy its content into `<stage>.pacenotes.json`. A `"based_on"` key an earlier app wrote
is ignored. `"memo"` is the stage's note before the stage (4 · Pacenotes, at most 600 characters), the same for
every version: the printed pacenotes show it under the header; the build does not read it. Edits from the earlier place, `[[pacenotes.edits]]` in the stage file, still
load and move to the JSON file the first time the app saves.

A stage with [`[[variants]]`](#variants-optional-written-by-the-app) has each variant's calls changed by hand in the same
file, under `"variants"` (`{"reverse": [edits], ...}`, its name to its edits), picked in the list under the stage (Stages) while in the Pacenotes step.
They are not part of the versions: each variant has one list. A variant in the stage's direction has the full stage's
edits too (those outside its start and finish left out), its own winning where both change a corner (but a corner the
full stage deletes stays deleted). A shorter reversed one has the edits of the stage's reverse the same way: the
variant driven the other way with its start and finish within 100 m of the full stage's opposite ones (the first in
the list, if a file has two). That one has only its own, as has every reversed one of a stage without it. A variant
removed in Route keeps its edits here under its name, which a new variant is not given. In 4 · Pacenotes' 3D, a
variant built is driven on its own road (as 6 · Build shows it), either way. One not built yet is shown on the full
stage's line: in the stage's direction it is driven from its own start, its finish called at its own finish, and the
car stops where its build will end its road (its stop, or the run-out after its finish); a reversed one is seen, not
driven, until it is built.

### `[junctions]` (optional, written by `import-route` and the app)

The side roads at the route's junctions, each from the junction to where it is taped off. Written from the route
file's `sideRoads` folder ([route-import.md](route-import.md#lines-and-placemarks)); edit them there.

```toml
[junctions]
from_file = true        # the route file has a sideRoads folder: these are the side roads (OSM only suggests)

[[junctions.side_roads]]
name = "Chemin des Espagnols"
points = [[6.0123456, 46.2345678], [6.0127890, 46.2349012]]
```

The end nearer the route (within 30 m) is the junction, so a line may be drawn either way. `from_file = true` with no
`side_roads` means the stage has none. Without `[junctions]` the build finds the side roads in OSM (the first 40 m
of each road that leaves the route; paths and bridleways found but off).

### `[roadside]` (optional, off unless enabled; prototype)

Ditches, guardrails, stone parapets, retaining walls and rockfaces along the road, and a gravel strip at its edge,
placed by rules from the terrain model: plausible, not a survey of what is really there; wire and wooden fences, barbed wire nets, crowd barriers,
the rally day's tape, barbed wire fences and safety netting, and concrete blocks, placed by hand only (runs, no rule). Only the stage IR uses it.

The app's Terrain step (2) sets it per stage: one tick box each for guardrails, ditches, walls, parapets and
rockfaces (`enabled` is on while any is on or runs are placed; the other keys stay; a kind the file does not name
is on); its
Advanced settings set `ditch_finish`, `ditch_concrete_hard`, `guardrail_bend_radius_m`, `guardrail_bend_drop_m`, `guardrail_sea`,
`rockface_min_slope_deg` and `edge_strip_m` (Defaults takes them out of the file), and Loose stones, under Road surfaces, sets
`loose_stones_pct`. A choice made before the stage has
a stage file is written with it. The Terrain step's changes wait for Save in `<stage>.terrain.~draft.toml` beside the
stage file (the build does not read it); Save puts its `[roadside]`, `[road_lines]`, `[scenery]`, `[native_ground]`,
`[planting]`, `[rally]` and `[replay]` into the stage file.
There, each kind's Place by terrain places that kind by the rules (keeping clear of the other kinds as placed: a ditch
leaves a guardrail's shoulder alone, a parapet a guardrail's place) and writes where they go as `runs`, replacing that
kind's runs and keeping the others'; on the map they are then moved (an end dragged along the road), added (the map's tools: Terrain's Roadside, Props' sets) or
removed (right-click; Clear: a whole kind), each change kept until Save. With `runs` the build puts them exactly
there, every kind, whatever is turned on (`runs = []`: none): what is on the map is what is built. Without `runs` the
build places the kinds turned on by the rules itself (a stage file written by hand, or by an older app); the app shows
such a stage as not on the map and offers to place them. A run whose end is now more than 30 m from the road (the line moved a lot) is left
out with a warning. A ditch clicked on the map or in the list shows its depth (by the terrain, or its own) and its
lining (concrete or gravel, or the stage's), kept in its run.

```toml
[roadside]
enabled = true
# ditches = true, guardrails = true, walls = true, parapets = true, rockfaces = true   # turn one kind off
# ditch_depth_m = 0.12        # about this deep below the road edge (0.05-1): more along higher cuts and steeper road
# ditch_finish = "concrete"   # what the ditches are lined with in the game: concrete, gravel or earth (unlined)
# ditch_concrete_hard = true  # a concrete ditch drives as concrete (hard, smooth); false: as the verge (gravel)
# guardrail_drop_m = 2.0      # the ground falls at least this much within 6 m of the edge
# guardrail_bend_radius_m = 80  # ... or, on the outside of a bend tighter than this (0: no such rule),
# guardrail_bend_drop_m = 1.0   #     at least this much
# guardrail_sea = true        # ... and above the sea (a parapet there while parapets are on)
# wall_min_slope_deg = 50     # a cut at least this steep (and 1.2 m high) gets a wall
# rockface_min_slope_deg = 60 # ... boulders instead where it is bare rock or at least this steep
# loose_stones_pct = 100      # loose stones on gravel and along Alsace's asphalt, % of the game's own (0-200; 0: none);
                              # laid whether or not the roadside is enabled
# edge_strip_m = 0.4          # gravel and dirt along the road's edge on the verge, wandering +-20 % (0-0.5; 0: none)
runs = [  # where they go (Terrain: Auto-place, then edited): side of the line's direction, ends (lon, lat) on the road
  { kind = "guardrail", side = "right", start = [1.2609341, 41.1861322], end = [1.2608171, 41.1858451] },
  # a ditch can set its own depth (m below the road edge, 0.05-1) and lining; without them, by the terrain and the stage's
  { kind = "ditch", side = "left", start = [1.2610311, 41.1871776], end = [1.2609854, 41.1863058], depth_m = 0.2, finish = "gravel" },
]
```

Sampled every 2 m on both sides, 0.5 to 8 m beyond the edge:

| Kind | Where | Built as |
|---|---|---|
| ditch | the ground rises beside the road (a cut) | a shallow rounded trough carved into the verge of the terrain mesh (sides of about 15 degrees): it leaves the edge on a gentle curve. Beside a low bank (the ground 1.5 m beyond the edge up to 1 m above the road: a field's edge the terrain model draws spilling towards the road) its outer lip, 1.5 m out, is held 10 cm above the road and the ground behind graded 1:1.5 up to the terrain, within 4 m; the hold fades out to none at 1.5 m (a cut into a hill keeps its ditch as the terrain has it) and where the graded slope would not meet the terrain. Beside tarmac the lip is held 10 cm above the road at any height, the slope behind as much steeper than 1:1.5 as it takes to meet the terrain within 4 m; on a mixed stage this fades in and out over 6 m where the surface changes. In front of a wall or rockface the lip is held at any height, the ground behind as it is (the wall or boulders reach down to it, the boulders as much taller). Not at a side road's mouth. The fences, barriers and scenery beside it stand on that ground, as the mesh draws it. Its size follows the terrain: about `ditch_depth_m` deep, up to 1.3 times that where the cut beside it rises 3.5 m or more, down to 0.8 where it rises 0.5 m, up to 1.15 times along a road steeper than 10 %, evened out over 20 m and wandering ±12 %; the deeper, the further out its bottom (0.75 m at 12 cm, 0.5-1 m). It fades in and out over 6 m at the ends. Lined with concrete or gravel: its verge is drawn with that texture; a concrete one drives as concrete (hard, smooth: `PM_SurfaceTarmacSmooth`; as the verge with `ditch_concrete_hard = false`), a gravel one as the verge |
| guardrail | the ground falls away (a fill or a drop: `guardrail_drop_m` within 6 m), the outside of a bend tighter than `guardrail_bend_radius_m` where it falls `guardrail_bend_drop_m`, above the sea (the ground 8-40 m out at sea level or lower, the road 3 m or more above it, falling 1 m beside it), and on bridges | steel W-beam pieces (posts every 2 m) 0.6 m beyond the edge, on a level shoulder that fades out over 6 m beyond them; the last 8 m at each end slope down into the ground; box colliders. In game: the game's own guardrail mesh and material |
| parapet | above the sea, instead of a guardrail (`parapets`) | a stone parapet (pretil) in 2 m pieces, its face 0.5 m beyond the edge on the same level shoulder, 80 cm above the road, 45 cm thick, down to 30 cm below the lowest ground under it (4 m tall at most); box colliders (`PM_WallRock`), drawn with the builder's rock wall texture |
| wall | a steep cut | stone wall pieces 1.5 m beyond the edge, at the foot of the slope, their top one even line (evened out over 12 m), at least 60 cm above the road; box colliders |
| rockface | a steep cut that is bare rock (found by `[scenery]`'s ground cover in the point cloud) or steeper than `rockface_min_slope_deg` | the game's own boulders (six `ForestBoulder` meshes) side by side along the cut's foot, their front 1.5 m beyond the edge, each turned at random and scaled 1.5-4 times (5 m across at most) to about the height a wall would have, a quarter of it in the ground; a box collider 85 % of each one's bounds (`PM_WallRock`) |
| wire_fence | placed by hand only (Props, Road lines): no rule places it | the game's wire fence, hexagonal netting on dark green posts (`AlsaceProps/FenceModularA`, 2 m modules, 1.7 m high) end to end 1.8 m beyond the edge, beyond the verge, each module standing on the ground under its ends; a box collider over each |
| wooden_fence | placed by hand only (Props, Road lines): no rule places it | the game's wooden fence, two rough log rails on posts (`LivignoProps/ItaLivModualarFencingD`, 1.2 m high), a piece every 3 m, 1.8 m beyond the edge, on the ground; a box collider over each, wood (`sLogWood`) |
| barbed_net | placed by hand only (Props, Road lines): no rule places it | the game's field fence from Saverne: square wire netting with one barbed strand on top (`Fences/SmallFencesA/SM_SmallFencesSquareNet`, 4 m panels, 1.2 m high) end to end 1.8 m beyond the edge, on the ground, and a squared wooden post (`SM_SM_SmallFencesWoodSqPole`, 0.98 m) at both ends of every panel, as the game's stage has them; a box collider over each panel (`sArmco`, as the wire fence) and over each post (0.12 m square, 0.98 m high, wood: `sLogWood`) |
| crowd_barrier_line | placed by hand only (Props, Side props, Road lines): for the rally day. `crowd_barrier` in a file up to 0.8.0: read as this, and saved as this | the service park's metal crowd barrier (`ServicePark/CrowdBarrier1`, 2.1 m, 1.1 m high) every 2 m, 1.5 m beyond the edge, on the ground; a box collider over each |
| tape_line | placed by hand only (Props, Side props, Road lines): for the rally day, with or without `[rally]` | the rally day's red and white tape, or all `color = "red"` / `"green"`, as `[rally]`'s `tape`: 1 m high, a pole every 4 m, 1.8 m beyond the edge; the car breaks it. Inside a bend with no room for it, it cuts across |
| barbed_wire | placed by hand only (Props, Side props, Road lines), with or without `[rally]`; `poles = "branch"` (crooked branches, the default when not set) or `"post"` (wooden posts) | the game's barbed wire fence (`BC_LargeTapeActorBarbedWireFence`, three barbed wires 0.8 m high, its own material), 1.8 m beyond the edge, strung as the game's stages have it: on the game's crooked branches (Munster's, of three sizes, about 1.2 to 1.6 m) a pole every 6.2 m at most, or its wooden posts (Sisteron's, 1.13 m) every 4.3 m at most; each pole turned its own way and leaning a little (up to 8 degrees a branch, 5 a post), tied at its top. The car knocks the poles over and the wire with them. Placed as the tape: the builder ties the game's own wire when it places the game's meshes by reference; otherwise one grey wire, not breakable |
| safety_net | placed by hand only (Props, Side props, Road lines), with or without `[rally]` | the game's orange safety netting (`BC_LargeTapeActor`, 0.8 m high, its own material) 1.8 m beyond the edge, strung as the game's stages have it: on the tape's wooden stake (`SM_WoodenNarrowBeamShort`) every 6 m at most, each stake turned its own way and leaning a little (up to 3 degrees), the netting tied 1 m above the ground and hanging to 0.2 m. The car knocks the stakes over and the netting with them. Placed as the tape: the builder ties the game's own netting when it places the game's meshes by reference; otherwise an orange band of netting, not breakable |
| concrete_block | placed by hand only (Props, Side props, Road lines): no rule places it, and the rules keep the other kinds off it | worn white concrete blocks (malecones, as on Spain's mountain passes) 1.5 m long, 0.55 m high and 0.4 m thick, about 0.5 m apart, their face 0.5 m beyond the edge on the same level shoulder as a parapet, following the road's grade, each a few centimetres out of place; four variants with the paint peeling and corners broken off, one in about seventeen almost bare; they go on 0.8 m below the ground; box colliders (`PM_WallConcrete`). Shapes and texture are made in code (`export/concrete_blocks.py`). `offset_m` does nothing for it |

A fence, crowd barrier, tape, barbed wire or safety netting stands further out (or nearer) with its run's own `offset_m`, 0.5 to 10 m (a tape 0 to 3 m) from the road's edge
to its middle (the app: click it, From the road). The rally day's signs stand between the road and one more than 1.8 m
out, behind a nearer one.

No ditch is dug at the start, from 126 m before the start line to 14 m past it, by the rules or placed: the marshals
stand beside the road there, on ground kept level for 1 m beyond the edge (as under a guardrail).

By the rules, side-road mouths are left open and short runs are dropped. Placed runs keep the shapes: a ditch's
depth (unless the run sets its own) and a wall's height still come from the terrain where they are. A lined ditch's
verge triangles have their own surface codes in `collision.glb` (`DitchConcreteHard`: `PM_SurfaceTarmacSmooth`, or
`DitchConcrete` with `ditch_concrete_hard = false`, and `DitchGravel`: `PM_SurfaceGravelHard`, as the verge's, beside a dirt road `DitchDirt`, `DitchDirtStony`, `DitchDirtDark` or `DitchDirtRed` with the same physics; `DitchEarth`, dug in the soil: `PM_SurfaceGrass`, as the ground
beside it) so
that the builder draws them with the lining's texture. The edge strip's (`VergeEdge`, `PM_SurfaceGravelHard`) is
drawn in gravel; a lined ditch keeps its lining there. The pieces go in the IR's `objects`
([stage-ir.md](stage-ir.md)); `roadside.geojson` next to the IR shows the runs and pieces for checking. Known
limits: in towns the rules can mistake a pavement edge for a wall and a street for a cut; tracks that are not in
`[junctions]` or OSM are not left open.

### `[road_lines]` (optional, on by default)

White lines painted on the road's `TarmacSmooth` stretches (not on gravel, snow, concrete or cobbles), plausible, not
surveyed: a continuous line along each edge, broken where a side road leaves, and, where the road is 5 m wide or
more (evened out over 20 m), a centre line, dashed, solid through bends tighter than `solid_radius_m` and 30 m
either side of them. Only the stage IR uses it. The app's Terrain step (2) turns it on and off (Painted lines)
and sets `centre`, `solid_radius_m`, `centre_min_width_m` and `edges` (Advanced settings; a table left with no key
goes); the other keys are set in the file.

```toml
[road_lines]
enabled = true
# edges = true                 # the edge lines
# centre = "auto"              # auto (dashed, solid through tight bends), dashed, solid or none
# centre_min_width_m = 5.0     # a centre line only on a road this wide or wider
# solid_radius_m = 150         # auto: solid where the bend is tighter than this
# width_m = 0.12               # each line's width (0.08-0.3)
# edge_inset_m = 0.15          # the edge lines this far in from the edge
# dash_m = 3.5                 # a dashed line: painted this long,
# gap_m = 9.0                  # then not this long
```

The lines are part of the terrain mesh: its road ribbon gets rows along both sides of every line (the road
triangles between them have the surface code `RoadLine`, physical material `PM_SurfaceTarmacSmooth`, as the
road's), drawn by the builder in a paint texture (`[textured] ground_look_RoadLine`, or as the road without it).
Where the road crosses one of the mesh's 1,024 m tiles' edges, a line can have a gap about a metre long.

### `[scenery]` (optional, off unless enabled)

Trees and buildings beside the road, found in a classified LiDAR point cloud: the real ones, where they really
are. Only the stage IR uses it, and only where the data is good enough: a point cloud provider covers the stage
whose points carry the vegetation classes (ASPRS 4/5) for trees and the building class (6) for buildings, at 4
points/m² or more (`process/scenery.py` `data_support`, and checked again on the points read; what was found is in
`build/scenery/index.json` under `check`). Fetch finds them, where this is on (or the build, if it was not fetched
since); the rally day's rules wait for them, to keep the spectators out of the woods and buildings. Today: Catalonia (ICGC), France (IGN LiDAR HD) and Estonia (Maa- ja
Ruumiamet; its building class comes from the topographic map's outlines). Elsewhere the app says why not, and the
build places nothing.

The app's Terrain step (2) sets it per stage (the data's status, trees, buildings, ground cover, the distance, the
clearance, the look, how far out and how dense the grass), each change kept until Save. It also shows what they
cost: the LiDAR downloaded on this computer for the project (one download, shared by its stages; with a button that
deletes it: what was found in it stays, so the stages still build; it is downloaded again only when it must be read
again) and about how much the last Stage IR's trees,
houses and ground cover add to the installed stage (the builder copies each one's triangles into the stage: about
1.1 MB a tree, 20 KB a grass tuft).

```toml
[scenery]
enabled = true
# trees = true, buildings = true   # turn one off
# max_distance_m = 60      # near trees (solid) and buildings within this of the road's edge (5-250; the app's "Near
                           # trees and buildings out to": 15, 30, 60, 100, 150, 250): fewer objects, a lighter stage
# far_trees_m = 100        # past max_distance_m, far trees out to this (0-240; 0: none; the app: "Far trees out to",
                           # 100-240): the horizon, found on a 1 m grid,
                           # the game's trees without a collider, placed by reference only
# clearance_m = 0.3        # nothing comes closer to the road's edge (at least 0.30)
# palette = "auto"         # the game's trees, grasses and houses they are drawn with: mediterranean, temperate,
                           # boreal; auto: by country (mediterranean where the country has none yet, the app says so)
# ground_cover = true      # grass, shrubs, stones and rock ground found in the points
# cover_band_m = 12        # grass within this of the road's edge (2-50; the app: 6, 12, 25, 50)
# grass_density = "normal" # sparse (about 1 clump per 5 m² of grass), normal (1 per 2.2 m²), dense (1 per m²);
                           # low plants among them on 0.1, 0.25, 0.4 of the grass
# fill_green_fields = true # green crops and meadows filled with tall green grass, out to max_distance_m (100 m at most)
# fill_ripe_fields = true # ripe cereal fields filled with tall dry grass, as far
# fields_to_road = true    # that grass right up to the road too (clearance_m from its edge), not only past 2.5 m
# fields_smaller_by_road = true # its clumps smaller the nearer the road; false: as tall there as in the field
```

**How far the trees go, and how many.** Two settings say where trees go; caps in the code say how many at most.

| From the road's edge | Trees | Trunk the car hits | Kept clear of the road | Buildings |
|---|---|---|---|---|
| up to `max_distance_m` (60 m) | near trees | yes, the nearest 30,000 | yes (`clearance_m`) | yes |
| `max_distance_m` to `far_trees_m` (60-100 m) | far trees | no (decor) | as found | no |
| past `far_trees_m` | none (left out: "too far") | | | |

Far trees only when the builder places the game's meshes by reference (its default); copied into the visuals, there
are none and the trees stop at `max_distance_m`. Then, if more trees were found than the stage can take, the nearest
the road are kept:

- **Placed by reference:** 30,000 trees within 30 m of the road's edge and 100,000 past it (`export/scenery.py`
  `DISTANT_M`, `CAPS_BY_REFERENCE`). The 30 m is not a setting: it is about where the game starts drawing a tree as
  its impostor (7-8 triangles instead of 3,000-7,000), so the trees past it cost the game far less. The trunks the car
  can hit stay the nearest 30,000 within `max_distance_m`; a near tree past that cap is drawn without one.
- **Copied into the visuals:** 800 in all (each adds 0.1-1.4 MB).

A short stage has fewer trees than the caps, and they change nothing. On a long one (Perafort SS7, 117,842 trees) the
near trees alone used to fill the one cap of 30,000, and the far trees were left out whatever `far_trees_m` said.

- **Trees**: one per crown (a local maximum of the height above the ground at least 3 m high), with its height,
  crown and kind (pine, olive, orchard, broadleaf, garden: the land cover's where a land cover provider covers the
  stage, ICGC's Cobertes del Sòl in Catalonia; else, in a wood that the land use map calls broadleaf or conifer and
  within 5 m of it, that kind (France, Spain: docs/data-sources.md); else, as in mixed woods, hedges and gardens, by its
  shape, which hardly tells the two apart in a dense wood, and a conifer from 8 m up only: in the
  boreal palette a lower tree is a conifer about as often as the tall trees within 25 m of it are, less a fifth, and
  elsewhere a broadleaf). Drawn with the game's own tree meshes of the
  palette (mediterranean: Aleppo pine, olive, fig, cypress, smoke tree, boxthorn; temperate: the French, Welsh and
  Italian stages' broadleaves and conifers; boreal: spruces, pines and
  birches; the spruces and pines are Monte Carlo's, whose materials take the snow of the game's weather, and the
  spruces with snow painted on them, Sweden's, only where `[route] surface` is snow or ice), the one of its
  kind nearest in height, scaled to it, turned at random; a trunk collider within `max_distance_m`. How many: the
  caps above (placed by reference, `[objects] game_mesh_by_reference`, the builder's default: about 200 bytes each;
  the game draws each tree with its own LODs, as its impostor from about 33-57 m).
- **Buildings**: footprints of points of the building class (or flat-topped surfaces with few vegetation points)
  at least 2.5 m high and 20 m², as oriented boxes as high as found (an L-shaped one is split). Each is drawn as
  the game's own house of the palette's style (the houses of Monte Carlo, Greece, France, Wales, Livigno, Sweden:
  `export/game_assets.py`) whose footprint and height fit it best, scaled 0.75-1.3 to it and set on the lowest
  ground under it; a piece no house fits is a grey box. A concrete collider either way. A box of two storeys or
  more (5 m) that looks like a block of flats has façades instead: windows with roller shutters, balconies and a
  ground floor of shops and doorways, in ochre, off-white or salmon plaster (one per building, by its place). Where
  the land cover has towns (Catalonia), only in a town (old town, Eixample, residential areas: not farms or
  industrial estates) and up to 30 m high; elsewhere 6-25 m deep, up to 19 m high and not a tower. The atlas is drawn
  by the export (`render/facades.dds`, about 0.7 MB in the installed stage; no game pixels).
- **Ground cover** (`ground_cover`): where the ground is free of trees and buildings, low vegetation points (under
  0.6 m, or the land cover's grassland) are grass, those 0.6-3 m shrubs, and bare, steep, rough ground rock. Grass
  is drawn within `cover_band_m` of the road, as dense as `grass_density`, and on the open verge (4 m, not across
  side roads) with the game's grass tufts (dry in the mediterranean palette, green elsewhere) and low plants among
  them (herbs, flowers, creepers; under the trees' crowns leaves and twigs), each square to the slope it stands on. As in
  the game's own stages: in zones beyond the edge (in the first 2.5 m a dense band of small plants, smaller the nearer
  the road, laid out along the edge: at `dense` 2-3 a m² from 0.6 m beside tarmac, half of it or less beside gravel,
  fewer in the mediterranean palette; clumps and debris to 6 m, taller grasses to `cover_band_m`, one big sparse grass past it to
  `max_distance_m`), each plant at the game's size for it (many 2-6 times the mesh); a plant too close to the road
  made smaller to clear it, and none on a concrete or gravel ditch's verge, in a wall or on a side road. An earth ditch is grown over like the
  ground beside it. Shrubs within
  `max_distance_m` with the game's boxthorn, both without a collider (decor) and at most 9,000 and 120; loose stones
  on rock, at most 1,500 (by reference: 400,000 grass clumps, thinned evenly past that, which the builder fades out 100-150 m from the camera ([objects] cover_cull_m), 3,000 bushes, 5,000 stones). The terrain's triangles on rock become surface code `GroundRock` (`PM_SurfaceRock`, drawn with a rock
  texture).
- **Fields** (`fill_green_fields`, `fill_ripe_fields`, both on; with `ground_cover`): where a land use source covers
  the stage (France, Estonia, Spain), its green crops and meadows are filled with tall green grass and its ripe cereal
  (arable land that is yellow in the aerial photo) with tall dry grass, out to `max_distance_m`, 100 m at most. Drawn
  with two of the game's meshes of about 30 tufts each, 4.4 m and 2.2 m apart, each tilted to its ground; single
  clumps where a patch does not fit (a field's margin, uneven ground). None of it on side roads, in
  yards, in ditches lined with concrete or gravel or at buildings, nor, without `fields_to_road`, in the first 2.5 m from the road, where the roadside's own small
  plants grow; with `fields_to_road` (on) the fields' grass goes in among them, up to `clearance_m` from the road's edge,
  its single clumps smaller the nearer the road (`fields_smaller_by_road`, on; off: as tall as in the field, each moved
  just far enough out to clear the road). In a ripe field the green clumps more than 3.5 m from the road are left out. They count among the
  400,000 grass clumps, after the others, thinned evenly past that. Only when the builder places the game's meshes by
  reference. On the one PC tried, a 7.5 km stage with 94,000 of them ran hardly any slower.
- **Clearance**: no tree's, building's, tuft's or stone's plan footprint comes within `clearance_m` (never under
  0.30 m) of the road's edge (the built centre line and its edges, as the roadside's). A tree too close is turned,
  then made smaller (down to 60 %), else left out; a building loses the strip facing the road, else is left out.

The objects go in the IR's `objects` with the roadside's ([stage-ir.md](stage-ir.md)). The point cloud is read
whole tile by tile (ICGC: about 350 MB per 1 km sheet), cached in the project's `_cache/lidar/` folder: stages that pass
near each other download a sheet once (a stage's own `build/pointcloud/cache` from before is moved in at its next
build).

### `[rally]` (optional, on by default)

The rally day along the stage: signs, tape, vehicles, spectators, chicanes (the app's 3 · Props, Rally items;
`core/rally.py`). Without the table, or without `objects`, nothing is placed: the app's By rules and its map tools write
`objects`. (Up to 0.8.0 the build then placed it by the rules itself.) With `[[variants]]`, each variant's own signs,
points, vehicles, course marking and chicanes are in its [`rally`](#variants-optional-written-by-the-app), not here.

```toml
[rally]
max_spectators = 80
seed = 4
objects = [
  { kind = "start", at = [1.1519741, 41.2304537], heading = 148.5 },
  { kind = "tape", line = [[1.1494043, 41.2325004], [1.1496162, 41.2323591]] },
  { kind = "bale_right", at = [1.1496630, 41.2325357], heading = 132.0 },
]
```

| key | default | meaning |
|---|---|---|
| enabled | true | false: nothing of it is built |
| radio_every_m | 2000 | a radio point at least this often, 500 to 10000 m (RFEDA: 2 km) |
| max_spectators | 150 | at most this many spectators, in groups of 4 to 15; 0 to 1000, 0: none. Fewer where there is no safe place |
| seed | 1 | where the groups of spectators go (the same seed, the same places); 0 to 999999 |
| living_crowd | true | the spectators are the game's own crowd, moving and heard (`gen-ir-spec.ps1 -Crowd`, `builder/docs/ir-stages.md`), dressed for summer with Greece's weather, for winter on a snowy road, else for autumn (winter below 5 °C); false: still figures. Put in at the install, not in the Stage IR: a change needs installing again, not building |
| marshals | false | a prototype: the game's own marshals (Hafren South's 14) at the start and at the stop zone, moved to this road by the builder (`gen-ir-spec.ps1 -Marshals`, `builder/docs/ir-stages.md`), with `enabled`. Put in at the install, not in the Stage IR: a change needs installing again (8 · Install shows it), not building |
| objects | none | everything placed, at most 5000: the app writes the list, by the rules when asked to and as changed on the map, and the build uses it as it is |

An object has `at` (lon, lat) and `heading` (degrees clockwise from north: where a sign is read from, a vehicle's nose, a
person's face); a `tape` has a `line` of two points or more, and the build puts its poles (at each point and every 4 m
at most: the plastic pole on tarmac, the wooden stake in the ground); its `color`: "red" or "green" all over, red and
white stripes without it. A `crowd_barrier` has a `line` too: the game's metal
barriers stand end to end along it, about 2 m each, from point to point. `spectator`s and `tape`s with the same `group`
number (1 or more) are one group on the app's map, moved, turned and removed together; the rules' groups have one
each. The build takes no notice of it.

| kinds | by the rules |
|---|---|
| start, time_control, zone_end, finish_warning, finish, stop_3, stop_2, stop_1, stop | on both sides of the road, facing the drivers: the clock 25 m before the start, the end of the control 25 m after it; the flying finish with its warning 100 m before; the STOP at `[timing]`'s stop (else 130 m after the finish) with the boards of three, two and one stripe 150, 100 and 50 m before it, closer together when there is less room |
| radio_point, radio_warning, medical_point, medical_warning | radio at the start, the finish and every radio_every_m; medical at the start and, from 15 km on, one per 15 km; those on the way warned 100 m before |
| tape, plastic_barrier, no_public | each side road closed 3 m from the stage's edge, barriers behind the tape, a sign at its ends; the outside of bends under 45 m of radius, where there is ground to stand on; the front of each group of spectators. A tape stops 0.3 m short of a building's wall (a piece under 2 m is left out), and no barrier or sign stands in one |
| ambulance, intervention_car, service_car | an ambulance and the intervention car by the start's medical point, an ambulance at each other one: level ground 6 to 14 m from the edge, clear of buildings, at a side road when there is one. service_car: by hand only; By rules on the vehicles leaves it where it is |
| parked_car, crew_van, recovery_tractor | by hand only: the game's parked vehicles, each with a `model` and a `color` (below) |
| junction_arrow, distance_sign | course marking, by its own By rules only (Place all by rules leaves it out). As the game's own stages have it, each with a `model` (below), beside the road only. At each junction (a side road kept) an orange arrow the way the stage goes (30° or more is a turn), on the outside of the turn, and a yellow one the same way 100 m before, unless another junction is nearer. Boards 150, 100 and 50 m before a bend of 110° or more after 60 m of straight road, or of 80° or more after 120 m. A distance board stands on a stake in the ground, on a rubber foot on a road |
| jump_measure, corner_cut | by hand only: course marking, the first with a `model` (below). The corner cut pole is a prop: no penalty goes with it |
| canopy_tent | with the control signs (they are placed together): the white canopy tent of a control, the game's 3 m tent drawn 1.3 times as big (4.2 m square and 3.9 m high), upright: one over the STOP's desk (the builder stands the game's desk and marshals on the right edge just after the STOP), its legs 0.4 m before the STOP and 3.6 m after it, the desk and a marshal between them, square with the road, its legs on the road's side at the edge; none at the start, where the game has its own start and the service park beside it. Spectators keep 3 m from it; more by hand, anywhere. The car hits its four legs and goes under its roof |
| spectator | 25 m from the edge at the road's level, 10 m when 1 m above it, 3 m when 2 m above; never below the road, outside a bend under 120 m of radius, within 100 m after a crest, in a side road, in a wood or a clearing in one (a group's place has at most one tree within 10 m, and none in the way to the road), on ground steeper than 1 in 2, or in a building `[scenery]` draws or within 1 m of its walls |
| crowd_barrier | by hand only: along the line drawn (Props, Free props, Rally lines), anywhere, on the road too. The one that follows the road is `crowd_barrier_line` in [`[roadside]`](#roadside-optional-off-unless-enabled-prototype) |
| bale_left, bale_right, chevron_left, chevron_right, cone, hay_bale, hay_bale_standing, straw_bale, straw_bale_standing | by hand only: chicanes and bales, anywhere, on the road too. The chicane bales' arrows point left or right as a driver sees them. `hay_bale` is the game's wrapped (silage) bale from Wales, dark grey; `straw_bale` its straw one, as in Alsace. Each lies on its side, or stands on end with `_standing` (the game has no standing wrapped bale: the lying one is stood up) |

A `model` and `color` are ones the game has; without them the first listed. The app writes them when one is put on the
map, a vehicle's picked by chance.

| kind | model: colors |
|---|---|
| parked_car | hatchback: white, black, blue, red; sedan: white, gray, black, blue, beige; estate: white, gray, black, blue, red; mpv: white, black, blue, beige, red; suv: white, gray, blue, red, beige, brown, yellow; motorhome: white, beige, gray, blue |
| crew_van | cargo, passenger: white, gray, black, blue, red |
| recovery_tractor | tractor: green, red, blue |
| ambulance | france, monte_carlo, greece, spain, wales, finland, sweden, japan: its livery, no color. Without it the one of the stage's country (`[location] country`), or the nearest in looks where the game has none |
| junction_arrow | left, right, straight (as the drivers see it): orange, yellow |
| distance_sign | "50", "100", "150", "200": white (50 is red), yellow |
| jump_measure | "5", "10", "15", "20", "25", "30", "40", "50", "60": white |

The signs along the road stand beside it where the ground is level with it (within 0.15 m of its edge, no ditch), at
most 10 m from where they belong; where it is not, just beyond the edge (the sign's middle 0.45 m out, behind a
guardrail there is), and on the asphalt at its edge only where there is no room off it (a bridge, a wall). Everything,
placed by the rules or by hand, stands on the ground as built (the collision mesh: ditches, verges and road included),
and what has a flat foot lies on its slope.

As in the game's own stages, the bales, crowd barriers and vehicles are solid; signs, cones, plastic barriers and the tape's poles are
loose, so the car knocks them over, and the tape between the poles waves and breaks. The car goes through people. What
the rules had no room for is in the app's panel and the build's log. They are a help to dress a stage for the game, not
a safety plan.

### `[planting]` (optional)

Trees and shrubs planted by hand on the app's map (3 · Props, Free props, Trees and shrubs), beside those `[scenery]` finds. They are built as
they are, with `[scenery]` off too (where no LiDAR point cloud is open), at any distance from the road and beside a
building: one on the road stands on the road. The rally day's rules keep the spectators out from under them.

```toml
[planting]
trees = [  # at: lon, lat; kind: conifer, broadleaf or shrub; height: 2 to 40 m, a shrub's 0.5 to 3 m
  { at = [3.0894636, 44.8920796], kind = "conifer", height = 14.0 },
  { at = [3.0895120, 44.8921010], kind = "shrub", height = 1.5 },
]
```

At most 5000. A tree is drawn with one of `[scenery]`'s `palette` (by the stage's country without one) of about that
height, solid as the others. A shrub is the game's boxthorn in every country, as high as set: solid (its trunk) from
1.2 m up, driven through below that.

### `[replay]` (optional)

The replay's TV cameras set by hand (5 · Cameras). Without the table the build places them all, where they see the car
(`export/replay_cameras.py`). With it, those here stay as they are and the rest are placed round them again at each build.
These are the full stage's; each variant has its own in its `replay` (`[[variants]]`), changed in 5 · Cameras with it
chosen in the list under the stage, its cameras placed along its own road (Place all again places its own).

```toml
[replay]
cameras = [  # at: lon, lat; over_road: m from the road there up to the lens (0.5 to 30)
  { at = [1.1107143, 41.2464437], over_road = 6.00, frame_width_m = 16.0 },
]
off = [  # places where a camera was turned off: lon, lat
  [1.1118805, 41.2466044],
]
```

- `cameras`: each stands there and films the part of the road round it that suits it (up to 260 m; more where no other
  camera can). The build leaves out, and says so in its log, one nearer than 2 m to the road's edge (as the builder measures
  it, builder/docs/stage-ir.md) or further than 60 m from the road; the app does not take it. One under the ground is put 0.5 m over it.
- `frame_width_m` on a camera: optional width of the scene at the car, in metres (8 to 20). Omitted or 8 keeps the
  existing framing; larger values zoom out for a wider shot. It is stored per manually set camera.
- `off`: no camera is placed within 75 m of road of it, so those before and after film that road. A camera of `cameras`
  can still stand there.

At most 500 of each. The order does not matter: the cameras go along the road. On a stage without any camera left the
replay keeps those of the game's stage it is built from.

In the app, a change in 5 · Cameras is kept as the Terrain step's are: in the stage's Terrain draft at once (the top bar
says unsaved), in the stage file on Save, and Build asks to save first. Under the cameras the panel says where the
changes are on their way to the game: not saved yet; saved but not in the last build (the Stage IR's
`replay/cameras.json` was placed with another `[replay]`; Build the cameras runs the `replay_cameras` step now, as
6 · Build does); or in the last build, so that 8 · Install puts them in the game.

### `[native_ground]` (optional; on in a new stage file)

The ground in the game drawn with the game's own tiling textures instead of the aerial imagery (the app's
2 · Terrain, Ground look; `native_terrain_texturing.py`). Only the look: heights, triangles and what the car drives on
stay the same, so a change needs no new build, only installing the stage again (8 · Install says it is out of date).

A new stage file has it on, in the style of the stage's country and with `land_cover`. A stage file without the table has
the aerial photo.

The app shows one choice: the aerial photo (`enabled = false`), or the game's textures in a regional style, Wales (the
defaults), Alsace, Monte Carlo or Greece. A style sets `grass`, `dirt`,
`rock` and `verge` together, and is not in the file itself: textures that make none of the four show as "Your own". The
list marks the style nearest to the stage's country (France and central Europe Alsace, Italy and Monaco
Monte Carlo; Greece, Cyprus, Spain, Andorra, Portugal and Croatia Greece; any other Wales). Turned off, the table stays with
`enabled = false`, so it comes back as it was. The rest is in Advanced settings.

```toml
[native_ground]
enabled = true
# grass = "green"          # open ground: green (Wales, Monte Carlo), dry (Greece, Wales), lush (Alsace), mossy (Wales)
# dirt = "soil"            # banks: soil (Greece, Monte Carlo), light (Monte Carlo), mud (Alsace)
# rock = "warm"            # the steepest faces: warm (grey), lichen (grey-brown)
# verge = "gravel"         # the strip beside the road: gravel (Wales), pebbles (Greece)
# land_cover = true        # open ground by the land cover map: fields, meadows, forest, ... (below; default: false)
# tile_scale = 1.0         # every texture drawn this much larger (0.25-4; the app: 0.5-2)
# dirt_slope_deg = 35      # ground at least this steep is dirt,
# rock_slope_deg = 55      # ... at least this steep rock (steeper than dirt)
# patch_m = 20             # a class's textures (e.g. two grasses) mixed in patches about this wide (5-200)
# seed = 1                 # which texture goes where
# mixed = true             # the textures run into each other; false: hard lines, cheaper to draw
```

**Land cover** (`land_cover`; the tick box "Fields, meadows and forest as on the map"): the open ground, all of it `grass`
otherwise, takes the class of the land cover map ([data-sources.md](data-sources.md#land-cover)) there, each drawn in its own texture:
green and ripe fields, bare soil, meadow, forest floor, scrub, yards and wetland (`LAND_COVER` in
`native_terrain_texturing.py`). Banks, steep faces and the verge stay as they are. The textures go with the regional
style, with Greece's own soil, meadow and needles and Monte Carlo's needles; for a mix of your own, with the style most of it is from.

**In the 3D view** (6 · Build, 3D; the legend's "ground" buttons, "aerial" or "game": it starts in "game" for a stage with
`enabled = true`, else in "aerial"): the terrain in
plain colours, sorted as the builder sorts it: the road, the verge and the ditches by their surface code, then banks and
steep faces by `dirt_slope_deg` and `rock_slope_deg`, then the land cover map (with `land_cover`), then `grass`. Each
colour is the one the game draws that texture in (its mean colour, saturation and tint from the builder's
`config/native-ground.toml`; `builds/ground_look.py`). It shows where each kind goes, not how it looks up close: no game
texture, and not the builder's patches or smooth borders. Beside an asphalt look with a worn edge (the builder's
`road_edge`), the verge, the edge strip and the unlined ditches are drawn as the ground around them, as the game draws
them. It follows the Terrain step's settings as they are, before a new build; untick it for the aerial imagery.

- The map is in the Stage IR (`render/land_cover/`, [stage-ir.md](stage-ir.md)) wherever a source serves the stage, whatever
  this says, so turning it on or off needs only an install. A stage built before needs Fetch and Build once.
- The app writes `land_cover = true` when it turns the game's textures on in a stage for the first time. A stage whose
  table was there before stays without, until it is ticked.
- Where no source serves the stage (today all but [France, Estonia and Spain](data-sources.md#land-cover)) the box is struck through, its tooltip says why, and the key changes nothing: the builder
  warns that there is no map and draws the ground as without it.

Install passes it to the builder (`gen-ir-spec.ps1 -NativeGround`, the builder's `config/native-ground.toml`,
[ir-stages.md](../builder/docs/ir-stages.md)): each terrain triangle of the collision ground is drawn by its surface
code (the verge), its slope or as grass, with box-projected UVs (no stretching on banks or cuttings). The aerial
imagery is still fetched and baked (the menu's top-down view, the app's 3D view); the game's ground no longer shows it.
The lined ditches, rock found by the scenery, the gravel edge strip and the painted lines keep their own textures; beside
a road whose edge the builder wears into the ground (`road_edge_ground` or `road_edge_blend` in its `config/visuals.toml`), an earth ditch
and the edge strip are drawn as the ground around them, and a gravel ditch's gravel narrows to a tip on the road's edge where it begins and ends
(`ditch_end_m` there).
The textures run into each other over some metres and in patches, as bright as on the game's own stages; rock and the verge
keep a line. Banks steeper than 60 degrees, where `rock_slope_deg` is later than that, are drawn as rock is, also with a line. That is the
builder's (`ground_blend` in its `config/native-ground.toml`), with or without a land cover map. `mixed = false` ("Textures run into
each other" in Advanced settings) switches it off: the mixed ground costs the graphics card more. The preview in Advanced
settings draws the patches with hard edges either way.

### `[terrain]`, `[[links]]`, `[export]`, `[install]`

| Table | |
|---|---|
| `[terrain]` | `crs` (working CRS, metres; default: the official CRS of the location's country, e.g. EPSG:2154 in France, else the terrain provider's at the start of the line, else the UTM zone), `resolution` (DTM cell size), `margin` (fetch area around the line), `sources` (provider per data kind; one named here is used as it is, without asking first whether its servers answer: [Poland](data-sources.md#poland)), `coarse` (true: the 5 m terrain accepted where the road has no 50 cm file, [Spain](data-sources.md#spain-files-downloaded-by-hand); else Fetch stops there) |
| `[[links]]` | `title`, `url`: reference pages about the real stage, carried into the exports, never fetched |
| `[export.package]` | optional, off unless present: the stage package for the Blender viewer. `id`, `road_width` (fallback) |
| `[export.stage_ir]` | `id`, `surfaces` (mesh material → surface code overrides), `[[variants]]` (`full`, sections, `fit_host`) |
| `[install]` | `art`: where the stage's own menu picture (`<stage>.art.png`) is cropped, `{ zoom, x, y }`, only the keys that are not the default (1, 0.5, 0.5) ([menu-images.md](menu-images.md#your-own-tile-and-stage-pictures)). `road_look` is no longer written: an older file's `road_look` (one look per surface kind, `{ Tarmac = "alsace_dark", Gravel = "wales" }`, or one look `"greece"`, which meant gravel only) is moved into the stretches' `look` on load ([Road looks](#road-looks)): each stretch without one takes its kind's |

## Placement and checks

Timing and surface points are stored as coordinates, so they stay where they are when the line is refined. Each
build projects them onto the line.

The build stops when:

- a point is more than **30 m** from the road;
- the timing points are out of order: start < split < split < finish < stop;
- there is less than **80 m** of road before the start, or less than **15 m** after the stop;
- `splits` has one entry, or more than two.

Unknown keys and leftover `TODO` values are rejected.

## From the deprecated format

Files with `schema = "acr-map-generator/stage"` are refused with a pointer to this section. To convert one:

| Deprecated | Now |
|---|---|
| `schema = "acr-map-generator/stage"` | `schema = "acrmg/stage"` (`version = 1`) |
| `[stage] country`, `region`, `location` | `[location] country`, `name`, `id` |
| `[stage] display_name` | `[stage] name` |
| `[stage] surface = "asphalt" / "gravel" / "gravel_loose"` | `[route] surface = "TarmacSmooth" / "GravelHard" / "GravelFine"` |
| `[[route.surfaces]] from_km, to_km, surface` | `[[route.surfaces]] surface, lat, lon` at each change (and one back to the main surface after the stretch) |
| waypoints from start to finish | a line from the line start (run-up included) to the line end, in the stage's route file; `[timing] start` / `finish` if they are not the ends |
| `route.length_km` (reference length) | `route.length_km` = published timed length |
| `[reference]` (e.g. `rally_maps`) | removed; use `notes`, `[event]` and `[[links]]` |

The first stage built and driven in the game, Tour de Corse 1998 SS8, was converted this way: its line is the centre
line its waypoints built.
