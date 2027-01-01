# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- A spec's `Location.PlateName` (fork extension): the name drawn on the location's logo and rally plates, when the menu's
  `Location.Name` has something more in it. Without it both are `Name`, as before.
- Replay camera frame width (fork extension, `ReplayCameras.cs`): the Stage IR's `frame_width_m` sets the scene width at the car from 8 to 20 m; the builder lowers only that camera's minimum focal length when zooming out is requested, while 8 m retains the existing framing.

### Fixed

- A seam a point wide in the drawn ground no longer keeps the vista's triangle under it (fork extension,
  `Visuals.VistaCover.cs`): one crossed the road on a 23 km stage and stopped the build ("visuals road corridor: vista ...
  1 over"). `stage-selftest` covers it.
- `mods/stage/build.ps1 -ExtractOnly` returns before `surface-map-check` (fork extension): that map is of DR2's surfaces, and
  game build 26756580 has no `PM_SurfaceSnow` and `PM_SurfaceDeepSnow` any more. Building a DR2 stage still stops there.

### Changed

- `acr-additive verify` finds the drawn mesh of a stage with variants in the package's export map, without reading the mesh
  itself (fork extension, `Verify.cs`): the same checks of nine stages, four of them with variants, take 18 s, not 175 s.
- With `ACRXS_TOOLS_READY` set, `mods/additive/build.ps1`, `mods/stage/build.ps1` and `scripts/play-session.ps1` do not build
  `acr-additive`, `acr-ref` and `acr-play`, and use those in `<work>\bin` (fork extension): for an app that comes with the
  tools finished (ACRMapGenerator #98). Without it nothing changes.
- `acr-additive`, `acr-ref` and `acr-play` are published as one framework-dependent `.exe` with their DLLs inside (fork
  extension; the scripts run `dotnet publish`, no longer `dotnet build`): Windows' Smart App Control checks each DLL by itself and
  stopped `acr-additive.dll` (ACRMapGenerator #573). It stops the one `.exe` too, as it is not signed.

### Added

- The IR's spectators as the game's living crowd (fork extension, `Crowd.cs`, ACRMapGenerator #344): spec `Crowd` (`autumn`,
  `summer` or `winter`; `gen-ir-spec.ps1 -Crowd`) gives the instances with a `crowd` to the game's crowd system, in groups
  with their voices, in place of still meshes. `stage-check` reads them back; `stage-selftest --crowd-cell`.
- An object template's render mesh in a texture of its own (fork extension, `VisualObjects.OwnTexture.cs`): `acr_texture`, a
  DDS in the Stage IR folder, drawn with the mesh's own UVs (ACRMapGenerator's concrete blocks, #601).
- A stage's own data layers (fork extension, `DataLayers.cs`): spec `OwnLayers` [{`Asset`, `Cells`} or {`Asset`, `Drive`}] makes stage-build
  copy Hafren's forward gameplay `DataLayerAsset` below the level under each name, add a `DataLayerInstanceWithAsset`
  for it to `WorldDataLayers` after Hafren's four, and move the listed cells to it; spec `DataLayers` [{`Row`, `Asset`}]
  makes the registry add those `DT_DataLayers` rows (a copy of a vanilla row with the path changed), and a variant's
  `DataLayers` lists them. `gen-ir-spec.ps1` gives every IR stage two (`DL_<Id>GameplayActors` with the forward
  gameplay cell, `DL_<Id>RallyProps`), and each variant a pair of its own (see the variants entry).
  `verify` checks the rows, that the assets are only in the stage's container, and each variant's list; `dt-selftest`
  covers `DT_DataLayers`; `install-ir-stages.ps1` stacks on other mods' `DT_DataLayers`. Checked in game: a stage with
  six instances loads, times and records a finish.
- Test play (fork extension, `tools/acr-play`, `scripts/play-session.ps1`, [docs/play-session.md](docs/play-session.md)):
  the pak of one session (a stage or one of its variants, car, weather, start time, wetness or snow) entered straight at the service park. It
  changes five of the game's own assets, and only as they were when it was checked (the event table by the one row it
  copies). After a game update that changes one no pak is made: exit code 5 when every change still fits (`-Try` makes
  it all the same, `-Accept` for a version found good), 4 when not, or when the login's state machine changed.
- Tapes (fork extension, `GameMeshInstances.Tape.cs`): `acr_tape`'s `class` may be
  `/Game/Data/Environments/Common/BC_LargeTapeActor`, the game's safety netting (`AcrMgSafetyNet_<n>`): written as the
  barbed wire, with its `InitialParticlesPositions` too (three rows of 11 points, 40 cm apart), as the game's stages
  have them. `stage-check` reads them back as the other tapes.
- Menu (fork extension, `MenuDifficulty.cs`): an IR stage's own difficulty. `gen-ir-spec.ps1` passes the Stage IR's
  `difficulty.level` (1-10) as the variant's `DifficultyLevel`, instead of Hafren South's 7; a new location's
  `DifficultyLevelData` is the mean of its stages' rounded half up, in its Easy / Medium / Hard band, instead of the
  surface template's. Round-trip self-checks against the templates' own values; `verify` checks the levels, the
  location's value and band, and the bands against the game's `DT_TracksDifficultiesRanges`.
- Menu (fork extension, `MenuRoadWidth.cs`): an IR stage's own road width. `gen-ir-spec.ps1` passes the Stage IR's
  `difficulty.width_m` (the median width of the timed gates, to 0.1 m) as the variant's `RoadWidth`, written to
  `AverageRoadWidness` (the stage selection's "Road Width") instead of Hafren South's 4.5. A round-trip self-check
  against the template's own value; `verify` checks it.

### Changed

- Menu (fork extension): the generated location logo is a new rally-plate banner: a charcoal plate with a gold rim, a
  map with a faint tulip arrow and a gold ACRMG band (`assets/rally-plate/banner-round.png`). "RALLY" and the location
  name are drawn over it in white Barlow Bold with a soft shadow, and it is scaled into the 485x218 logo
  (`scripts/menu-location-logos.ps1`, `tools/launcher/Logos.cs`). It replaces the coloured plate with stripes.
  - A name wider than its slot is squeezed horizontally and keeps its size. Below 80% of its width the build warns and
    suggests an own `logo.png`.
  - `logo_colors` / `-LogoColors` only turn the generated logo on: the colours are no longer used.
  - Barlow (SIL OFL 1.1) is in `assets/rally-plate/` with `OFL.txt`. The launcher embeds it, and the release zip carries
    `OFL-Barlow.txt` (#424).

### Added

- Menu (fork extension): a stage's own art and a location's own tile. `gen-ir-spec.ps1` passes `<IR>/menu/art.png` and
  `<IR>/menu/tile.png` (or `-ArtPng` / `-TilePng`) into the spec's `Menu.ArtPng` and `Location.TilePng`, with where to
  crop them (`-ArtZoom`, `-ArtX`, `-ArtY`, `-TileZoom`, `-TileX`, `-TileY`). `menu-assets --art-png` crops the backdrop,
  banner and lobby picture from it, `menu-locations` the tile, each the largest crop of its shape around one centre,
  made smaller by the zoom (`MenuArt.Placed`). Without them the template's pictures stay (#457).
- Registry (fork extension): a warning when the specs of one new location differ in its name, description or country,
  naming the stages; the first spec's is used, as before (#413).
- `verify` (fork extension): a new location's info box (`HistoryAndTrivia`) is the text of one of its specs (#413).
- Menu (fork extension): the generated location logo comes in eleven styles, picked by the spec's `Location.LogoStyle`
  (`gen-ir-spec.ps1 -LogoStyle`, `logo_style` in `stages.toml`): charcoal-gold (the default), green-gold, navy-white,
  petrol-white, burgundy-gold, maroon-white, charcoal-orange, purple-gold, brown-gold, slate-white and orange-white,
  one background each in `assets/rally-plate/banner-round-<style>.png`. An unknown style is warned about and gets the
  default; `gen-ir-spec.ps1` refuses one.
- Menu (fork extension): an own logo image can be put in the rally plate instead of fitted as it is
  (`gen-ir-spec.ps1 -LogoFrame`, spec `Location.LogoFrame`; `scripts/location-logo-frame.ps1`, called by
  `mods/additive/build.ps1`). The image covers the inside of the plate, centred, under the frame of the `LogoStyle`; the
  ACRMG band is left out with `-LogoNoTag` (`Location.LogoTag` false). `-LogoZoom` (0.1 to 8), `-LogoOffsetX`, `-LogoOffsetY`
  and `-LogoRotate` (`Location.LogoZoom`, `LogoOffsetX`, `LogoOffsetY`, `LogoRotate`) size, move and turn the image,
  held so that a larger one still covers the plate and a smaller one stays inside it. Its transparent parts show the style's plate colour (`assets/rally-plate/styles.json`) or
  `-LogoBackground` (`Location.LogoBackground`, #rrggbb). `-LogoText` (`Location.LogoText`) writes "RALLY" and the
  location name over it as the generated logo has them, in white with its shadow or in black (`-LogoTextColour`,
  `Location.LogoTextColour`), moved up or down by `-LogoTextOffsetY` (`Location.LogoTextOffsetY`, pixels of the plate); both logos draw the text with `scripts/rally-plate-text.ps1`. The frames are
  `assets/rally-plate/frame-<style>.png`, `band-<style>.png` and `frame-mask.png`.
- Menu (fork extension): `gen-ir-spec.ps1 -NoOwnLogo` writes the generated plate even when the IR has an own logo
  (`<IR>/menu/logo.png`), for a style picked over it.
- Cars (fork extension): a new location's rally plates. With the spec's `Location.Plates` (written by `gen-ir-spec.ps1`
  unless `-NoPlates`) the registry adds a `DT_StickersTrackLogos` row for the location, so the cars carry its banners
  instead of an empty plate: the wide banner beside the race number on the door (800x240) and the round sticker
  (800x352). `scripts/rally-plates.ps1` draws them in the location's `LogoStyle`: the round sticker is the location's
  menu logo at full size (the generated one, or an own `LogoPng` put in the plate with its `Logo*` options or fitted as
  it is), and the wide one from `assets/rally-plate/banner-wide-<style>.png` (the map and an ACRMG tab in
  the rim's colour) with "RALLY" and the name left-aligned in white and a border in the rim's colour
  (`assets/rally-plate/styles.json` `rim`; left out with `-PlateNoBorder`, `Location.PlateBorder` false). `menu-locations`
  writes them over vanilla Greece's textures into the registry container. The row is keyed by the location's row, which
  the game looks the plates up by (checked in the game), and `verify` checks it. The wide banner can have an own image
  instead, apart from the logo (`-PlatePng` with `-PlateOptions`, spec `Location.Plate`): it covers the banner, with
  the border, tab and text over it (`scripts/plate-wide.ps1`, `assets/rally-plate/wide-tab-<style>.png`) (#424).
- IR stages (fork extension): `acr_tape`'s optional `class` names the game's tape to stretch between the poles; besides
  the narrow tape (no `class`, as before), `/Game/Data/Environments/Common/BC_LargeTapeActorBarbedWireFence` is Munster's
  barbed wire, written as Munster's 695 are: its two ties, its end pole and its length (0.96 times the distance), the rest
  the blueprint's, so it needs no `material`. An unknown class is an error. Poles may be scaled now (Munster's branches:
  1 to 1.5): the ties are written in the pole mesh's frame not scaled, as the game's. A `knock_over` template's optional
  `mass_kg` is its mass in place of the mesh's (`BodyInstance` `bOverrideMass`, `MassInKgOverride`, as Munster's branch
  poles).
  `stage-check` reads both back (the tapes' class and length, the props' mass); `stage-selftest --barbed-cell <Munster
  cell>` writes the game's barbed wire again and expects its bytes (`GameMeshInstances.Tape.cs`,
  `GameMeshInstances.KnockOver.cs`) (#441).
- IR stages (fork extension): a stage's variants (the Stage IR's `variants`: shorter, the other direction), beside the full
  stage in one level and under one track (`docs/ir-stages.md`, Variants). Each has two data layers of its own, as the full
  stage has (spec `OwnLayers` with its `Drive`, `DataLayers`, its row's `DataLayers`), and its gameplay cell in one of Hafren's
  cells: the four not spatially loaded, then cells taken off Hafren's grid. stage-build's report has each one's cell and layer
  (`variant_layout`). `gen-ir-spec.ps1` gives each row the difficulty and road width of its own file; a new location's
  difficulty counts each stage once (its first row).
  With `-Marshals`, each drive has its own at its start and finish, in one of Hafren's cells (not the marshals' own host cells) loaded by that drive's
  layer alone, wherever on the stage it is (`Marshals.BuildDrives`, `Variants.Unspatial`); stage-build and `-Verify` check it. With `-ReplayCameras`, each has its
  own along its road, and each row its own start location. With `--keep-pacenotes 1` (by hand), the full stage keeps
  Hafren's table and each variant gets a copy of it under its own name; `stage-check` expects that.
  Each drive's own objects (`drive_objects` in its `stage.json`: its own rally day items from ACRMapGenerator, the signs,
  points, vehicles, course items and chicanes placed for that drive) go into its gameplay cell, so they are seen only when it is
  driven (`Visuals.DriveObjects.cs`): a `knock_over` one as a knock-over prop with the ground under it, a solid one (a
  canopy tent, a parked ambulance) by reference as the shared ones are, its colliders (the shared objects' rules) in
  the BakedData under that drive's GameplayActors layer alone, so they are there only while it is loaded
  (`Variants.Colliders.cs`; the game keys its own rally props' so). `[drive_objects] colliders = false` in
  `config/object-collision.toml` places the solid ones without colliders (drawn only). Checked in game: solid
  in their own drive, no invisible wall in another. One that cannot be placed is left out and reported, never drawn in the shared level, and gets no
  collider. The shared objects' refusals hold for them: a mirroring
  `acr_render.transform` stops the build, and one whose game mesh reaches into the road corridor (at the LOD read or at
  LOD0) is left out. The cell's `drive_objects` in the report has how many were listed and placed, and the BakedData's
  `drive_objects` each drive's colliders and stride; `stage-check` reads them back, checks that no cell holds another
  drive's and `StageVisuals` none, that each drive's colliders are keyed by its layer alone and by no other key, and
  fails a drive that has some and none placed, knock-over and solid counted together (some left out: a note each).
  Built without objects, the report says so and `stage-check` notes it.
  Stages without variants, and IRs without `drive_objects`, build as before.
- Menu (fork extension): an IR stage's own start location in the menu's `StartLocation`, from `coordinates.start_geo`, in
  place of Hafren South's 52°27'N 3°41'W (spec `Variants[].Start` in degrees, written by `gen-ir-spec.ps1`; `MenuInfo.cs`).
  `GeoCoordinates` is int64 degrees x 360000; the encoding is checked first by a round trip of the template's own value,
  else the template's stays, with a message; so does a start that is not a place (not finite, or past ±90 / ±180). `verify`
  checks it. DR2-ported stages (`gen-stage-specs.ps1`) have no `Start` and keep the template's (#412).
- IR stages (fork extension): an instance's `custom_data` (docs/stage-ir.md), the values the game's material reads per
  instance, written for the meshes placed by reference (`NumCustomDataFloats`, `PerInstanceSMCustomData`;
  `GameMeshInstances.CustomData.cs`). The game's spectators need it: without it their clothes are black (#353).
  `stage-selftest`, `stage-check` and `game-mesh-verify` cover it. Without the field nothing changes.

### Changed

- Registry: the specs are read in ordinal order of their paths, the whole list, not each folder's in the culture's
  order, so which spec of a location comes first does not depend on the machine (#413).

### Fixed

- A variant's `DataLayers` in the spec is written in the game's layout (a set of `DT_DataLayers` refs and an empty
  `RaceEventTypes` map, checked first on the template's own value); it was an array, a guess no spec used.
- Registry (fork extension): a new location's `Discipline` is Rally whatever it is cloned from. A Snow location, cloned
  from Livigno (the game's one circuit), was listed as a circuit. `verify` checks it (ACRMG #419).
- Menu (fork extension): a stage of one surface kind kept the clone template's Gravel in each sector's `SurfaceType`, so a
  Tarmac or Snow stage's sectors showed gravel in the menu. Every stage with a `Location.Surface` (IR stages, and DR2 France,
  Germany, Spain and Sweden) gets its kind now (`MenuSurfaces.cs`), checked first by a round trip of the game's own sector
  rows; when they do not encode the same way the sectors stay the template's, with a message. `verify` checks each sector's
  surface and accepts that fallback (#411).
- IR stages (fork extension): on the ground levelled for the service park each of the ground's sections took its normals
  from its own triangles only, so the light broke where two textures meet. They are joined across the sections now.
  `stage-selftest` covers it.
- `stage-build` (fork extension): its report was written before the checks and looked the same whether they passed or
  not. It now has `"checks"`: `{"done": false}` until they are done, then `"done": true` with the number of failures and
  the `FAIL` lines, written again after them (`StageBuild.cs`). The replay cameras' check names the rule and the cameras
  off it when it fails: `replay cameras: 1.8 to 5.0 m from the road's edge (needs 1.9 to 60 m: camera 5 at 1.8 m, from
  620 m)`.
- IR stages (fork extension): the replay's TV cameras stand beside the stage's road (#2; spec `ReplayCameras`,
  `gen-ir-spec.ps1 -ReplayCameras`, `ReplayCameras.cs`). They were Hafren's, left where they were: hundreds of metres
  from the road and below the ground, the last one for all of the road after 5.5 km. Now they stand where the IR's
  `replay/cameras.json` has them (docs/stage-ir.md), or without that file one about every 150 m, placed as the game's own are, by the
  ground alone. They follow the car and zoom with it. `stage-selftest` and `stage-check` cover it; one from the file can
  stand up to 60 m from the road's edge (set by hand in the app).
- IR stages (fork extension): stage-build's check of the native ground's box UVs no longer fails over a sliver of ground far from the
  stage's origin, where the rounding of its corners alone (1/32 cm at 3.5 km) is more than the check allows. Such
  triangles are counted in its line.
- IR stages (fork extension): a tree whose branches reach over the road was drawn as a bare orange post, its trunk's
  collider (#327). It is now drawn as the tree it is; its trunk still has to stand beside the road. Counted in the
  report's `trees_game_mesh_over_road`.

### Changed

- IR stages (fork extension): the native ground's classes are mixed into each other instead of parted by lines
  (`ground_blend` in `config/native-ground.toml`, on; `NativeGround.Blend.cs`, `DropIn.GroundMic.cs`). Fields, meadows, forest
  floor and banks are drawn in copies of the game's service park ground, up to four textures in one by the vertex
  colour, over 9 m at a border of the land cover map and 8 degrees of slope at a bank, with patches inside each where the colours are near, and in the
  repeat, tint, saturation and shine the game's stages draw each texture with (`[ground_look.*]`) instead of the same 1.5 times too bright
  for all. The road's worn edge follows. Same triangles, no more sections than before; the material costs more to
  draw. Rock, the verge and linings stay as they were, and `ground_blend = false` gives the ground of before.
  `stage-selftest` (its materials with `--visuals <config/visuals.toml>`) and `stage-check`, which reads each material back, cover it.
- IR stages (fork extension): the start's marshals stand upright and on the road's level. The one who starts the car was
  beside a narrow road, on ground up to 13 cm lower, and so stood in the road to his ankles once he walked onto it; he
  now always stands at the road's height, 3 m from its centre, and so stops in the middle of it. The others are at most 0.9 m from the edge, nearer where the ground is not level with the road, and lean 2 degrees at most (was 6).
- IR stages (fork extension): where a road's surface changes, its two looks meet on one ragged, slightly oblique line across
  it, as on the game's own stages, instead of mixing in round patches over 30 m (`RoadLooks.cs`; `road_look_wander_m` in
  `config/visuals.toml` in place of `road_look_blend_m` and `road_look_patch_m`). The road's edge keeps its worn strip
  up to the change.

### Added

- IR stages (fork extension): the native ground can follow a land cover map (#360): fields, meadows, forest floor, scrub,
  yards and wetland each in their own game texture, where there was one grass for all. The map is in the IR
  (`render/land_cover`, docs/stage-ir.md), `land_cover` in `config/native-ground.toml` turns it on, and a class of the map without a texture there
  is drawn as the default. The borders are cut smooth through the triangles (`NativeGround.Cover.cs`). Slopes (dirt, rock) and
  surface codes with a look of their own win over the map; the verge beside a road with a worn edge takes the map's class.
  Off by default; without it, or without a map, nothing changes. `stage-selftest` covers it.
- `stage-check` no longer stops at a stage whose only objects are decor (no largest drawn object).
- IR stages (fork extension): the road's UVs follow `road_line` of `stage.json` when it has one, a point every metre, instead of
  the gates 10 m apart (`RoadUv.cs`). In a hairpin the wheel lines turned in one or two sharp corners, up to 108 degrees;
  they now run round it. A side road has its own plain UVs from the road's edge on, without stray triangles of the road's.
  Without `road_line` nothing changes.
- IR stages (fork extension): dirt roads, the styles `gravel_dirt`, `gravel_dirt_stony`, `gravel_dirt_dark` and `gravel_dirt_red`
  (`RoadSoil.cs`, `[textured.gravel_dirt*]` in `config/visuals.toml`): a copy of Elatia's road material with three of the game's
  soil textures in its layers, their relief and their tints; the worn edge takes it too. `mods/additive/build.ps1` takes the
  template from the installed game. `report.json` `road_soil`; `stage-check` reads the materials back, and `stage-selftest` the four styles.
  A gravel ditch beside one (ACRMapGenerator's `DitchDirt`, `DitchDirtStony`, `DitchDirtDark`, `DitchDirtRed`) is drawn in the soil of
  the road's sides (`ground_look_DitchDirt*`, `[textured.ditch_dirt*]` for its worn outer edge) instead of Wales' grey gravel.
- IR stages (fork extension): the dust, the dirt thrown up and the tyre marks of the region the road's gravel is from
  (`WheelEffects.cs`; `wheel_particles`, `skid_material`, `skid_gravel_row` in `config/visuals.toml`). The host's level is
  Hafren South, so Greece's light gravel threw up Wales' dark mud (#345). With `gravel_fine` or `gravel_elatia` the level's
  two actors are set as in Elatia and Loutraki; one set per stage, that of the longer part of its gravel. `stage-check`
  reads them back and `stage-selftest` covers it. Hafren's gravel, asphalt-only and DR2 stages are not changed.
- IR stages (fork extension): decor that lies on the road. A template with `on_surface: true` (ACRMapGenerator's loose
  stones on gravel and along asphalt) is kept on the road where other decor is left out, if it has no collider and stands at most 15 cm
  high as placed (`OnSurface.cs`); the road checks around it stay on, unlike `on_road`'s. `pebble_cull_m`,
  `pebble_cull_paths` in `config/visuals.toml` fade those stones out from 80 to 100 m, as the game does.
- IR stages (fork extension, prototype): the road's edge worn into the ground as on the game's own stages (`RoadEdges.cs`),
  in place of straight lines between road, verge and ditch. A 1.1 m strip along the edge, 0.7 m of it beyond, side roads'
  too, is cut out of the road and the ground and drawn in the game's edge materials: asphalt into loose stones
  (`road_edge` in `config/visuals.toml`, the game's own `...SideInner`), then the stones into the very ground texture
  beside it (`road_edge_ground`, a copy of that material with its textures, tints and tiling changed:
  `Dr2Materials.EdgeMic`; only with the native ground). A gravel road's own gravel thins out into that ground instead
  (`road_edge_blend`, from 0.45 m inside the edge to 0.85 m beyond: the game's gravel roadside copied as a child of the
  stage's road material, so its gravel has the road's textures and tints:
  `Dr2Materials.EdgeRoadMic`; native ground only). It is all road on its inner line and all ground on its
  outer one whatever the ground's texture (`road_edge_blend_mix`; with the values of the game's roadsides a high grass
  stood at full along the inner line), its gravel as coarse as the road's beside it (`road_edge_blend_line`), and both
  lines are ragged in the mesh, up to 0.3 m either way with teeth of 10 to 30 cm (`road_edge_ragged_m`, `road_edge_detail_m`,
  `RoadEdges.Ragged.cs`). That makes a gravel stage some 9 % more triangles and its build about 15 s longer for 7.5 km. The
  build warns of values that would draw a straight line, and `stage-selftest` refuses one. A gravel ditch's outer edge is worn into
  the bank the same way (`[textured.ditch_gravel]`): 0.9 m, 0.3 m of it in the ditch, in a copy of the game's edge material. Where it
  begins and ends its gravel narrows over 5.5 m to a ragged tip on the road's edge, the strip round it too, instead of stopping square
  across; on a short one over at most 0.4 of its length at either end (`RoadEdges.Ends.cs`; `ditch_end_m`, `ditch_end_share`,
  `ditch_end_ragged_m`). An end at a side road or at another lining stays, as do concrete ditches'. Only how it is drawn. Beside such an edge the earth ditch, the gravel
  strip and the verge's gravel are drawn as the ground around them (`road_edge_open_codes`), so no band of another
  texture follows the road; their surface codes, and how they drive, stay. For Monte Carlo's and both Alsace asphalts, and
  Greece's and Hafren's gravels. No strip beside concrete ditches, where two looks are mixed, or beside a look without the keys.
- IR stages (fork extension): gravel looks get the road's second and fourth UVs as the game's road meshes have them
  (`road_uv1_share`, `road_ideal_line_per_m`; `RoadUv.cs`): the road in the middle half of UV1 and, in UV3, the distance
  from the driven line, which its material lays the wheel lines and the coarser gravel at the sides by. Elatia's gravel
  no longer 2.7 times too narrow across.
- IR stages (fork extension, prototype): the native ground's slope classes (grass, dirt, rock) are parted along smooth lines
  instead of the triangles' saw-teeth (`NativeGround.Borders.cs`; `smooth_borders`, `slope_smooth`, `min_patch_m2` in
  `config/native-ground.toml`), small patches going to the class around them, and light passes over the borders between
  surface codes without a crease.
- The marshals at the start and at the stop zone (fork extension, prototype; seen in game on Perafort SS1): a spec with `Marshals`
  (`gen-ir-spec.ps1 -Marshals`; `stage-build --marshals-legacy`, `Marshals.cs`, `UnvEdit.cs`) gets Hafren South's own
  14, among them the one who calls the car to the line and the one who stops it after the finish, with their
  animation triggers, moved to the stage's road. Copies of the two cells they are in are streamed in as levels of the
  stage, as the service park is; `ServicePark.AddStreamingLevel` now adds any number of levels. `stage-check` checks
  them. Without `Marshals` nothing changes.
- IR stages (fork extension): what a rally day puts along the road. A template with `on_road: true` is kept where the
  IR has it, on the road too, with its colliders (chicane bales, cones), and `stage-check` expects it there
  (`OnRoad.cs`); `acr_render.materials` gives a game mesh another material slot by slot (the crowd in the material of a
  pose, the van in an ambulance's livery; `GameMeshInstances.Slots.cs`); `acr_strip` draws a band along a line with a
  texture of the IR's (red and white tape; `VisualObjects.Strips.cs`, `Visuals.Strips.cs`);
  `knock_over: true` places an instance as the game's own loose prop, a `BC_PhysicsActor_C` the car knocks over (signs,
  cones), with invisible ground under it to fall on (`GameMeshInstances.KnockOver.cs`); `acr_tape` on a strip stretches the
  game's own tape (`BC_NarrowTapeActor_C`) between such poles (`TapePoleActor`), which the car breaks
  (`GameMeshInstances.Tape.cs`). IRs without them, and DR2
  stages, build as before.
- More race sectors than the host level has (fork extension, #209): an IR of three splits or more keeps them all.
  `acr-ref stage-build` copies the host's last split `RaceSector` actor (with its `Trigger` and `SplineLocations`)
  for each split past two, numbers the copies (`RaceSector.Index`, which is how the game tells sectors apart) and the
  finish after them, and adds them to the level's actor list (`RaceSectors.cs`); the report lists the copies and
  every sector's index. `acr-additive registry` grows the variant's `Sectors[]` to match. An IR of two splits or
  none builds byte for byte as before.
- The weather of a game region (fork extension): a spec with `Weather` (`gen-ir-spec.ps1 -Weather`: Wales, Greece,
  Alsace, MonteCarlo, Sweden, Livigno; `acr-additive Weather.cs`) gets that region's weather in place of its
  templates' (Wales): the track row's `WeatherTypesDistribution` and `OptimalAirTemperature` and each variant's
  `WeatherConfig`, copied from a vanilla stage of the region. `verify` checks them against the vanilla rows.
- IR stages (fork extension): ACRMapGenerator's earth ditches, `DitchEarth` (unlined, physics `PM_SurfaceGrass`), drawn
  in Greece's trampled soil (`T_TrampledSoil_BC`, every 3 m): `ground_look_DitchEarth` in `config/visuals.toml`.

- IR stages (fork extension): the ground in the game's own tiling textures instead of the aerial imagery, when the
  spec has `NativeGround` (`gen-ir-spec.ps1 -NativeGround`; `stage-build --visuals-native-ground`,
  `config/native-ground.toml`, `NativeGround.cs`, `Visuals.NativeGround.cs`): terrain triangles classed by surface code
  (the verge `DB0+`: Wales' gravel on soil), slope (dirt from 35°, rock from 55°) or the default (grass: Wales' tall
  grass, Monte Carlo's uncut grass), variants in seeded patches, box-projected UVs (no stretching on banks). Only the
  look changes: physics and geometry are byte-identical. `stage-check` checks the sections, that no imagery tile is
  drawn and that no triangle's UVs are stretched. Without `NativeGround` the ground bake is used as before.

- IR stages (fork extension): the native ground's relief (`relief = true` in `config/native-ground.toml`): each texture
  drawn with its own ORM (`_L`) and normal map (`_N`) from the game, as the game's own ground, instead of one flat
  roughness and no normal map. The MICs take `[dr2_textures] relief_mic_template` (`MI_DampMoldyConcreteUgfldhalw`, an
  `M_Simple` child with `Simple_Metallic` 0: the terrain `_L`'s blue channel, 80-160, is no metal), extracted into the
  stage legacy folder by `mods/stage/build.ps1`, the launcher and, for a work folder made before it, `mods/additive/build.ps1`
  (`Confirm-ReliefTemplate`). The sections get tangents along their box-projected UVs, in the frame of the game's own
  meshes (T along +U, (N x T) x sign along +V). A texture whose siblings are missing or not plain BC1 / BC5 is drawn
  flat and named in the report. `stage-check` checks the tangents and names the sections that fail. Where the service
  park's pad levels the ground (`ServicePark.FlattenGround`), a relief section's tangents are made again on the moved
  vertices instead of being dropped (before, they were derived from the normals while the flips stayed: Perafort SS1
  failed the check on 74% of its grass and dirt). `NativeGround.Relief.cs` (the maps and tangents) and
  `Visuals.NativeGroundRelief.cs` (the sections' MICs and the check), both new, with one-line calls from
  `Visuals.NativeGround.cs`; `Dr2Materials.Mic` takes an optional ORM and normal. With `relief = false` the stage is
  byte-identical to before.

- IR stages (fork extension): the grass placed by reference is set up as the game's own grass. Its
  HierarchicalInstancedStaticMesh components are those under `cover_cull_paths` (`/Game/Foliage/GroundCover/`).
  - **Fade-out.** They get `InstanceStartCullDistance` / `InstanceEndCullDistance` from `[objects] cover_cull_m =
    [100, 150]`, as most of the game's grass types (Loutraki: 26 of 32 components; its pebbles 80-100 m). The grass
    meshes have one LOD, so without it every clump in view was drawn at full detail.
  - **No flags.** Not the flags of the game's grass components (`CustomGrassRegistererComponent`: no dynamic
    shadow, no distance field lighting, not in reflection, sky or scene captures, density and cull distance scaling):
    set on these components, the grass went from the stage in the game.
  - **Check and opt-out.** `stage-check` reads the distances back. `GameMeshInstances.Cull.cs` (new); with
    `cover_cull_m = []` the components are byte-identical to before.

- IR stages (fork extension): the IR's objects settled on the service park's ground (`ServiceParkObjects.cs`, new;
  one-line hooks in `StageBuild.cs`, `ObjectColliders.cs`, `VisualObjects.cs`, `Visuals.IrObjects.cs`,
  `GameMeshInstances.cs`). The pad is levelled and the ground blended back around it after the IR placed its trees,
  grass and buildings on the ground as it was, so they floated over the cut and sank in the fill. Now an object within
  5 m of the pad is left out (the park's own buildings stand there), and one in the blend is moved up or down as the
  ground under it, in its colliders and its visuals. The by-reference check expects the same, from the pad the report
  keeps (`by_reference.service_park_pad`). Without a service park nothing changes.

- IR stages (fork extension): buildings with façades. A template with `acr_facade` {`texture`, `bay_m`, `floor_m`,
  `ground`, `window`, `balcony`, `balcony_share`} is drawn as its box with each wall cut into cells a bay wide and a
  storey high (storeys down from the roof, so a building split on a slope keeps its floors level), each cell a piece
  of the IR's own atlas (`render/facades.dds` for ACRMapGenerator) through a generated MIC: the ground floor, windows,
  or balconies up a whole column, picked from the instance id. The roof goes with the concrete objects. The texture
  makes the MIC writer without a ground bake (`Visuals.HasFacades`). `VisualObjects.Facades.cs` and `Visuals.Facades.cs`
  (new); one-line hooks in `VisualObjects.cs`, `Visuals.cs`, `StageBuild.cs`. Without `acr_facade` nothing changes.

- IR stages (fork extension): the start and finish gates are the game's own rally gantry (`SM_RallyGantry6m` .. `9m`
  by the gate's width, `MI_RallyGantryAcr`) placed by reference, instead of the 2 posts and banner, when objects are
  placed by reference (`[markers] gate_game_mesh`, `gate_game_widths_m`, `gate_game_margin_m`, `gate_game_material`;
  `Visuals.GameGates.cs`), its feet lowered to the ground under the lower leg (at most `gate_game_max_sink_m`). `stage-check` checks them against the IR's gates. DR2 stages are not affected.
- IR stages (fork extension): ACRMapGenerator's painted lines (`RoadLine`) and gravel edge strip (`VergeEdge`) drawn
  as linings, `[textured] ground_look_RoadLine = "paint"` (Monte Carlo's `T_Melting_Snow_B`, a near-white that reads
  as worn paint, 2 m tiles) and `ground_look_VergeEdge = "gravel"`; its hard concrete ditch (`DitchConcreteHard`) as
  concrete. `[road] paint_codes` (`["RoadLine"]`): codes drawn with the road where no lining is set for them, not as
  terrain.

### Changed

- IR stages (fork extension): the native ground's class by slope (grass, dirt, rock) is taken from the triangle's
  vertices' smooth normals, not its own face's (`NativeGround.Classify`), so a bank near a threshold is no longer a
  patchwork of single triangles (ACRMapGenerator's Perafort SS7, within 15 m of the road: 13,700 patches of 1-4
  triangles -> 5,200). Only which texture a triangle gets changes.
- IR stages (fork extension): no edge posts by default. The white posts on both gate edges (a check of the road's
  width from the first tests) are drawn only when the spec has `EdgePosts` true (`gen-ir-spec.ps1 -EdgePosts`,
  `stage-build --visuals-edge-posts`, default 1, so DR2 stages keep them); the posts section stays, empty, and
  `stage-check` expects none. `gen-ir-spec.ps1` always writes `EdgePosts`.
- IR stages (fork extension): installing builds the menu tables and verifies them in 12 s instead of 89 s (eight
  stages of 3-35 km): `acr-additive` reads a Stage IR's `stage.json` without its `objects` block, which the menu never
  uses (72 MB in a 35 km stage), and once per run (`IrJson.cs`). The tables and menu pictures are byte for byte the same.
- Internal: the repeat a section's box UVs were projected with is kept on the section (`ProcMesh.Section.BoxRepeatCm`)
  instead of a side table keyed on the section object, which a copied section would have lost without a word (the
  service park's pad would then have left its moved triangles stretched). The build output is byte-identical.

- Internal: `stage-build` reads `stage.json` once (`StageBuild.Ir.Json`); the objects' colliders and
  meshes, the road looks and the pacenotes take it from there instead of reading the file again (six reads before).
  The build output is byte-identical.

- Internal: the unversioned property slots of a class (own properties first, then each super's) are walked in one
  place (`UnvSlots` in `Schema.cs`), with one table of value sizes; Splines, Scenery and the game meshes' instance
  components each had their own, and the size tables had drifted apart (Scenery and the instance components now also
  know 2-byte integers, int-backed enums, `Color`, `Vector2D`, `LinearColor` and `Quat`, where they stopped before).
  The build output is byte-identical.

- Internal: the visuals options go into the report and back out in one place (`Visuals.Options.ToReport` /
  `FromReport`); stage-check read them back by hand and left out the road styles and the native ground (unused by
  the check so far). The build output and stage-check's results are byte-identical.

- A road look per stretch (fork extension, IR stages): a Stage IR whose `surface_segments` carry a `style` has each
  stretch's road drawn in it (`RoadLooks.cs`: each road triangle takes the stretch its centroid projects to on the
  centre line), meeting where it changes as between kinds. `--visuals-road-styles` (`VisualStyles`)
  is then for the stretches without one; an IR without styles is drawn by kind as before.
- IR stages (fork extension): road triangles within `road_follow_max_m` of the centreline whose road-following UV0 is
  stretched past `[textured] road_planar_over_stretch` (1.5x; the mouths of side roads at junctions, the inside of
  tight bends) get world-planar UVs at the same scale, as the side roads further out do (`RoadUvStretch.cs`, one call
  in `RoadUv.cs`; reported as `stretched_planar_triangles`). A stage with many junctions failed `stage-check`'s road
  UV check (92 % of triangles within 1.5x, 95 % needed). DR2 stages are not affected.
- Visuals (fork extension): a ground code with a lining (`ground_look_<code>`) is drawn with it also when it is one
  of the road's codes (a painted centre line lies under the route's centre line, which makes it one); before, the
  road came first. Which section a collision code goes to is now `GroundLooks.Target`, one call in `Visuals.cs`.

- IR stages: the default tarmac road look (`[textured.tarmac]`) is Monte Carlo's asphalt (`MI_SisteronAsphalt1`,
  neutral grey with cracks and tyre marks) instead of Alsace's (`MI_SaverneAsphalt1Simple`); `-VisualStyle
  tarmac_alsace` keeps the old one. DR2 stages are not affected.
- Decor objects (fork extension, IR stages): their budget is in bytes of the visuals export, `[objects]
  max_decor_bytes` (400 MB; it replaces `max_decor_triangles`), and never more than the room the export has left
  after the ground, road, vista and other objects. Each instance is counted before it is drawn, as the export writes
  it (`ProcMesh.VertexSize`; the same numbers as before, without writing the decor twice); the report adds
  `decor_budget_bytes`. Decor placed by reference (`game_mesh_by_reference`) takes none of it and is never dropped
  for it.
- Game meshes by reference (fork extension, IR stages) are on by default: `[objects] game_mesh_by_reference = true` in
  `config/visuals.toml` (`false` copies them into the visuals mesh as before). Only IR stages have game meshes, so DR2
  stages build as before; the report's `by_reference` block is there only when a game mesh was offered.
- The fork's code in upstream files moved to files of its own (partial classes), leaving one call where it was:
  `VisualObjects.GameMeshes.cs` (the game meshes acr_render names, by reference), `VisualObjects.Decor.cs` (decor),
  `Visuals.IrObjects.cs` (reading the game meshes, object textures, the export's 2 GiB check, the decor line),
  `ProcMesh.Bytes.cs` (the export's size before it is written) and `StageSelfTest.Fork.cs` (their self-tests). Builds
  are byte for byte the same.

### Fixed

- The tools run on a CPU without AVX2 and BMI2 (fork extension, #328). The `oodle-data-shared.dll` CUE4Parse downloads does
  not (0xC000001D). There `acr-ref` and `acr-additive` load retoc's `oo2core_9_win64.dll` instead, or an older
  library beside either tool (`OodleFile.cs`). Nothing changes on other CPUs.
- A damaged Oodle library is replaced (fork extension, #292). `acr-ref` and `acr-additive` only looked whether
  `oodle-data-shared.dll` was there, so one cut short or damaged was loaded at every run, and could crash the tool
  (0xC000001D). It is now checked by its SHA-256 before it is loaded (`OodleFile.cs`): another file is downloaded
  again and kept as `.other`; offline it is used as it is, with a warning. A download goes to a file of its own first.
  The build scripts say what 0xC000001D means and what to do (`mods/common/exit-hint.ps1`).
- IR stages (fork extension): a short stretch of another surface is drawn as road (#272). The road was drawn from
  the surface codes under 5 % or more of the centreline, so 340 m of GravelHard on a 7 km tarmac stage (3 %) was
  drawn as the ground, grass where the road is. The codes an IR's `surface_segments` gives are now road whatever
  their share (`RoadSurfaces.For`, `Ir.RoadCodes`). DR2 stages build as before.
- The marshals at the stop (fork extension, prototype): they stand on the road (#233). The group a spec with
  `Marshals` puts at the stop zone stood beside the road, Hafren's open place carried over; now the one who stops
  the car stands at the middle of the road, as the start's stands at its line, and the rest spread across it, their
  place on each side in Hafren compressed into the road, at least 0.8 m from each other (`Marshals.cs`). Without `Marshals` nothing changes.
- IR stages (fork extension): the ground's, walls' and road's textures no longer stretched into streaks. A
  ProceduralMeshComponent draws its UVs as 16-bit floats, so UVs projected from world positions or measured from the
  start were rounded by up to metres. `UvWrap.cs` (new, one-line hooks in `Visuals.cs`) takes whole repeats off them per
  group of triangles, in steps of `[textured] uv_wrap_repeats` (16; the trajectory UVs `uv_wrap_trajectory_repeats`,
  4), copying the vertices on the borders (Perafort PR87 SS8: 4 % more vertices). `stage-check` reads the cell's UVs back
  as 16-bit floats. Without the keys, and for DR2 stages, nothing changes.
- Installing IR stages (fork extension): a stage mod whose container retoc cannot list is now named in a warning.
  Before, it was taken for one without menu tables, so its stages could vanish from the menu without a word. When
  another mod's DT_Levels cannot be read, the warning now says the stacking check was skipped, and the folder it
  was read into is removed either way.
- IR stages (fork extension): no ring without ground between the drawn corridor and the vista. A vista triangle over a
  100 m cell the ground touches is dropped only when the ground covers all of it; covered vertices go down by `[vista]
  cover_sink_m` (1 m), so the coarser vista does not show through the ground. `Visuals.VistaCover.cs` (new). Without the
  key, and for DR2 stages, as before.
- The native ground's relief (fork extension): the MIC template extracted for it is read from `config/visuals.toml`
  (`relief_mic_template`), not kept as a second copy in `scripts/native-ground-lib.ps1`.
- The native ground's relief (fork extension): installing a stage into a work folder made before the relief no
  longer fails at `retoc to-zen` ("unexpected argument"). Extracting the relief's MIC template there
  (`Confirm-ReliefTemplate`) let retoc's output into the stage's mod folder path.
- IR stages (fork extension): where the service park's pad moves box-projected ground (the native ground, the ground
  bake's steep and lining sections)
  (`ServicePark.FlattenGround`), the moved triangles' box UVs are projected again on the plane their normal now
  points along most, so a steep batter's texture is no longer stretched (Perafort SS6: 7,852 triangles stretched,
  the stage check failed; it now passes). `NativeGround.Reproject.cs` (new), with one-line hooks.
- Game meshes by reference and the game's gantry (fork extension) are for IR stages only (`Ir.FromProducer`): a DR2
  stage (`mods/stage/build.ps1`) keeps its copies and its posts and banner whatever `config/visuals.toml` says. The
  export's 2 GiB check (`CheckExportRoom`) runs for IR stages only too.
- The start and finish gantries are placed both or neither (`GameMeshInstances.Refusal` checks both first): one
  refused no longer leaves its gate with the gantry and the posts.
- A game mesh read at a LOD above 0 (`acr_render.lod`) is placed by reference only if its LOD0, which the game draws,
  is clear of the road corridor; else it is copied at the LOD it passed at (`objects.by_reference.copied_lod0_on_road`).
- The vista's exclusion takes the road-look sections (`road:<style>`) too.
- `-Verify`: a mixed stage's `SurfaceTypes` may be the template's when the registry left the split out (its encoding
  check, `MenuSurfaces.SelfCheck`).
- The visuals mesh is measured before it is written (`ProcMesh.SectionBytes`; fork extension): when it would not fit
  in the gameplay cell, whose exports are written together under 2 GiB, `stage-build` stops with a message naming
  the largest sections instead of running out of memory while writing. `stage-selftest` checks the count against
  the writer.
- The road's ground codes of an IR from another producer (fork extension, `stage-build --ir-producer 1`, which
  `build.ps1` passes for a spec with `IrDir`) whose centreline runs over codes other than `[road] surfaces`
  (`RoadSurfaces`) are those found under the centreline itself; the samples 2 m either side still count towards each
  code's share but no longer bring in a code of their own. On a narrow road they landed on the verge (`DB0+`), which
  was then taken for road: its triangles got the road's UVs and `stage-build` failed "road UVs follow the road".
  DR2 stages keep the rule as it was (this fix first applied to them too).
- The visuals check accepts no drawn collider shapes only for an IR from another producer (`--ir-producer 1`), as
  meant; it also let through a DR2 stage built textured without DR2 textures (v1.7) that drew none.
- The ground checks of `stage-build` (raycasts at the gates and every metre along the centreline) no longer
  report a missing ground where a point falls on the edge two triangles share: float32 rounding put such a point
  just outside both (a slack of 1e-4 in the barycentric test). A 0.5 m LiDAR terrain mesh puts many points on edges.
- `acr-ref` reads the slot layout of `DMSplineComponent` (where `SplineCurves` and `MetaData` are) from the
  usmap instead of fixed slots 9 / 7, and steps over fixed-size properties before `SplineCurves`. ACR build
  26756580 has them at 2 / 0, so `stage-build` could not read the CenterSpline there. Without a usmap the old
  slots are used; a usmap that cannot be read is reported as any other error (exit code 2).
- `acr-ref export --out` streams the JSON to the file, so a large package (Sweden Vargåsen's baked collision,
  1.4 GB of JSON) no longer runs out of memory.
- `config/visuals.toml`: the start / finish gates use `MI_WallPlastic` and the `other` objects `MI_WallMetal`.
  ACR 0.7.0 (0.7.0.109370, Steam build 26756580) has no `MI_SurfaceGrass` or `MI_WallBasic`; a stage built with
  them imported a package the game does not have, and the install's check ("all hard imports resolve") refused it.

### Added

- IR stages (fork extension): a template with `acr_render` {`mesh`, `material`, `transform`} in `stage.json` is drawn
  with that game static mesh and material, read from the player's game at build time (`GameMesh.cs`), e.g. the game's
  W-beam guardrail; `acr-ref mesh-uv <mesh> --out f.obj` writes the mesh in a template's frame and prints each
  section's material path. Without `acr_render` nothing changes.
- Trees and other game meshes in their own materials (fork extension, IR stages): `acr_render.material` may be `null`
  (or absent): each section of the mesh is then drawn with the mesh's own material (e.g. a foliage mesh's bark and
  leaf MICs, imported with their own class) and its own normals, tangents and binormal sign, UV0..UV3 and vertex
  colours (the procedural mesh writer takes per-vertex colours and `bFlipTangentY`; `ProcMesh.cs`). `acr_render.lod`
  (optional, default 0) picks the LOD read; past the last one the last. A tree template (trunk shape class) with a game
  mesh is drawn with it instead of trunk prisms, unless it reaches into the road corridor (then its trunk shapes, as a
  render mesh falls back to its colliders); its colliders are kept in BakedData as before. Game meshes have their own
  per-instance limit, `max_game_mesh_triangles` (10000; other render meshes keep `max_mesh_triangles`, 4000), and
  sections whose material matches `game_mesh_skip_materials` (impostor and billboard cards) are not drawn (`[objects]`
  in `config/visuals.toml`). `acr-ref mesh-uv --lod N` shows another LOD and lists every LOD's triangles. A template
  with a `material` is drawn as before; DR2 stages are not affected.
- Decor objects (fork extension, IR stages): a template with `"decor": true`, an `acr_render` game mesh and no shapes
  (`bodies[].shapes` empty), e.g. ACRMapGenerator's grass clumps (`SM_Drygrass04`, `SM_HighGrass_01`, `SM_WildGrass01`)
  and low shrubs (`SM_Boxthorn01`), is drawn with that mesh like the game-mesh trees (its own materials, sections
  matching `game_mesh_skip_materials` left out, the mesh read once per template) and never collides: nothing goes into
  BakedData and nothing is counted as solid. `[objects]` in `config/visuals.toml`: `decor` (true; false: not drawn,
  reported) and `max_decor_triangles` (1500000) for all decor together; over it the instances farthest from the road
  edges are dropped. An instance whose mesh reaches into the road corridor as a solid render mesh may not is dropped,
  never drawn as a proxy. The report's `objects` block gives `decor_instances`, `decor_triangles`,
  `decor_dropped_budget`, `decor_dropped_road`, `decor_dropped_too_heavy`, `decor_export_bytes`, `decor_export_share`
  and a line per template (`decor_templates`) with its export bytes per instance (~100 per vertex with UV0 only: a
  110-triangle grass clump ~21 KB, the 3222-triangle boxthorn ~870 KB). `decor: true` on a template with shapes is
  ignored (listed in `decor_ignored_with_shapes`). Without decor templates nothing changes.
- Game meshes by reference (fork extension, IR stages, off unless asked): with `[objects] game_mesh_by_reference = true`
  in `config/visuals.toml` the game meshes drawn in their own materials (trees, houses, decor) are placed as
  components of the visuals host's `SplinesActor` instead of being copied into the visuals mesh: one
  `HierarchicalInstancedStaticMeshComponent` per (mesh, material override) with a cluster tree built as the engine
  does, or one `StaticMeshComponent` per instance where a material does not allow instancing (the buildings'
  `M_MasterBuildings`). The game then draws them with their own LODs, impostors and wind, and the stage container
  holds no copy of their vertices (Perafort SS1: 1.37 GB container, 5.9 M visuals triangles -> 0.36 GB, 0.56 M
  triangles; 5280 instances in 74 components). Collision stays off (colliders in BakedData as before); the same checks decide which
  instances are drawn; mirrored instances stay in the visuals mesh. `stage-check` reads the components back (matrices
  against the IR, LOD0 handedness, physics bounds, road corridor), `stage-verify` and the new `acr-ref
  game-mesh-verify` read them through CUE4Parse; the report's `objects.by_reference` block lists them per mesh.
  `LegacyPackage` can append exports (`AddExport`, `SetExportDeps`, `FindOrAddImport`), growing the export map,
  depends and preload tables; `stage-selftest` covers it and the cluster tree. Off by default; DR2 stages are not
  affected.
- IR stages with a ground bake (fork extension): an object class with `object_<class>_texture` in `[textured]` of
  `config/visuals.toml` is drawn with that game texture (a new MIC, box-mapped every `object_<class>_tile_m`) instead
  of its flat colour: metal (guardrails), rock (retaining walls), concrete.
- Road looks a spec can ask for with `VisualStyle` (fork extension, IR stages): `[textured.tarmac_montecarlo]`,
  `tarmac_alsace`, `tarmac_alsace_dark`, `tarmac_greece`, `gravel_elatia`, `snow_vargasen` in `config/visuals.toml`.
- A road of several surface kinds drawn with each kind's look (fork extension, IR stages): the spec's `VisualStyles`
  (`gen-ir-spec.ps1 -VisualStyles "Gravel=gravel_elatia"`, `stage-build --visuals-road-styles`) puts the road's
  triangles of each listed kind (by their physical material: Tarmac, Gravel, Snow) in a section of their own with that
  style's road material, UVs and vertex colour (`RoadLooks.cs`); the rest keep `VisualStyle`'s. Without it the road
  is one section as before. Where the surface
  changes: see Changed above.
- Ground drawn with a lining texture of its own by surface code (fork extension, IR stages with a ground bake;
  `GroundLooks.cs`): `ground_look_<code> = "<lining>"` in `[textured]` of `config/visuals.toml` puts the collision
  triangles of that code in a section of their own, "terrain:lining_<lining>", drawn with `ground_<lining>_texture`
  (a new MIC, box-mapped every `ground_<lining>_tile_m`) instead of the ground bake. ACRMapGenerator's lined ditches:
  `DitchConcrete` in Monte Carlo's light grey wall concrete (`T_ConcreteWall01_B`), `DitchGravel` in Wales' brownish
  gravel on soil (`T_GravelOnSoil_00_BC`), 2 m tiles; its bare rock, `GroundRock` (physics `PM_SurfaceRock`), in the
  steep texture (Monte Carlo's `T_Rock_Surface_rmshykp0_2K_D`), 4 m tiles. Without such codes nothing changes; DR2
  stages are not affected.
- The menu's surface split of a stage with several surface kinds (fork extension, IR stages; `MenuSurfaces.cs`, called
  from `registry`): the variant's `SurfaceTypes` (the stage card) from the Stage IR's `surface_mix` (e.g. Tarmac 66,
  Gravel 34, as Elatia's Gravel 85, Tarmac 15), each sector's `SurfaceType` from the kind of most of it, and a new
  location's `SurfaceTypesData` from its stages' split by length. A stage of one kind, or without `surface_mix` (DR2
  stages), keeps the vanilla surface stage's 100 % as before. The bytes are checked first against Elatia's and Greece's
  rows; `verify` accepts the split.

- IR stages' pacenote words reach the game (#88): a corner row says the token's `pre` words before the corner (after
  the conjunction: "Into Caution Right3") and its `extras` after its modifiers ("Right3 Tightens OverCrest"); a `note`
  token (words with no corner) is a row of its own words at its span. They are the game's token names
  (`DT_PacenoteTokens_EA`), written as they are. The stage-build report counts them (`words`, `note_rows`).
- `config/sky.toml`: an `estonia` section (South Estonia, a July afternoon).
- The sky of an IR stage is the sun of its own place: `gen-ir-spec.ps1` writes the spec's `Sky` from the IR's
  `coordinates.start_geo` (a local summer afternoon; the time zone is `-SkyTimeZone`, the legal one ACRMG passes,
  else the longitude's hour), and `mods/additive/build.ps1` passes it as a `[stage]` section of a copy of
  `config/sky.toml`. `-SkySection` still picks a section instead.
- A gravel IR stage that is mostly `GravelFine` (the gravel of ACR's Greek stages; `GravelHard` is Wales') gets the Greek
  gravel road look: `[textured.gravel_fine]` in `config/visuals.toml` (Loutraki's `MI_LoutrakiGravel1`, in the UV layout
  of its road meshes), chosen by `gen-ir-spec.ps1` (`-VisualStyle`, the spec's `VisualStyle`) and passed by
  `mods/additive/build.ps1` as `--visuals-style`. `-VisualStyle gravel_hard` keeps Hafren's gravel road by choice.
- `gen-ir-spec.ps1`: the menu surface (Gravel / Tarmac / Snow) comes from the IR's `location.surface` when the IR gives
  one; otherwise from the longest surface, where cobblestones now count as Tarmac.
- IR `sources.credit` is appended to the location info-box text.
- `acr-ref pacenote-survey --table <table> --cell <cell> --dump <prefix>`: any stock stage's pace-note rows and its
  CenterSpline as CSV, for calibrating pace-note generators outside the tool.
- Every DiRT Rally 2.0 stage that fits (106 of 156, start to finish at most 9 km) can be built.
  The launcher still starts with the recommended 30. In Choose stages, `all` selects every stage
  that fits and `default` restores the 30. The 50 longer stages are listed and cannot be built.

## [0.1.0-beta.1] - Unreleased

First public beta (not yet published). Brings stages from *DiRT Rally 2.0* into *Assetto Corsa
Rally*, built locally on your PC from your own copies of both games.

### Added

- 30 stages across 13 locations (Argentina, Australia, Finland, Monte Carlo, Germany, Greece,
  New Zealand, Poland, Scotland, Spain, Sweden, USA and Wales), listed in `config/stages.toml`.
  Stages appear next to the vanilla ones in the stage menus.
- Per-stage generated menu images (route map, track map, height profile) and loading backdrops.
- Pace notes generated for each stage, using the game's own call tokens.
- Offline verification of every built stage and of the menu registry before installing.
- Installer script that hard-links the generated files into the game's `~mods` folder, and an
  uninstall switch that removes only files this project created (`zz_acrxs_*`).
- Repository hygiene: dual MIT OR Apache-2.0 licensing, third-party notices, contribution and
  security policies, and `scripts/check-repo-content.ps1`, which refuses game-derived files in
  the repository.