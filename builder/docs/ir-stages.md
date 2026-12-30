# IR stages: building stages from non-DR2 Stage IRs

How to turn a Stage IR v2 folder made by another producer (e.g. ACRMapGenerator, built from open elevation and map
data) into an ACR stage with its own menu entry, without any DR2 data. The IR contract (which `stage.json` keys are
read) is in docs/stage-ir.md, "IRs from other producers". Living next to other stage mods is in docs/other-mods.md.

The DR2 path (`config/stages.toml`, `scripts/gen-stage-specs.ps1`, the launcher) is unchanged by any of this.

## One-time setup

- .NET 10 SDK, PowerShell 7, Rust (rustup) and git, as in CONTRIBUTING.md.
- The work folder must be **on the game's drive**: the vanilla view is built from hard links to the game's paks. It is
  `work\` in the checkout unless `$env:ACRXS_WORK` points elsewhere (e.g. `E:\acr_work` when the checkout is on C:).
  Every path below written as `work\...` is under that folder.
- retoc and the mappings tool into `work\bin\bin`:

  ```powershell
  cargo install --git https://github.com/trumank/retoc retoc_cli --root work\bin
  cargo install --path tools\acr-mappings --root work\bin --locked
  ```

- The usmap for the installed game build (starts ACR, reads it, closes it; read-only):

  ```powershell
  work\bin\bin\acr-mappings.exe dump --game "<ACR dir>" --allow-build-mismatch
  work\bin\bin\acr-mappings.exe validate --game "<ACR dir>" --tool work\bin\acr-additive\acr-additive.exe
  ```

  `--allow-build-mismatch` is for a game build newer than the one in `tools\acr-mappings\signatures.toml`
  (`verified_build`); `validate` then tells whether the file is good. ACRMG's app runs both the same way.
  It writes `work\mappings\<build>.usmap`. Point `ACR_USMAP` at it for `mods\additive\build.ps1`.
- `mods\stage\build.ps1 -ExtractOnly` once (texture templates in `work\acr\legacy-vanilla`).

Environment for the commands below:

```powershell
$env:ACR_GAME_DIR = '<ACR dir>'
$env:ACR_USMAP    = "$PWD\work\mappings\<build>.usmap"
# optional: own file prefix and package root, so nothing collides with ACR Extra Stages' zz_acrxs_* / /Game/AcrXs
$env:ACRXS_PREFIX       = 'zz_acrmg'
$env:ACRXS_CONTENT_ROOT = 'AcrMg'
```

## 1. Spec from the IR

```powershell
pwsh -File scripts\gen-ir-spec.ps1 -Ir <IR folder> -Id AcrMgCorsicaSS8 -LocationRow AcrMgCorsica
```

Writes `work\acr\specs-ir\<id>.json`. `-Id` is the stage's row and package name (letters and digits). Start it, and the location row, with a name of your
tool's own (ACRMG: `AcrMg`): a row name is a table's key, so another stage mod's row of the same name clashes with yours
(see [other-mods.md](other-mods.md#row-names)). Everything else
comes from `stage.json` and can be overridden:

| option | default |
|---|---|
| `-ContentRoot` | `$env:ACRXS_CONTENT_ROOT`, else `AcrXs`: packages under `/Game/<ContentRoot>/Stages/<Id>/` |
| `-LocationName`, `-LocationRow` | `location.name` up to the first comma; the row is its PascalCase |
| `-Country` | from `location.country` (ISO code or English name) -> a vanilla `DT_Countries` row |
| `-Surface` | longest `surface_segments[].surface` -> Gravel / Tarmac / Snow |
| `-Template` | the vanilla location of that surface: Wales / Alsace / Livigno (its tile and info-box data) |
| `-Description` | "<location.name>. Built from <sources.attribution>." (ACRMapGenerator passes its own: the project's description, its author, its credit and the data's). Specs of one location that differ in it, its name or country: a warning, and the first spec's is used (fork extension) |
| `-Tile`, `-Logo` | a vanilla tile / logo row; default: the IR's own tile (below), else the template's, and a generated "RALLY <location>" plate |
| `-TilePng` | the location's own tile, any size (default `<IR>/menu/tile.png` when it exists; `none`: the template's, as ACRMG passes when the project has none), spec `Location.TilePng`: cropped to 406x737 around `-TileX` / `-TileY` (the crop's centre, shares of the image's width and height, default 0.5) and made smaller by `-TileZoom` (1 to 8) (`MenuArt.Placed`). Not with `-Tile` |
| `-ArtPng` | the stage's own art, any size (default `<IR>/menu/art.png` when it exists; `none`: the template's), spec `Menu.ArtPng`: its backdrop (1325x922), banner (1720x448) and lobby picture (170x100), each the largest crop of its shape around `-ArtX` / `-ArtY`, made smaller by `-ArtZoom`, as the tile. Without it the template's pictures stay |
| `-LogoColors` | no longer used (the generated plate's look is `-LogoStyle`); kept so old calls still work |
| `-LogoStyle` | the generated plate's style, spec `Location.LogoStyle`: `assets/rally-plate/banner-round-<style>.png` (charcoal-gold, green-gold, navy-white, petrol-white, burgundy-gold, maroon-white, charcoal-orange, purple-gold, brown-gold, slate-white, orange-white); default charcoal-gold. With `-LogoFrame` also the frame's |
| `-LogoFrame` | an own logo (`-LogoPng` or `<IR>/menu/logo.png`) is put in the rally plate of `-LogoStyle`, spec `Location.LogoFrame` (`scripts/location-logo-frame.ps1`): it covers the plate's inside, centred, under the style's frame. Without it the image is fitted as it is (`scripts/location-logo-png.ps1`) |
| `-LogoNoTag` | with `-LogoFrame`: the plate without its ACRMG band, spec `Location.LogoTag` false |
| `-NoOwnLogo` | the generated plate even when the IR has an own logo (`<IR>/menu/logo.png`): a style picked over it in the app |
| `-NoPlates` | no rally plate banners on the cars. By default the spec has `Location.Plates`: the location's round sticker and the door's wide banner, in `-LogoStyle` (`scripts/rally-plates.ps1`, `DT_StickersTrackLogos`) |
| `-PlatePng` | an own image on the door's wide banner (default `<IR>/menu/plate.png` when it exists), spec `Location.Plate`; with `-PlateOptions` "tag=true;style=<style>;zoom=1;x=0;y=0;rotate=0;background=#rrggbb;text=false;text_colour=white;text_y=0" (any of them) (`scripts/plate-wide.ps1`). The round sticker is the location's menu logo |
| `-PlateNoBorder` | the door's wide banner without its border in the style's rim colour, spec `Location.PlateBorder` false |
| `-LogoZoom` | with `-LogoFrame`: the image's size, 1 (the default) covering the plate's inside, 0.1 to 8; smaller shows the background around it. Spec `Location.LogoZoom` |
| `-LogoText` | with `-LogoFrame`: "RALLY" and the location name written over the image as the generated logo has them (`scripts/rally-plate-text.ps1`), spec `Location.LogoText` |
| `-LogoTextOffsetY` | with `-LogoText`: the text moved down by pixels of the 800x352 plate, up when negative (default 0), spec `Location.LogoTextOffsetY` |
| `-LogoTextColour` | with `-LogoText`: `white` (the default, with a soft shadow) or `black`, spec `Location.LogoTextColour` |
| `-LogoRotate` | with `-LogoFrame`: the image turned clockwise about its centre, in degrees (default 0), spec `Location.LogoRotate` |
| `-LogoBackground` | with `-LogoFrame`: the colour (#rrggbb) behind the image's transparent parts, spec `Location.LogoBackground`; default the style's plate colour (`assets/rally-plate/styles.json`) |
| `-LogoOffsetX`, `-LogoOffsetY` | with `-LogoFrame`: the image's centre moved right / down by a share of the inside's width / height (default 0), spec `Location.LogoOffsetX` / `LogoOffsetY`; held (by the turned image's bounding box) so that a larger image still covers the inside and a smaller one stays inside it |
| (difficulty) | from `difficulty.level` (1-10, the app's estimate from the pacenotes): spec `Variants[].DifficultyLevel` (a variant's from its own file), the menu's `DifficultyLevel`; a new location's `DifficultyLevelData` is the mean of its stages' (fork extension, `MenuDifficulty.cs`); none in the IR: the template's |
| (road width) | from `difficulty.width_m` (the median width of the timed gates), to 0.1 m: spec `Variants[].RoadWidth` (a variant's from its own file), the menu's `AverageRoadWidness` ("Road Width"; fork extension, `MenuRoadWidth.cs`); none in the IR: the template's 4.5 m |
| (data layers) | always: two data layers of its own for the stage and for each variant (fork extension, acr-ref `DataLayers.cs`): spec `OwnLayers` (`DL_<Id>[_<name>]GameplayActors` with its `Drive`, whose gameplay cell and marshals' cells stage-build puts in it; `DL_<Id>[_<name>]RallyProps`), `DataLayers` (their `DT_DataLayers` rows `<Id>[_<name>]GameplayActors`, `<Id>[_<name>]RallyProps`) and each variant's `DataLayers` (its two rows). See [additive-plan.md](additive-plan.md) (a) and Variants below |
| (start location) | always from `coordinates.start_geo`: spec `Variants[].Start` {`Latitude`, `Longitude`} in degrees, a variant's from its own file, the menu's `StartLocation` (fork extension, `MenuInfo.cs`); none in the IR: the template's |
| `-SkySection` | a `config/sky.toml` section; default: the sun of the stage's own place, from `coordinates.start_geo` (spec `Sky`: a local summer afternoon; none in the IR: the host sky as shipped) |
| `-SkyTimeZone` | that sun's UTC offset in force there on its date (ACRMG passes the legal one); default: the longitude's hour |
| `-VisualStyle` | a `[textured.<style>]` of `config/visuals.toml` for the road look; default: `gravel_fine` (Loutraki's gravel road) for a gravel stage that is mostly `GravelFine`, the Greek stages' gravel, else by the surface (Tarmac: Monte Carlo's asphalt, Gravel: Hafren's gravel) |
| `-GroundOffset` | metres added to the computed placement height |
| `-ServicePark` | the service park beside the start of the road: `WalesServicePark`, `AlsaceServicePark`, `GreeceServicePark`, `MonteCarloServicePark`, `SwedenServicePark`, or `none`; default: the park of the road look's location (`tarmac_montecarlo` Monte Carlo, `tarmac_alsace*` Alsace, `tarmac_greece` / `gravel_fine` / `gravel_elatia` Greece, `gravel_hard` Wales, `snow_*` Sweden), else of the surface (Tarmac Monte Carlo, Gravel Wales, Snow Sweden) |
| `-Marshals` | prototype: Hafren's marshals at the start and the stop zone, moved to this road (spec `Marshals`; ACRMG passes it for a stage with `[rally] marshals`, 3 · Props); default: none |
| `-Crowd` | `autumn`, `summer` or `winter`: the game's animated and audible spectators (spec `Crowd`; ACRMG chooses by the stage's weather and snow); default: still spectator meshes |
| `-ReplayCameras` | the replay's TV cameras beside this road (spec `ReplayCameras`; ACRMG always passes it); default: Hafren's, left beside Hafren's road |
| `-NoMenuImages` | keep the template's track map / route map / height profile |

Stages of the same location share its row: give them the same location name (or `-LocationRow`). A row that is
already in the game's table (e.g. `Wales`) is not added again: the stage joins that location.

## 2. Build

```powershell
pwsh -File mods\additive\build.ps1 -Stages work\acr\specs-ir -Verify
```

For each spec with `IrDir`, `stage-build` runs with `--ir-producer 1` (fork extension: the rules for IRs from other
producers only, e.g. the road's codes taken under the centreline itself) and without the DR2-only options (no DR2
render ground, canopies or default sky), and adds what the IR carries: the vista ring when `render/vista.glb` exists, pacenotes when
`pacenotes.tokens` is non-empty, object collision when `objects` is set (drawn from the IR's object render meshes;
with a ground bake, each wall class with an `object_<class>_texture` in `[textured]` of `config/visuals.toml` gets
that game texture as a new MIC, box-mapped every `object_<class>_tile_m`; a template with `acr_render` {`mesh`,
`material`, `transform`} is drawn with that game static mesh instead, read from the game at build time, with its own UVs
and that game material, the transform placing it in the template's frame: see `acr-ref mesh-uv <mesh> --out f.obj`; with
`material` null each mesh section in its own material, e.g. trees: [stage-ir.md](stage-ir.md#objectstemplatesacr_render-fork-extension);
a template with `acr_facade` is drawn as a box with façades from the IR's own atlas:
[stage-ir.md](stage-ir.md#objectstemplatesacr_facade-fork-extension)), and the spec's own `Sky` as a `[stage]` section added to a copy of `config/sky.toml` when it has no `SkySection`.
With a spec `ServicePark` (fork extension), that vanilla park level is streamed in (an always-loaded streaming level of the stage's
persistent level, relocated to `/Game/<ContentRoot>/Stages/<Id>/<Id>ServicePark`) at the first place within 1 km of the
first gate whose pad keeps 50 m from the road, its target points (start, refuel, music) moved with it and the host's own
park hidden. The ground under the pad is levelled to the park's floor, blended back to the terrain over 40 m, in the
visible ground and in the physics collision alike, and drawn with `service_park_texture` of `[textured]` in
`config/visuals.toml` (gravel, every `service_park_tile_m`). What stood on the park level's own terrain is hidden with
it: its terrain tile, trees and grass, and the props below its floor (`acr-ref service-park-survey <legacy root> <park>...`
lists, per park, what is kept and what is hidden).
With a spec `ReplayCameras` (fork extension, `ReplayCameras.cs`, #2), the replay's TV cameras stand beside the stage's road.
The host's gameplay cell has 37 of them in one actor (`BC_ReplayCamerasActor_C`), each in use from its `StartSplineDist` (cm
along `CenterSpline`) to the next one's; left as they are they stand beside Hafren's road. Where they go is the IR's
`replay/cameras.json` ([stage-ir.md](stage-ir.md), "replay cameras"): ACRMG places them where they see the car. For an IR without
that file stage-build shares the road out in stretches of about 150 m, a camera to each, 6 m from the centre line (2 m from the
edge of a wide road), 2 m over the road and about 40 % into its stretch, as in the game's own stages, on the inside of a bend and
on alternate sides elsewhere; the place is then chosen by the ground alone (level with the road to 3 m, clear of every part of
the road), so trees, buildings and banks can stand between a camera and the car. Either way a camera follows the car and
zooms with it, the picture about 8 m wide at the car. A stage with more than 37 cameras gets more components; on one with fewer
those left over start after the end of the road.
With a spec `Marshals` (fork extension, prototype, `Marshals.cs`), Hafren's 14 marshals stand at the start and at the stop
zone. They are in two World Partition cells that only load near their place in Hafren, so stage-build saves a copy of each
(`<Id>/MarshalsStart`, `<Id>/MarshalsStop`), without its gantries, spectators and sounds, and streams it in always loaded.
Each marshal keeps its distance along the road to the marker it belongs to (car start, start trigger, stop trigger), its
side, and its distance to the road's edge (or to the centre line when it stands on the road), feet on the collision mesh,
upright (2 degrees of tilt at most). Beside the road it is at most 0.9 m from the edge, where ACRMapGenerator keeps the
ground level at the start when the stage has its `[roadside]`; where the ground is more than 0.15 m off the road's height
it stands nearer, on the road's rim at last (1.9 m from the centre at least). The one who starts the car walks 3 m into the road and back, at the height he is placed
at: he always stands 3 m from the centre line, whatever is there, at the road's height, and so stops in the middle of the road.
At the stop the group stands on the road (#233): the one who stops the car at the middle of it, as the start's stands at
its line, and the rest spread across it, their place on each side in Hafren compressed into the road (Hafren's stop is
an open place 30 to 45 m wide); one that would stand within 0.8 m of another stands further along the road instead. At the stop, where the ground is more than 1.2 m off the road's height a marshal stands nearer to the
road. The triggers of their animations keep their distance
too. Not checked: the IR's objects (a wall or a tree can be where one stands).

With `Crowd` (fork extension, `Crowd.cs`, #344), the placed spectators with `crowd` data in the IR become the game's
own animated crowd rather than still meshes. The builder copies the game's crowd manager and ambient sound actor from
Hafren's host cell, then writes a baked spawner and sound box for each nearby group. They turn toward the car, cheer and
react to crashes, have the game's crowd audio, use umbrellas in rain, and can hold phones, cameras, flags or smoke.
The `Crowd` season selects the character set and manager: autumn for most stages, summer for Greece, winter for snow.
The setting is install-only: changing it requires installing the stage again, not rebuilding its IR. Without it, the
spectator meshes and their clothing custom data are kept as ordinary objects.
The road is drawn with the material of the spec's `VisualStyle` when it names one (`--visuals-style`,
`[textured.<style>]` in `config/visuals.toml`; ACRMapGenerator writes the style of most of the road of the menu's kind:
tarmac `tarmac_montecarlo`, `tarmac_alsace`, `tarmac_alsace_dark`, `tarmac_greece`; gravel `gravel_hard`
(Hafren's), `gravel_fine` (Loutraki's, also for a gravel stage that is mostly GravelFine), `gravel_elatia`, and the dirt roads
`gravel_dirt`, `gravel_dirt_stony`, `gravel_dirt_dark`, `gravel_dirt_red`; snow
`snow_vargasen`), else of the spec's `Location.Surface` (`[textured.<surface>]`): Tarmac uses Monte Carlo's asphalt
(`MI_SisteronAsphalt1`: cracks, tyre marks) with UVs in the layout of Sisteron's road meshes; a surface without such
a section keeps
Hafren's gravel road. A Stage IR whose `surface_segments` carry a `style` (ACRMapGenerator: the look chosen per surface
stretch) has each stretch drawn in its own (`RoadLooks.cs`); `VisualStyle` and `VisualStyles` are then for the stretches
without one. Where most of the gravel is in one of Greece's looks, the wheels throw up Greece's light dust and leave its marks instead
of Wales' (`WheelEffects.cs`: the look's `wheel_particles`, `skid_material` and `skid_gravel_row`), on the whole stage.

A dirt road (`RoadSoil.cs`) is a style with `soil_texture_1` to `_3`: the game has no road of soil, so stage-build writes a copy
of Elatia's road material (`[dr2_textures] soil_mic_template`, taken from the installed game by `mods/additive/build.ps1`) as
`MI_road_<style>` with those three of the game's textures in its layers, each with its `_L` and `_N`, and the style's other
`soil_<parameter>` values. The worn edge is a child of it, as of any road look. Where a texture is missing in the game, the
build warns and the look is drawn with Elatia's road. `report.json` `road_soil` lists what was written; `stage-check` reads the
material back. ACRMapGenerator gives a gravel ditch beside a dirt road codes of its own (`DitchDirt`, `DitchDirtStony`,
`DitchDirtDark`, `DitchDirtRed`, physics `PM_SurfaceGravelHard`): `[textured] ground_look_<code>` draws each in the soil of its
road's loose middle and sides (`ground_dirt*_texture`, the look's `soil_texture_2`), not in Wales' grey gravel, and
`[textured.ditch_dirt*]` wears its outer edge into the bank in the same soil.

When the IR has `render/ground_bake/manifest.json`, the ground (the collision mesh minus the road)
gets those colour tiles (`--visuals-ground-bake`), as new Texture2D / MIC packages in the stage container.
Fork extension: a spec with `NativeGround` (`gen-ir-spec.ps1 -NativeGround on`, or `"key=value;..."` with keys of
`config/native-ground.toml`) draws the ground in the game's own tiling textures instead (`--visuals-native-ground`,
`tools/acr-ref/NativeGround.cs`): each terrain triangle a class by its surface code (the verge), its slope (dirt, rock)
or the default (grass), each class's textures mixed in seeded patches, box-projected UVs every `tile_<class>_m` metres
(none stretched on banks; `stage-check` checks it); no aerial imagery is used. Only the look changes: heights,
triangles and surface codes stay the IR's.
With `land_cover` on (`-NativeGround "land_cover=1"`, off by default) and a map in the IR (`render/land_cover`,
docs/stage-ir.md), what would be the default class takes the map's: fields, meadows, forest floor and so on, each in its
own textures, parted along smooth lines cut through the triangles (`NativeGround.Cover.cs`) and mixed over them (Mixed ground, below). Slopes win over the map, and so do
the codes with a class or look of their own. The verge and earth ditches are not among them beside a road with a worn edge (`road_edge_open_codes` in
`config/visuals.toml`): there they are ground like the rest and take the map's class, so the producer leaves the map's cells along the road empty.
The worn edge follows the class beside it. The build's report lists the map and its classes under `native_ground.land_cover`; without a
map in the IR the build warns and draws the default. The textures, and turning it on or off, need only a new install; a new map, a new IR.
Fork extension: an IR stage has no edge posts (the white posts every `[textured] posts_spacing_m` m on both gate
edges, a check of the road's width from the first tests) unless its spec has `EdgePosts` true (`gen-ir-spec.ps1
-EdgePosts`; `--visuals-edge-posts 0` otherwise). They stand at the gate edges, not where the real road has posts.
DR2 stages keep them.

**Mixed ground** (fork extension, `ground_blend = true` in `config/native-ground.toml`, on by default;
`tools/acr-ref/NativeGround.Blend.cs`). The default class, the land cover's and the banks' dirt are not drawn a section each,
parted by lines, but mixed into each other in copies of the game's service park ground (`MI_WalesTerrainServicePark`,
`[dr2_textures] ground_mic_template` in `config/visuals.toml`; `DropIn.GroundMic.cs`). That material lays up to four textures
over each other by the vertex colour, breaks their borders up by the textures' heights and by noise, and hides the
repeat of three of them.

- R is the default's first texture, at 255 everywhere; G, B and A are three more. Each texture keeps its channel on the whole
  stage, and its share is 0 where a section has another one in that channel, so no border between sections shows. Where
  two textures of one channel would meet, the default ground is left between them as a margin.
- The shares fall over `blend_border_m` at the map's borders and over `blend_slope_deg` at the banks. A class's second texture
  comes in patches of about `patch_m`, the default ground in patches of about `blend_patch_m` through the other classes, the less the
  further their colours are apart (none in straw, twice as bright as the grass: they were dark blots).
- `ground_mic_mix` in `config/visuals.toml` turns the shares into vertex values. The shader mixes between 0.42 and 0.75 only, so the numbers
  belong to the noise and height contrast beside them (`ground_mic_set_values`). Of 9 m at a border about 6 are seen mixed.
- `[ground_look.<texture>]` has the repeat, tint, saturation, specular and normal strength the game's own stages draw each
  texture with. The worn edge of the road is given the same (`GradeEdge`).
- Not mixed, and drawn as before: the steepest class and banks over `blend_steepest_deg` (the material lays its textures from above and would stretch them),
  classes with codes or a game material, linings.
- No triangle is moved, added or left out, and no surface code changes. `ground_blend = false` gives the ground as it was before.
- It costs: the material has about 2.4 times the instructions of the plain one (1388 and 583) and three times the texture reads.

The template is extracted as the relief's is (below), at install.

**Relief** (fork extension, `relief = true` in `config/native-ground.toml`, on by default;
`tools/acr-ref/NativeGround.Relief.cs`). Each of those game textures has two siblings: `_L` (occlusion, roughness,
metal) and `_N` (normal map). The game's own ground materials take all three, so the native ground does too, and
grass, stones and rock catch the light instead of looking painted flat.

A new material can't be authored here: each one is a copy of a game material (a MIC, MaterialInstanceConstant) with
its textures swapped. That copied material is the **relief template**: `[dr2_textures] relief_mic_template` in
`config/visuals.toml`, Alsace's `MI_DampMoldyConcreteUgfldhalw`. It was chosen because its parent sets
`Simple_Metallic` to 0. The terrain textures' `_L` hold 80-160 in the metal channel, and `mic_template` (Sisteron's
concrete, used for every other copied material) has no such switch, so with it the ground would look half metal.
The game's own ground materials switch the metal off the same way.

The template must be in the stage's legacy folder before stage-build. `mods\stage\build.ps1 -ExtractOnly` and the
launcher extract it with the other host files. A work folder made before the relief lacks it, so
`scripts\native-ground-lib.ps1` `Confirm-ReliefTemplate` extracts it once at install, reading the path from
`visuals.toml`. `mods\stage\build.ps1` and `tools/launcher/Pipeline.cs` still hold their own copy of the path
(upstream files): change all three if the template changes.

Then the usual overlay, relocate, menu images and registry. `-Verify` re-reads everything with CUE4Parse (`work\acr\additive\check\verify.txt`).

Output: `work\acr\additive\dist\<prefix>_s_<id>_P.*` per stage and `<prefix>_registry_P.*`.
`-Prefix` overrides `$env:ACRXS_PREFIX` (default `zz_acrxs`).

### Variants

Fork extension. A Stage IR can list other ways to drive the stage (`variants` in `stage.json`, a `variants/<name>/stage.json` each).
`gen-ir-spec.ps1` writes a spec variant for each after the full stage's (`Ir` is its name, `<Id>_<name>` its row), and they all end up
in one level under one track:

- **What is driven** is each variant's own. Each drive (the full stage and each variant) has two data layers of its own, as each of
  the game's variants has: spec `OwnLayers` `DL_<Id>[_<name>]GameplayActors` (with its `Drive`: `full` or the variant's name) and
  `DL_<Id>[_<name>]RallyProps` (empty for now), and its row in `DT_TracksVariants` names those two (`DataLayers`). Its gameplay cell, for its splines,
  sectors, triggers, respawn walls and gantries, is one of Hafren's cells under that cell's name, in its GameplayActors layer
  alone: first Hafren's four that are not spatially loaded, then cells of Hafren's grid, taken off it as the marshals' are
  (`tools/acr-ref/Variants.cs`). stage-build's report has each one's cell and layer (`variant_layout`). With `ReplayCameras`, its replay cameras are there too,
  from its own `variants/<name>/replay/cameras.json` (without the file: placed by the ground alone, along its road). Its pacenotes are a table of its own, `DT_Pacenote_<name>`.
- **What is seen** is shared, in a level that is always loaded (`StageVisuals`, held by the actor `AcrMgStage`): the road, the ground and the
  objects. Without variants it all stays in the gameplay cell, as before.
- **Its own objects** (`drive_objects` in each drive's `stage.json`, the full stage's in the main one: its own rally day items from
  ACRMapGenerator, the signs, points, vehicles, course items and chicanes placed for that drive) go into its gameplay cell beside its gantries, so they are
  seen only when it is driven. A `knock_over` one is the game's loose prop the car knocks over, with the ground under it, placed as the
  shared ones are (`docs/stage-ir.md`, `objects.templates.*.knock_over`). Any other (solid: a canopy tent, a parked ambulance) is placed
  by reference as the shared ones and the gantries are, and its collider shapes (the shared objects' rules, `config/object-collision.toml`)
  go into the BakedData, which every drive shares, under that drive's own GameplayActors layer in its stride map
  (`DataLayerToSimpleCollisionDataIndices`): a layer's colliders are there only while that layer is loaded, as the game's own rally
  props' are, so the tent is solid in its own drive and nowhere else (`tools/acr-ref/Variants.Colliders.cs`). Only one that was placed
  gets its colliders; a cone shape is left out with a note. Checked in game: a drive's own ambulance is solid in that drive, and
  another drive's ambulance at the roadside is not there at all (no invisible wall). `[drive_objects] colliders = false` in
  `config/object-collision.toml` places them drawn only (decor, no collider); stage-check then notes it.
  One that cannot be placed is left out, never drawn in the shared level, and the cell's `drive_objects.not_placed` in the report says
  why. The shared objects' refusals hold for them too: a mirroring
  `acr_render.transform` stops the build, and one whose game mesh reaches into the road corridor (at the LOD read or at LOD0, which
  the game draws) or is over `max_game_mesh_triangles` is left out. Where a shared one would then be copied into the shared mesh or
  drawn as its collider shapes, a drive's is not drawn at all. The cell's `drive_objects` has how many were listed and placed (`solid`:
  of them by reference, `by_reference`: their components); the report's `baked.drive_objects` each drive's colliders and stride.
  `stage-check` reads them back from each drive's cell, and checks that no cell holds another drive's and `StageVisuals` none, and
  that each drive's colliders are under its layer's key alone and under no other key (`None` is every drive's); a drive
  that lists some and has none placed fails (knock-over and solid counted together), one with some left out has a note for each.
  Built without objects (no `--objects`, or
  `[objects] enabled = 0`), the cell's `drive_objects.off` says so and `stage-check` notes it instead of failing.
- **Hafren's other cells** go to one of Hafren's own layers (reverse RallyProps), which no row loads.
- **The menu** has a route map, an elevation profile, sectors and surfaces per variant.

- **Marshals** (`-Marshals`) stand at each drive's own start and finish. Hafren's two groups are moved to each drive's road, and each
  group is saved as one of Hafren's cells, none of which the stage loads. Hafren's cells are loaded by distance to their square of its
  grid, which a longer stage lies mostly outside of, so the cell is taken off it: it goes to the grid's top level, not spatially
  loaded, with the drive's GameplayActors layer alone, as the gameplay cells are. The report has each group's cell (`marshals.drives`).

The service park stays at the full stage's start. stage-build checks every variant as it checks the
full stage; `-Verify` follows each menu row to its data layer, its cell and its pacenotes, and its marshals' cells, which no other drive loads. Write the spec again
when the IR's variants change: the registry refuses one that does not match.

## 3. Install

```powershell
pwsh -File scripts\install-ir-stages.ps1             # build the registry on what is installed, then link into ~mods
pwsh -File scripts\install-ir-stages.ps1 -DryRun     # same, into work\acr\install\dry-run-mods
pwsh -File scripts\install-ir-stages.ps1 -Check      # is the install still current?
pwsh -File scripts\install-ir-stages.ps1 -Uninstall  # remove <prefix>_* from ~mods
```

The game must be closed. Install rebuilds the registry on top of the menu tables of every other installed stage mod
(docs/other-mods.md), names it `<prefix>_registry_<n>_P` above all of them, verifies that their rows are unchanged
and only ours were added, and only then touches `~mods`. It writes `work\acr\install\state.json`.

**Re-run the install** after installing, updating or removing another stage mod, or after a game update. `-Check`
says when (exit code 3 = out of date).

Play offline: these are added stages, not part of online play or leaderboards.

## Files

| path | what |
|---|---|
| `scripts/gen-ir-spec.ps1` | spec from an IR |
| `mods/additive/build.ps1` | stage containers and registry (`IrDir` specs, `-Prefix`, `-RegistryBase`, `-RegistryPriority`, `-VerifyBase`) |
| `scripts/install-ir-stages.ps1` | stacked install / check / uninstall |
| `work/acr/specs-ir/` | generated specs |
| `work/acr/install/` | base tables, base view and state of the last install |
