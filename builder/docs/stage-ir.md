# Stage IR (intermediate representation), schema version 2

The stage IR is the hand-off between the DR2 side (extraction) and the ACR side (mod building). One directory per
stage, produced end-to-end from a DR2 install by:

```powershell
pwsh -NoProfile -File scripts\bootstrap.ps1     # once: third_party/ at pinned commits
pwsh -NoProfile -File scripts\build.ps1
tools\dr2-extract\bin\Release\net10.0\dr2-extract.exe stage-ir new_zealand_rally_01_route_5 --render
tools\dr2-extract\bin\Release\net10.0\dr2-extract.exe stage-ir --all            # every stage, no render meshes
```

Options:
- `--render`: also export render meshes (terrain tiers and object prototypes).
- `--all`: build every stage in the install, then write `work/ir/report.md` (see below).
  - `--filter <regex>` limits it to matching location archives (default `_rally_`).
  - A stage that fails is reported, and the batch continues.
- `--corridor <m>`: crop radius around the route, default 250. Applies to ground and objects.
- `--out <dir>`: output root, default `work/ir`.
- `--dr2 <install>`: default `%DR2_DIR%`, else `C:\Games\DiRT Rally 2.0`.
- `--cache <dir>`: extracted DR2 files, default `work/dr2/cache`.
- `--surface-map <toml>`: default `config/surface-map.toml`.

All output is generated from game data and lives under the gitignored `work/`.

`dr2-extract catalog` lists every valid stage id (156 rally stages); see docs/dr2-formats.md.

Version 2 (changes from v1):
- adds `objects`, `respawn`, normalized `pacenotes.tokens` (raw calls move to `pacenotes.raw`), and
  `validation.route_map_fit` / `validation.object_shapes_vs_render`;
- states the handedness as verified.

## Layout

```
work/ir/<stage_id>/
  stage.json                     everything except geometry
  collision.glb                  physics ground, one primitive per DR2 surface code
  objects_collision.glb          object collision primitives (trees, fences, posts, rocks, ...), one primitive per ACR wall material
  render/terrain.glb             full-detail terrain        (only with --render)
  render/terrain_decals.glb      road decals over it
  render/terrain_low.glb         low-LOD terrain of the same area (alternative to terrain.glb, not an addition)
  render/vista.glb               distant scenery ring, not cropped
  render/objects.glb             one render prototype per object template, in template space
  render/<name>.materials.json   shader + texture names for each glTF material in <name>.glb
work/ir/report.md                per-stage summary of the last `stage-ir --all`
```

`<stage_id>` is `<location>_route_<n>`, where `<location>` is the DR2 location folder (`new_zealand_rally_01`)
and `n` is the route index 0-5.

## Coordinate convention

- **Frame:** DR2 native world coordinates, copied unchanged from the game files. Metres, **+Y up**.
- **Handedness:** **right-handed** (the glTF convention), verified three independent ways (details in docs/dr2-formats.md):
  1. **Route maps.** The gate polyline matches the stage-select route map by a plain rotation, not a mirror image,
     on 154 of 156 stages. The other two fit badly either way.
  2. **Pacenotes.** Calls transcribed by players as "left" are followed by a turn towards `cross(+Y, f)` in 197 of
     201 sharp corners; calls heard as "right" turn towards `cross(f, +Y)` in 233 of 246.
  3. **Gates.** Each gate's `right` point lies at `normalize(cross(f, +Y))` for travel direction `f`.
- All files share one frame: `progress_track.xml` gates, triggers, the physics ground, object instances and the
  render meshes. On the reference stage:
  - physics ground height at all 446 gate crossings matches the gate Y within 4.4 cm;
  - object origins sit a median 0.2 m from the ground.
- **glTF files are in the same frame.** No axis swap, no scale and no re-centering. Coordinates are large (about
  -5000..-2900 in X for NZ), so apply an offset on the ACR side if float precision matters. Triangle winding is
  counter-clockwise from the front, as glTF expects.
- Arrays `[x, y, z]` in stage.json are rounded to 1 mm, and direction vectors to 1e-5.
- **Transforms** (objects) are `{ position, rotation, scale, matrix }`:
  - `rotation` is a unit quaternion `[x, y, z, w]` in the same frame.
  - `scale` is `null` when it is 1.
  - `matrix` is `null` unless the transform could not be decomposed. It is then the raw 16 floats, row-major,
    applied to row vectors (`p' = p * M`, translation in the last row; this is the System.Numerics convention).
  - Composition: `world(shape) = shape.transform * instance.transform`.

## stage.json

Snake_case keys; `null` where a value is unavailable. Top level:

| key | type | meaning |
|---|---|---|
| `schema`, `version` | string, int | `"acrxs/stage-ir"`, `2` |
| `id` | string | stage id, e.g. `new_zealand_rally_01_route_5` |
| `name` | string | English stage name (`language_eng.lng` key `lng_<location>_route_<n>`) |
| `location` | object | `id` (location folder), `country` (archive prefix), `name` (e.g. "Hawkes Bay, New Zealand"), `archive`, `route_index` |
| `length_m` | number | competitive length: `distance(finish gate) - distance(start gate)` |
| `total_distance_m` | number | `progress_track` total, which includes run-up and run-out |
| `track_type`, `direction` | string | as stored (`point_to_point`, `forwards`; every DR2 rally route says `forwards`, reverse stages are separate routes) |
| `coordinates` | object | the convention above, stated in the file |
| `centreline` | `[[x,y,z]]` | route polyline = gate crossing points in driving order, about 10-15 m apart, from the run-up before the start through the run-out after the finish |
| `gates` | array | see below |
| `timing` | array | start, splits and finish, see below |
| `pacenotes` | object/null | see below |
| `triggers` | array | box triggers along the route, see below |
| `respawn` | object | see below |
| `collision` | object | physics ground, see below |
| `surfaces` | array | see below |
| `objects` | object/null | object placements and collision, see below (`null` if the route has no objects.ens) |
| `render` | array | terrain render mesh files (empty without `--render`) |
| `validation` | object | self-checks, see below |
| `sources` | object | archive path -> DR2 archive it was read from, after patch layering |

### gates[]

`{ id, distance, crossing, left, right, width }`. `distance` is metres along the route from the progress-track
origin (gate 0 is at about 5 m). `crossing` is the centreline point. `left` and `right` are the road-edge points
across the gate (the drivable width as authored, not the collision extent). `width = |right - left|`.

### timing[]

One entry per DR2 split, in route order:
`{ type, split_id, gate, distance, distance_from_start, position, forward, left, right }`.

- `type` is one of:
  - `start`: the start line; place the car here facing `forward`.
  - `time`: an intermediate split.
  - `shake_finish`: the end of the shakedown (practice) section.
  - `finish`: the finish line.
- `position` is the gate crossing point and `forward` the unit direction of travel there (central difference of the
  neighbouring crossings). `left`/`right` give the line's extent.
- `distance_from_start` is `distance - start.distance`.

### pacenotes

```json
{ "source": "<archive path>", "distance_origin": "start_line", "distance_reference": "...",
  "start_gate_distance": 40.52, "shakedown_cutoff_m": 1127, "finish_call_distance_m": 1230,
  "tokens": [
    { "call": 2, "subcall": 1, "distance_m": 160, "delay_ms": 2700, "kind": "corner", "direction": "right",
      "severity": "2", "angle": 60, "modifiers": ["dont_cut"], "link_code": 12,
      "gate_distance": 200.52, "position": [-4823.16, 584.831, -2106.28] },
    { "call": 4, "subcall": 1, "distance_m": 370, "delay_ms": 1500, "kind": "distance", "distance_call_m": 30,
      "modifiers": [], "gate_distance": 410.52, "position": [..] } ],
  "raw": [ { "distance": 160, "name": null, "audio": "cd_nz_01_med_rvs_063",
             "subcalls": [ { "type": 1, "delay_ms": 0, "angle": 25, "modifier_a": 0, "modifier_b": 0,
                             "can_concat_mod_a": true, "can_concat_mod_b": true, "distance_link": 13 } ] } ] }
```

Each DR2 call is one recorded phrase (`raw[].audio`, a sound in the location's codriver soundbank; the `.bnk` files
are not exported) with up to 3 subcalls. `tokens` has one entry per non-empty subcall, in order. Field semantics and
the evidence for each are in docs/dr2-formats.md ("Codriver calls"). In short:

- `distance_m`: metres along the route **from the start line**. This is verified across 153 stages. The note is
  read when the car passes this point; the corner it describes typically lies 50-150 m further on.
  - `gate_distance` is the same point on the `gates[].distance` scale (`start_gate_distance + distance_m`).
  - `position` is the centreline point there.
- `delay_ms`: the raw subcall delay within the phrase. Its exact meaning is unverified.
- `kind` is one of:
  - `corner`: has `direction` (`left`/`right`), `severity` and the raw `angle`. `severity` is DR2's corner scale:
    `"6"` (fastest) through `"1"`, then `"square"` and `"hairpin"`.
  - `distance`: has `distance_call_m`, the spoken distance (e.g. "30"). It is `null` with a `link_code` when the
    code is not in the verified table.
  - `finish`.
  - `unknown`: has the raw `type` (types 5, 7, 8 and 9: 1,432 of 18,424 tokens across all stages).
- `modifiers`: `"dont_cut"` (modifierA 3) or raw `"modifier_a_<n>"` / `"modifier_b_<n>"`.
- `then_distance_m`: present when a non-distance subcall links to a distance ("... 100").
- `link_code`: the raw distanceLink otherwise (e.g. 12/13 on corners, believed to encode "into"/"long"-type links;
  not verified).
- `raw` is the unmodified DR2 data (schema v1's `calls`).

Mapping to ACR pacenote tokens is left to the ACR side.

### triggers[]

`{ type, name, position, forward, size_whl }` for box-shaped triggers in `triggers_game_object.xml`, converted
from DR2's inverse transforms to world space. `size_whl` is width/height/length in metres along the box's local
X/Y/Z, and `forward` is its local +Z. Useful types:
- `VehicleBox` `EndSequenceTriggerBox*`: where the car is stopped after the finish.
- `CattleGridTrigger`: a cattle grid.
- `fe_hazard_approach_*` / `fe_hazard_cleared_*`: hazard-warning boxes.

Point-like triggers without a box are omitted.

### respawn

```json
{ "method": "gates", "notes": "...", "median_gate_spacing_m": 11,
  "resetlines": { "source": "resetlines.cqtc", "bytes": 210657, "header_word": 3,
                  "chunks": [ { "tag": "REST", "offset": 148, "size": 22630 }, { "tag": "CRES", ... }, { "tag": "SCRS", ... } ],
                  "rest_bounds": { "min": [..], "max": [..] } } }
```

If the file cannot be read, `resetlines` is `{ "error": "..." }` (only `scotland_rally_04_route_2`, whose entry
uses a compression method the NeFS reader does not support).

DR2's own reset data (`route_N/resetlines.cqtc`) is only decoded down to its chunk table. Use the gates as respawn
points:
- position: `crossing`, which is on the road (the ground there is within a few cm, see validation);
- heading: `crossing[i+1] - crossing[i-1]`;
- usable width: `left`..`right`.

Gates are about 11 m apart.

### collision (physics ground)

```json
{ "file": "collision.glb", "source": ".../route_5/track.jpk", "corridor_m": 250, "triangles": 1006007,
  "bounds": { "min": [..], "max": [..] },
  "meshes": [ { "mesh": "collision", "gltf_material": "GD0+", "dr2_surface": "GD0+",
                "acr_physical_material": "PM_SurfaceGravelHard",
                "acr_asset_path": "/Game/Data/Gameplay/PhysicalMaterials/PM_SurfaceGravelHard", "triangles": 316041 } ],
  "flags": { "0": 974, "7": 963177 } }
```

- `collision.glb` holds a single node and mesh named `collision`, with one primitive per DR2 surface code. The glTF
  material name is the code (`meshes[].gltf_material`). The geometry is positions only, with no normals or UVs.
- The source is the DR2 physics ground: road, verges and terrain as one continuous surface. Triangles whose centroid
  lies within `corridor_m` (XZ distance) of the centreline are kept.
- Object collision (trees, fences, ...) is separate, in `objects`.
- `flags` is a histogram of the 3-bit per-triangle flag field in DR2's ground format. Its meaning is unknown, and it
  is kept for future use.

### surfaces[]

`{ code, acr_physical_material, triangles, dr2 }` for every surface code in the collision mesh. `dr2` holds the
resolved DR2 definition: `base_chain`, `friction`, `mechanics`, `audio`, `particle`, `mud`. The mapping comes from
`[surfaces]` in `config/surface-map.toml`, and `stage-ir` **fails** (exit code 1, no stage.json written) if any code
in the corridor is unmapped.

### objects

Everything DR2 places along the route: trees, bushes, fences, posts, signs, rocks, buildings, barriers, parked cars
and so on. The source is `route_N/objects.ens`, with templates from `route_N/route_objecttypes.pssg`. Instances whose
origin lies within `corridor_m` of the centreline are kept.

```json
{ "sources": { "instances": ".../route_5/objects.ens", "templates": [".../route_5/route_objecttypes.pssg"],
               "shape_classes": "tracks/generic/physparams.xml" },
  "corridor_m": 250, "instances_total": 23025, "instances_in_corridor": 10609, "cloth_instances_skipped": 131,
  "unknown_shape_kinds": [],
  "collision": { "file": "objects_collision.glb", "triangles": 554192,
                 "meshes": [ { "gltf_material": "PM_WallWoodTreeTrunks", "acr_physical_material": "PM_WallWoodTreeTrunks",
                               "acr_asset_path": "/Game/Data/Gameplay/PhysicalMaterials/PM_WallWoodTreeTrunks", "primitives": 2491 } ],
                 "mesh_shapes": [ { "instance": "...", "template": "core_padd_tarp_01_driveable", "file": "xxx.vcqtc",
                                    "acr_wall": "PM_WallPlasticBarrier", "transform": {..} } ] },
  "render": { "file": "render/objects.glb", "materials": "render/objects.materials.json", "prototypes": 99,
              "triangles": 212368, "missing_renderables": [], "bounds": { "<template>": { "min": [..], "max": [..] } } },
  "wall_classes": [ { "shape_class": "sSolidTreeLeafy", "dr2_material": "TREL", "dr2_core_material": null,
                      "acr_wall": ["PM_WallWoodTreeTrunks"], "templates": 7 } ],
  "templates": { "pohutukawa_01_a": {
      "source": ".../route_objecttypes.pssg", "renderables": ["trees.pssg#default"],
      "inactive_subentities": 0, "constraints": 0,
      "bodies": [ { "sub_entity": "...", "static": true, "renderable": "trees.pssg#default",
                    "shapes": [ { "id": "pohutukawa_01_a_col_shape", "kind": "cylinder",
                                  "dimensions": { "height": 2.501893, "radius": 0.2190365, "shell": 0.02 },
                                  "transform": { "position": [0.076, 0.953, 0.033], "rotation": [..], "scale": null, "matrix": null },
                                  "shape_class": "sSolidTreeLeafy", "dr2_material": "TREL",
                                  "acr_wall": "PM_WallWoodTreeTrunks", "breaks_on_impulse": null, "mesh_file": null } ] } ] } },
  "instances": [ { "id": "...", "template": "pohutukawa_01_a", "kind": "basic", "tag": null, "transform": {..} } ] }
```

- **instances[]**: one placed object each. `template` keys into `templates`. `transform` is the instance's world
  transform; the origin is at the object's base, on the ground.
- **Per-instance appearance** (fork extension): `custom_data`, when present, is an array of unsigned 32-bit values
  stored bit-for-bit in the game's HISM custom-data stream. These are not floats to be numerically converted: the game's
  material reads their bit patterns. Spectator clothing uses three values to select animation frame, shirt colour,
  trouser colour and skin; without them the game's crowd material renders the clothes black.
- **Living spectators** (fork extension): a spectator instance may also carry
  `"crowd": { "who": 7, "clothes": 3, "skin": 1, "holds": "phone" }`.
  `who` selects a character in the chosen season (0–7 autumn, 0–5 summer or winter), `clothes` is 0–11,
  `skin` is 0–3, and optional `holds` is one of `phone`, `camera`, `flag`, `flag_long_pole` or `smoke`.
  The builder removes these instances from the still-mesh list and creates the game's animated crowd spawners and
  ambient crowd audio when the install spec has `Crowd`. Without that spec, the ordinary static meshes remain.
- **templates**: only the templates used in the corridor are listed. Each has one entry per rigid body in the
  object's **initial (undamaged) state**. DR2 swaps in broken pieces on impact; `inactive_subentities` counts those
  omitted pieces.
  - `static: true` means infinite mass (trees, rocks, buildings).
  - `static: false` means a movable or breakable body (fence rails, signs, cones), often anchored to the world by
    `constraints`.
- **shapes[]**: a collision primitive in template space; `world = shape.transform * instance.transform`. Per `kind`:
  - `box`: `dimensions.width/height/length` are full extents along local x/y/z, centred.
  - `cylinder`: `radius`, `height`, axis = local y, centred.
  - `cone`: `baseRadius`, `fullHeight`, axis = local +y pointing at the apex; the origin is the cone's centroid,
    i.e. the base is `fullHeight/4` below it. Tree canopies are inverted cones (local y points down).
  - `sphere`: `radius`, centred.
  - `vcquadtree`: a triangle mesh in DR2's ground format (`mesh_file`, e.g. drivable tarps and podiums). It is
    listed under `collision.mesh_shapes` and not tessellated.
  - `shell` is a DR2 collision margin (0.02 m).
- **shape fields**:
  - `shape_class`: the physparams.xml class.
  - `dr2_material`: that class's 4-char object material.
  - `acr_wall`: the ACR material, from `[walls]` / `[wall_templates]` in `config/surface-map.toml`; `"none"` means
    not collidable (DR2 spawn markers).
  - `breaks_on_impulse`: the physparams impulse class (`bLightest` < `bLight` < `bMedium` < `bHeavy`) at which DR2
    breaks the object into its damage state.
- **collision**: `objects_collision.glb` holds every non-`none` primitive of every instance, tessellated in world
  space (8 segments), with one glTF primitive per ACR wall material (the glTF material name).
- **render** (only with `--render`): `render/objects.glb` has one node + mesh per template, named by template id,
  in template space (LOD0). Instance it with `instances[].transform`. The glTF materials work like the terrain's,
  with shader and textures listed in `render/objects.materials.json`.
- **Fails loudly:** `stage-ir` fails if a shape class used in the corridor is unmapped, or an instance references a
  missing template.
- **Not included:**
  - cloth (power-line cables, tape between poles), only counted;
  - `trees.bin` / `ornaments.bin` / `crowd_*.bin` (render-only instance lists, e.g. distant trees, small props,
    spectators), not decoded.

### render[]

`{ file, kind, materials, source, nodes, corridor_m, triangles, winding_matches_normals, bounds }`.

- `kind` is one of `terrain_detail`, `terrain_decals`, `terrain_low_lod` or `vista`.
- The glb files have one node and mesh per DR2 render tile, with transforms baked into the vertices. Vertex
  attributes are POSITION, NORMAL, COLOR_0 and TEXCOORD_0/1.
  - On terrain, COLOR_0 is DR2's per-vertex colour stream. It holds the indices of the triangle's three detail
    layers, not blend weights (docs/dr2-formats.md §5.1).
  - TEXCOORD_0/1 are the first two UV sets.
- glTF materials are placeholders named after the DR2 shader instance. `<name>.materials.json` lists per material
  the `shader_group` (`terrain_array.fx`, `decal_ao.fx`, ...) and `textures[]` as `{parameter, texture}`, e.g.
  `TColourMap = #nz_01_a_01_d.tga`. Textures are not embedded. `pssg-to-gltf --textures` can dump them as DDS.

### ground_bake (`--bake-ground`)

`stage-ir <stage> --bake-ground` bakes DR2's terrain shading (docs/dr2-formats.md §5.1) into top-down colour tiles
under `render/ground_bake/`, for a single opaque base-colour material. stage.json gets a `ground_bake` summary.
With `--bake-only`, it bakes only the tiles and leaves the rest of the IR untouched. It works on any stage whose
`tracksplit.pssg` uses `terrain_array.fx`.

Options:
- `--bake-high-res` (default 0.05 m/px) and `--bake-low-res` (0.5).
- `--bake-high-corridor` (200 m from the route centreline). The low tier covers the full render corridor.
- `--bake-tile` (2048 px).
- `--bake-budget-mb` (150). If the high tier would push the BC1 total over this, its resolution is coarsened in
  4% steps until it fits.
- `--bake-exclude-road`: replace the road layers with the most-used off-road layer, so the road can carry its own
  material.
- `--bake-no-decals`.
- `--bake-uv A|B|C|D`: layer-UV experiments; A is the decoded one.
- `--bake-probe [size | x,z,size]`: write a 5 cm/px test PNG at the start (or at x,z) and stop.

Output:
- `<tier>_<i>_<j>.dds`: BC1, sRGB colour, full mip chain, `tile_px`².
- `<tier>_<i>_<j>.png`: a 256 px preview of the tile.
- `<tier>_<i>_<j>_road.png`: 8-bit, ¼ resolution. The share of road layers (detected per stage: layers with more
  than 60% of their area inside the gate road band) in each pixel's blend. Use it to separate or mask the road.
- `overview.png`: the low tier as a mosaic.
- `overview_dr2_lowlod.png`: DR2's own pre-baked low-LOD terrain (`LOW_*`) over the same area, for comparison.
- `closeup_start.png`: about 80 m of the high tier around the start gate.
- `manifest.json` (schema `ground_bake/1`): the formula, the detected road layers, the tiers, the total
  `dds_bytes`, triangle-assignment statistics, and `tiles[]`.

Each `tiles[]` entry is `{name, tier, dds, preview, road_mask, px, m_per_px, size_m, bounds, assign_bounds}`, with
bounds as `{min_x, min_z, max_x, max_z}` in IR coordinates.

**Using the tiles.**
1. Assign each terrain triangle to the high tile whose `assign_bounds` contains its centroid; if none does, to the
   low tile whose `assign_bounds` contains it. The `assign_bounds` of tiles in the same tier do not overlap.
2. Inside a tile, `u = (x - bounds.min_x) / size_m` and `v = (z - bounds.min_z) / size_m`. v = 0 is the first row
   of the DDS, which is image top.
3. `bounds` is `assign_bounds` plus a margin (the p99.9 triangle reach), so the triangles of a tile stay inside its
   texture. The manifest's `triangles.fully_inside_tile` counts how many do.

On the reference stage, the bake gives 45 high tiles (14.4 cm/px; 5 cm would need about 1 GB) and 6 low tiles
(50 cm/px), 143 MB of DDS in total. 1,302,285 of 1,302,308 corridor triangles lie fully inside their tile, none is
unassigned, and the bake takes about 1.5 min.

### validation

- `ground_height_at_gates`: `{checked, missing, max_abs_dy_m, mean_abs_dy_m}`, i.e. physics ground height under each
  gate crossing vs the crossing's Y. It is a frame/extraction sanity check; stage-ir prints a warning when a gate has
  no ground or `|dy| > 2 m`.
- `collision_ccw_from_above`: fraction of collision triangles that are counter-clockwise seen from +Y (0.97 for
  the reference stage; the rest are steep banks and the like).
- `route_map_fit`: the handedness check against the stage-select route map,
  `frontend/streamed_textures/splines/<stage>_sa.tpk`. Fields:
  - `right_handed`;
  - `unmirrored_cost_px` / `mirrored_cost_px`: mean distance in map pixels from the fitted polyline to the drawn
    route;
  - the best rotation for each.
- `object_shapes_vs_render`:
  - `origin_vs_ground`: |instance Y - ground height| over up to 2000 instances.
  - `bounds_vs_render` (with `--render`): median overlap (IoU) of each template's collision bounds with its render
    bounds, under the chosen primitive conventions and the alternatives.

## IRs from other producers (no DR2 data)

A Stage IR v2 does not have to come from `dr2-extract`. A spec with `IrDir` (docs/ir-stages.md) builds any folder that
holds a valid `stage.json` plus the files it names. This section is the contract for such producers (e.g.
ACRMapGenerator): which keys the build reads, which it ignores, and what it expects in them.

### Required

| key | used for |
|---|---|
| `schema`, `version` | must be `"acrxs/stage-ir"`, `>= 2` (`scripts/gen-ir-spec.ps1` refuses anything else) |
| `name` | track and stage name in the menu, as written (any Unicode) |
| `length_m` | stage length in the menu (km) |
| `coordinates` | the convention in "Coordinate convention"; `y` is used as **absolute elevation** for the menu's min / max / start elevation. **Fork extension:** `start_geo` {`lat`, `lon`} (WGS84) is the menu's start location (`StartLocation`) and the sky's place |
| `centreline`, `gates`, `timing` | as above: placement, splines, start / splits / finish, respawn, menu maps and height profile |
| `collision` + its `.glb` | physics ground. Mesh material names are the surface codes listed in `surfaces[]` |
| `surfaces[]` | `code` -> `acr_physical_material` (an ACR `PM_*` name); `dr2` may be `null`. Any code works (none has to be in `config/surface-map.toml`, which only `stage-ir` reads): physics comes from `collision.meshes[].acr_asset_path`, which must be in DA_PhysMaterialsMappingCommon (else remapped to `--unregistered-ground`); e.g. ACRMapGenerator's `DitchConcrete` (`PM_SurfaceGravelHard`) and `GroundRock` (`PM_SurfaceRock`), drawn by `[textured] ground_look_<code>` (fork extension) |

### Read when present

| key | used for | when missing |
|---|---|---|
| `location.name` | menu location: the text before the first comma ("Corsica, FR" -> "Corsica"); also the location row (PascalCase) | the stage `name` |
| `location.country` | flag and "Nation": an ISO 3166 alpha-2 code (`FR`) or an English country name, matched to a vanilla `DT_Countries` row | the template location's flag |
| `road_line[]` (fork extension) | `[x, y, z, width]` (m) every metre or so along the road, optional: the road's UVs, its wheel lines among them, follow it instead of `centreline`, whose points 10 to 15 m apart make a corner of a hairpin; what lies over 1.5 m beyond the road's edge there (a side road) gets world-planar UVs |
| `surface_segments[]` | `{from, to, surface}`: the longest `surface` picks the menu surface (asphalt / tarmac / concrete / paved -> Tarmac, snow / ice -> Snow, else Gravel) and the vanilla location copied for it (Alsace / Livigno / Wales). **Fork extension:** `style`, a `[textured.<style>]` of `config/visuals.toml`: that stretch's road is drawn in it (`RoadLooks.cs`); null or absent: its kind's (`--visuals-road-styles`), else the stage's (`--visuals-style`) | Gravel; one road look |
| `sources.attribution[]` | the location's info-box text ("<location.name>. Built from <attribution>.") | `location.name` |
| `sources.credit` | appended to the info-box text ("... <credit>."), e.g. the producer tool's credit line | nothing appended |
| the file `render/vista.glb` (listed in `render[]` as `kind: "vista"`) | distant terrain ring (`--visuals-vista 1`) | no vista |
| the file `render/ground_bake/manifest.json` (schema `ground_bake/1`, as in "ground_bake" above; **fork extension** for IRs) | ground colour: one BC1 texture and M_Simple MIC per tile on the collision ground, tile UVs; ground over no tile keeps the `[textured]` terrain material. Any top-down colour source works (ACRMapGenerator: aerial imagery) | `[textured]` terrain material everywhere |
| the file `render/land_cover/manifest.json` (schema `land_cover/1`, "land_cover" below; **fork extension**) | native ground with `land_cover` on: what grows on the ground, a class per cell, each drawn in its own texture. Not read otherwise | the native ground's default class everywhere (with `land_cover` on: and a warning) |
| the file `replay/cameras.json` (schema `replay_cameras/1`, "replay cameras" below; **fork extension**) | with the spec's `ReplayCameras`: where the replay's TV cameras stand and from where on the road each is in use | placed by the ground alone (docs/ir-stages.md) |
| `pacenotes.tokens[]` | co-driver calls, see below | the host pace note table is emptied (no calls) |
| `objects` | object collision (`config/object-collision.toml`); drawn from `render/objects.glb`, or from a game mesh named in a template's `acr_render` (**fork extension**, below) | none |
| `drive_objects.instances[]` (**fork extension**, a stage with `variants` only) | the objects one way to drive the stage has of its own (ACRMapGenerator: its own rally day items, the signs, points, vehicles, course items and chicanes placed for it), in each drive's `stage.json` (the full stage's in the main one, each variant's in `variants/<name>/stage.json`): entries as `objects.instances[]`, their templates in the main `objects.templates`, ids unique among the shared instances and every drive's. Placed in that drive's gameplay cell only ([ir-stages.md](ir-stages.md), Variants): a `knock_over` template's as knock-over props, any other's by reference with its collider shapes (`config/object-collision.toml`) in the BakedData under that drive's own layer (`[drive_objects] colliders = false`: drawn only); one whose game mesh reaches into the road corridor is left out and reported (never copied into the shared mesh as a shared one would be). Refused without `variants` | the drive has no objects of its own |

Ignored by the build (kept for the producer's own use): `structures`, `surface_segments` beyond the menu surface and `style` (its `look`, `code`, ...),
`land_cover` (a summary; the file is what counts), `validation`, `sources` beyond `attribution` and `credit`, `location.id` / `archive` / `route_index`, `triggers`.

### land_cover (fork extension)

`render/land_cover/` says what the ground is covered with, as a grid of classes. `stage-build --visuals-native-ground`
draws each class in its own texture when its config has `land_cover` on (`NativeGround.Cover.cs`,
docs/ir-stages.md); it finds the map from the IR folder. Only the look changes, never a surface code.

```json
{ "schema": "land_cover/1", "grid": "cover.u8.gz", "width": 2981, "height": 4347, "cell_m": 1.0,
  "min_x": -1487.14, "min_z": -2169.02, "classes": ["", "soil", "straw", "crop"],
  "source": { "provider": "...", "title": "...", "attribution": "..." } }
```

| field | meaning |
|---|---|
| `grid` | the file beside the manifest: gzip of `width` x `height` bytes, one per cell, row by row. Row 0 is the north edge (`min_z`), column 0 the west edge (`min_x`). Any other size stops the build |
| `cell_m` | a cell's side. 1 m is enough: the borders are cut smooth between the cells, and what is lost is lost to the ground's triangles, not the cells (below) |
| `min_x`, `min_z` | the grid's north-west corner in IR coordinates, as the bounds of `ground_bake`. Ground outside the grid takes the class of the nearest cell at its rim |
| `classes[]` | the names; a cell's byte is the place in this list. `""`: no class, the native ground's default |
| `source` | not read by the build |

A name is a class of `config/native-ground.toml` (`class_<name>` or `material_<name>`): `soil`, `straw`, `crop`, `meadow`, `forest`,
`forest_conifer`, `scrub`, `yard`, `wetland`. One that is not there is drawn as the default, with a warning. The producer should
leave the cells along the road, side roads too, at `""`, so a field does not start at the road's edge: nothing else keeps
it off there, as beside a road with a worn edge the verge is ground like the rest (docs/ir-stages.md). It should also drop
areas smaller than a few triangles (a triangle's side is 1.4 m near the road and 6 m or more far from it).

A narrow strip (a hedge) needs a width too, not only an area: the map is read at the triangles' corners, so a strip
narrower than about one and a half of their sides breaks up or is gone, without a warning. Make it at least 3 m wide near the road and
8 m far from it, or leave it out. On a real stage, strips 4 m wide kept 31 % of their area, 6 m 64 % and 8 m 80 %.

### replay cameras (fork extension)

`replay/cameras.json` says where the replay's TV cameras stand (a variant's are in `variants/<name>/replay/cameras.json`). `stage-build --replay-cameras 1` (the spec's
`ReplayCameras`) reads it from the IR folder (`ReplayCameras.cs`); how a camera follows the car and zooms is the builder's.

```json
{ "schema": "replay_cameras/1", "length_m": 11253.468, "coverage": 0.983, "gaps": [],
  "cameras": [ { "from_m": 0.0, "at_m": 55.0, "side": "left", "position": [2505.1, 237.2, 1462.3], "seen": 1.0 } ] }
```

| Field | Meaning |
|---|---|
| `cameras[]` | in the order of the road (none: as without the file) |
| `from_m` | from here on the camera is in use, to the next one's `from_m` or the end of the road (`gates[].distance` scale). The first is 0, each is past the one before |
| `at_m`, `side` | the point of the road it stands beside (same scale), `left` or `right` of it. The zoom is widest there |
| `position` | the lens, in IR coordinates (x east, y up, z south, m). At least 2 m from the edges of the road, 60 m at most: `stage-check` fails outside, and so does `stage-build` (exit 5, no container). The edge is measured as `RoadCorridor` does: from the line through `centreline`, to each side as far as the gate's `left` / `right` is from its centre point, from one gate to the next in between. Where a gate's edge point is not abreast of its centre point the road is wider so than its edge points: 2 m from those is not enough |
| `seen`, `coverage`, `gaps`, `length_m`, `fixed`, `by_hand`, `left_out` | for people and the app, not read: the part of its stretch on which it sees the car, the same for the whole road, the stretches without (`[from, to]`), the road's length; the cameras set by hand in the app (which of them this is, all of them, those left out) |

### objects.templates.*.acr_render (fork extension)

A template of an IR's `objects` may name one of the game's own static meshes; `stage-build --visuals-textured 1`
(IR stages, not `--visuals-dr2`) reads it from the player's game (`GameMesh.cs`) and draws it for every instance
instead of the template's mesh in `render/objects.glb`. The colliders still come from the template's `bodies` only.

```json
"acr_render": { "mesh": "/Game/Foliage/Trees/AleppoPine/SM_AleppoPine08", "material": null, "lod": 0,
                "transform": { "position": [0, 0, 0], "rotation": [0, 0, 0, 1], "scale": null, "matrix": null } }
```

| field | meaning |
|---|---|
| `mesh` | `/Game/...` path of a StaticMesh package (`acr-ref mesh-uv <package> [--lod N]` prints its LODs, sections and materials) |
| `material` | a `/Game/...` MaterialInstanceConstant path: the whole mesh is drawn with it, UV0 only, normals from the faces (the guardrails: `SM_MetalGuardrailASimpleCenter` with `MI_MetalGuardrailA`). **`null` or absent** (trees): each section of the mesh in the mesh's own material (`StaticMaterials[MaterialIndex]`, imported with its own class), with the mesh's own normals, tangents and binormal sign, UV0..UV3 (a procedural mesh vertex has four; UV4/UV5 are dropped) and vertex colours. Sections whose material matches `[objects] game_mesh_skip_materials` (impostor / billboard cards) are not drawn |
| `materials` | optional, without `material`: a list of material paths, one per slot of the mesh (`StaticMaterials`), `null` or past its end the slot's own; for what the game draws in several liveries or poses (its crowd, its vans) |
| `lod` | optional, default 0: which LOD of the mesh is read; past the last LOD the last one, a LOD stripped from the cooked package the nearest one with data. If nothing is left to draw (a LOD of impostor cards only) the template is drawn as without `acr_render` |
| `transform` | places the mesh in the template frame (the IR's: x along, y up, z across, metres); no mirroring |

Instances are drawn with the mesh if it has at most `[objects] max_game_mesh_triangles` (10000) triangles (other render
meshes: `max_mesh_triangles`, 4000) and, placed, reaches no further into the road corridor than the colliders may (as
every render mesh: `road_overlap_tolerance_m`, from car height up to `overhang_height_m`); else their kept collider
shapes. Tree templates (a shape with a `[objects] tree_shape_classes` class or a `PM_WallWoodTreeTrunks` wall), e.g.
ACRMapGenerator's `acrmg_tree_<mesh>` with one `cylinder` trunk (`sSolidTreeLeafy`, `PM_WallWoodTreeTrunks`), are drawn
with their game mesh the same way, and as trunk shapes otherwise (the glb proxy of a tree is never drawn, as for DR2
trees). Placed by reference, a tree whose branches reach over the road is drawn with them
(`trees_game_mesh_over_road`): only its trunk has to stand beside it. Instance transforms may scale non-uniformly (ACRMapGenerator's `acrmg_building`, a unit box with a
`PM_WallConcrete` box collider). The report's `objects` block lists each game mesh (`game_meshes`), its sections
(`game_mesh_sections`) and the trees drawn with it or not (`trees_game_mesh`, `trees_game_mesh_on_road`,
`trees_game_mesh_too_heavy`; `render_mesh_road_fallback` per template).

The foliage meshes (`/Game/Foliage/Trees/...`) have four LODs: LOD0 bark + leaves; LOD1 the same geometry in
`...Transition` materials (a screen-size fade computed from the object's position and `ObjectRadius`) plus an
impostor card; LOD2 / LOD3 an impostor or billboard card only. In the visuals mesh every tree is part of one
procedural mesh component, so per-object material inputs (position, bounds, screen size) are that component's, not the
tree's: use `lod` 0.

#### decor (fork extension)

A template with `"decor": true`, an `acr_render` and **no shapes** is decor: drawn, never solid (grass clumps, small
stones, low shrubs beside the road). Nothing of it goes into BakedData (ObjectColliders finds no shape; the simple
entries check counts only what was added), and it is not counted in `solid_instances_*`.

```json
"acrmg_decor_sm_wildgrass01": {
  "acr_render": { "mesh": "/Game/Foliage/GroundCover/WildGrass/SM_WildGrass01", "material": null, "lod": 0,
                  "transform": { "position": [0, 0, 0], "rotation": [0, 0, 0, 1], "scale": null, "matrix": null } },
  "decor": true,
  "bodies": [ { "sub_entity": "acrmg_decor_sm_wildgrass01", "static": true, "renderable": "acrmg_decor_sm_wildgrass01", "shapes": [] } ]
}
```

Instances are ordinary (`{id, template, kind: "basic", tag: null, transform}`, any rotation, uniform or non-uniform
scale). Each is drawn with the game mesh as above (the mesh is read once per template; `material: null` keeps its own
materials, vertex colours and UV0..UV3, sections matching `game_mesh_skip_materials` left out) when:

- `[objects] decor` is true (false: none drawn, `decor_not_drawn_off`);
- the stage is built with `--visuals-textured 1` (no game mesh otherwise: `decor_without_game_mesh`; the glb mesh of a
  decor template is never drawn);
- the mesh has at most `max_game_mesh_triangles` triangles (else `decor_dropped_too_heavy`);
- placed, it reaches no further into the road corridor than a solid render mesh may (`road_overlap_tolerance_m` past
  `max_penetration_m`, car height up): else it is dropped (`decor_dropped_road`), never drawn as a proxy;
- all decor together stays within `[objects] max_decor_bytes` (400000000) of the visuals export, and within the room
  the export has left after the ground, road, vista and other objects (the gameplay cell's exports are written
  together, under 2 GiB): over it, the instances farthest from the road edges (clearance at the instance origin; ties in
  IR order) are dropped (`decor_dropped_budget`). Each instance's bytes are counted before it is drawn, as the export
  writes them (`decor_budget_bytes` in the report).

Whatever the objects, the build stops with a message naming the largest sections, instead of failing as it writes,
when the visuals mesh would not fit in the gameplay cell.

The report's `objects` block adds `decor_instances`, `decor_triangles`, `decor_export_bytes` (the decor vertices and
indices as written; 82-130 bytes per vertex: 81, one more when a UV is zero, 16 per UV channel used, up to UV3: a 110-triangle grass
clump ~21 KB, the 3222-triangle `SM_Boxthorn01` ~870 KB) and `decor_export_share` (of the visuals export), and a line
per template in `decor_templates`. `decor: true` on a template that has shapes is ignored (`decor_ignored_with_shapes`):
it is drawn and collides as any other template. Ground cover meshes have one LOD; their `M_GrassNew` materials sway
with the wind in the game's foliage, which in one procedural mesh is not checked.

#### game meshes by reference (fork extension, on by default)

With `[objects] game_mesh_by_reference = true` in `config/visuals.toml` (the default; `false` copies them) the game
meshes drawn in their own materials (`acr_render` with `material: null`: trees, houses, decor) are not copied into the
visuals mesh but placed by reference, so the game draws each instance with the mesh's own LODs, impostors, wind and
shadows and the stage container holds no copy of the vertices. Every check above still decides which instances are
drawn; what changes is only how an accepted instance is written (`GameMeshInstances.cs`):

- one `HierarchicalInstancedStaticMeshComponent` (`AcrMgHISM_<mesh>`) per (mesh, material override), when every
  material of the mesh has `bUsedWithInstancedStaticMeshes` (read up the MIC parent chain): instances in cluster-tree
  order with an identity `SortedInstances` / `InstanceReorderTable`, the cluster tree built like the engine's
  (`clamp(16384 / LOD0 vertices, 1, 1024)` instances per leaf, 16 children per node), `NumBuiltInstances`,
  `BuiltInstanceBounds` and `CacheMeshExtendedBounds` filled in as the cooker writes them;
- one `StaticMeshComponent` (`AcrMgSM_<mesh>`, Movable) per instance when a material does not allow instancing (e.g.
  the buildings' `M_MasterBuildings`, `M_MasterGlassSimple`); its relative location / rotation / scale must place the
  mesh within 0.5 cm of the instance matrix at the mesh's bounds corners, else the instance stays in the visuals mesh;
- mirrored instances (negative determinant) stay in the visuals mesh (an instanced component does not flip winding).

The components are new exports of the gameplay cell that hosts the visuals (`22VG0QIP9ATUQI633K86KWPFP`), owned by its
`SplinesActor`, attached to its `Root` (identity, no properties) and listed in the actor's `InstanceComponents`, with the
dependencies a cooked component has (`LegacyPackage.AddExport` / `SetExportDeps` grow the export map, depends and
preload tables). Collision is off on every component (`bDisableCollision`, `NoCollision`): the colliders stay in
BakedData as before. The report's `objects.by_reference` block gives the components, instances, export bytes, each
mesh (`meshes`: component kind, instances, bytes) and the instances refused (`refused_kept_in_visuals_mesh`).
Decor placed by reference takes none of `max_decor_bytes` and is never dropped for it; only the copied instances
share the budget. The components are exports of the gameplay cell, so they count in its 2 GiB as the visuals mesh does.

`stage-check` reads the components back from the cell: ownership and attachment, the cluster tree, every instance's
matrix against the IR (1 cm), LOD0 under each read-back matrix against the copied geometry's handedness, origins in the
physics bounds and the road corridor as for every render mesh. `stage-verify` and `acr-ref game-mesh-verify --game
<dir> --cell <package>` read them through CUE4Parse from built containers (meshes and materials resolve, attachment,
instances and cluster tree). Not checked offline: how the game draws them (LOD transitions, impostors, wind, shadows,
frame rate); the decor and trees are then at the game's own LOD distances, not always LOD0 as in the visuals mesh.

#### start and finish gantries (fork extension)

With objects placed by reference and `[markers] gate_game_mesh` set (the default), the start and finish gates are the
game's own rally gantry instead of the 2 posts and banner (`Visuals.GameGates.cs`), as the game's stages place theirs
(`BC_Gantry*`: a `StaticMeshComponent` of `SM_RallyGantry6m` .. `9m`, the clear width between its legs, with the
location's `MI_RallyGantry*`). Each gate gets the narrowest of `gate_game_widths_m` that takes the gate (left to right
edge) plus `gate_game_margin_m` on each side; a wider gate gets the widest, stretched across the road only. The gantry
is centred on the gate, its X along the gate from the left edge to the right; its feet go down to the ground under
the lower leg (the highest visuals ground, terrain, road or ground tile, under the leg's footprint), so neither leg
floats and the other stands in its higher ground, at most `gate_game_max_sink_m` (1.5 m; the beam is 4 m above the
feet) below the gate's lower edge;
`gate_game_material` is drawn on it (`MI_RallyGantryAcr` by default). They are instances `gate:start` / `gate:finish`
among the components placed by reference, reported in `objects.by_reference.gates`; the visuals mesh keeps its gates
section as one hidden triangle. Render only, as the posts were. `stage-check` checks their matrices against the IR's
gates instead of `stage.json` (the feet at the report's `foot_z_cm`, within the sink limit), without the road corridor test (they span the road by design). Without `gate_game_mesh`,
for DR2 stages, or for an IR without objects, the posts and banner are drawn as before.
With variants ([ir-stages.md](ir-stages.md), Variants) each drive's gantries go into its own gameplay cell (the cell's
`gantries`), both or neither for each drive alone: a drive whose gantries the placer refuses has none of its own (the
cell's `gantries_not_placed` says why; stage-check prints it as a NOTE), the others keep theirs. The shared visuals
draw the posts and banner at the full stage's gates only, and only when the full stage's gantries were refused; they
are then seen in every drive, so no variant keeps a gantry of its own beside them.

#### objects.templates.*.on_road (fork extension)

A template with `"on_road": true` (ACRMapGenerator's rally day: chicane bales, cones, tape across a side road) stands
where the IR has it even on the road: its shapes are not dropped from BakedData nor its mesh from the visuals for
reaching into the road corridor. `stage-check`'s road corridor checks skip what is within 4 m of one of its instances
(`OnRoad.cs`).

#### objects.templates.*.on_surface (fork extension)

A `decor` template with `"on_surface": true` (ACRMapGenerator's loose stones on a gravel road and along an asphalt one) may lie on the road: an
instance that stands at most 15 cm high as placed, square to the surface, is drawn there, where other decor that reaches
into the road corridor is left out, and `stage-check` expects it. A higher one, or a template with shapes, is treated as
any other. The checks around it stay on (`OnSurface.cs`).

#### objects.templates.*.knock_over (fork extension)

A template with `"knock_over": true` (ACRMapGenerator's rally signs, cones and barriers) is placed as the game's stages place their
loose props, so the car knocks it over: each instance is a `BC_PhysicsActor_C` actor of its own in the gameplay cell
(`AcrMgKnockOver_<n>`: a `StaticMeshComponent` that simulates, asleep until it is hit, and a `PhysicsActorComponent`),
not an instance in a component placed by reference. The level's `BC_PhysicsActorsManager_C` is the host's. It needs what
placing by reference needs (`game_mesh_by_reference`, a game mesh in `acr_render`, no shear); an instance without it is
drawn as before. The mesh needs simple collision, as the game's signs and cones have.

A stage's ground has no Unreal collision (the car drives on BakedData), so a prop knocked over would fall out of the
world: the ground within 15 m of each one is laid with 3 m boxes of the engine's cube, not drawn, their tops 1 cm under
the ground drawn, of two roads over each other the one the prop stands on (`AcrMgKnockOverGround`, one instanced
component). The report's `knock_over` has the instances and tiles;
`stage-check` reads the actors, their meshes, places and masses back (`GameMeshInstances.KnockOver.cs`).
With variants, a drive's own objects (`drive_objects`) of such a template are such actors in its own gameplay cell, with
their tiles (`Visuals.DriveObjects.cs`); the cell's `drive_objects` in the report has them. A drive's own of any other
template are placed by reference in its cell, their colliders keyed by its layer ([ir-stages.md](ir-stages.md), Variants).

`"mass_kg": 150` (optional, a number > 0, beside `knock_over`) gives the prop that mass in place of its mesh's: its
`StaticMeshComponent`'s `BodyInstance` has `bOverrideMass` and `MassInKgOverride`, as Munster's branches that hold the
barbed wire.

#### objects.templates.*.acr_strip (fork extension)

```json
"acrmg_rally_tape_0": {
  "decor": true, "on_road": true, "bodies": [],
  "acr_strip": { "texture": "render/rally_tape.dds", "height_m": 0.08, "repeat_m": 0.4,
                 "line": [[0, 0.97, 0], [1, 0.93, 0.2], ...] }
}
```

An upright band along `line` (its upper edge, metres, the template's frame), `height_m` high, seen from both sides and
never solid; the texture (a BC1 DDS with mips in the Stage IR folder, square, a power of two) repeats every `repeat_m`
along it, its v from the upper edge down. Every strip with the same texture goes into one section,
`objects:strip:<texture>`, drawn through a generated MIC (as the façades; `VisualObjects.Strips.cs`,
`Visuals.Strips.cs`). The report's `strips` has their number and length.

#### objects.templates.*.acr_tape (fork extension)

```json
"acrmg_rally_tape_0": {
  "acr_strip": { ... },
  "acr_tape": { "poles": ["rally_tape_0_0", "rally_tape_0_1", ...], "ties": [[0, 0.93, 0], [3.1, 0.95, 0.4], ...],
                "material": "/Game/Props/RallyProps/SafetyNetting/M_NarrowTapes_Inst1", "tension": 0.65 }
}
```

```json
"acrmg_rally_barbed_0": {
  "acr_strip": { ... },
  "acr_tape": { "poles": ["rally_barbed_0_0", ...], "ties": [[0, 1.38, 0], ...],
                "class": "/Game/Data/Environments/Common/BC_LargeTapeActorBarbedWireFence", "tension": 0.6 }
}
```

```json
"acrmg_rally_net_0": {
  "acr_strip": { ... },
  "acr_tape": { "poles": ["rally_net_0_0", ...], "ties": [[0, 1.0, 0], ...],
                "class": "/Game/Data/Environments/Common/BC_LargeTapeActor", "tension": 0.6 }
}
```

With `acr_strip`: the game's own tape in place of the band, which waves and breaks when a car runs into it. `poles` are
the ids of `knock_over` instances, scaled the same in all three axes if at all, and `ties` where the tape is tied at
each (metres, the tape template's frame). The poles become `TapePoleActor` actors (`AcrMgTapePole_<n>`) instead of
`BC_PhysicsActor_C`, and each two neighbours get one tape actor tied to both, 1.2 - 0.4 `tension` times as long as the
ties are apart in the world, as in the game's stages; the ties are written in each pole mesh's own frame, not scaled,
as the game's are.

`class` is the tape's blueprint, one the fork knows (another is an error):

- absent, or `/Game/Data/Environments/Common/BC_NarrowTapeActor`: `BC_NarrowTapeActor_C` (`AcrMgTape_<n>`), as
  Hafren South's; `material` is needed.
- `/Game/Data/Environments/Common/BC_LargeTapeActorBarbedWireFence`: `BC_LargeTapeActorBarbedWireFence_C`
  (`AcrMgBarbedWire_<n>`), Munster's barbed wire, written as Munster's: its two ties, its end pole and its length, the
  rest (height, rows, tension, `MI_BarbedWireFence`) the blueprint's. `material` is optional: without it the
  blueprint's (with it, `OverrideMaterials`). `tension` sets only its length here, the blueprint's own being 0.6: give
  0.6, as the game's stages do (0.96 times as long as the ties are apart).
- `/Game/Data/Environments/Common/BC_LargeTapeActor`: `BC_LargeTapeActor_C` (`AcrMgSafetyNet_<n>`), the game's safety
  netting, written as the barbed wire and with its `InitialParticlesPositions` too, as the game's stages have them:
  three rows of 11 points from one tie to the other, 40 cm apart, from the tie down. Its height (80 cm), rows and
  orange `M_SafetyNetting_Orange` are the blueprint's; `material` is optional as for the barbed wire (the game's stages
  have `M_SafetyNetting_Blue` and `_Green` too).

A tape whose poles are not all placed by reference is drawn as its `acr_strip`. The report's `knock_over.tapes` lists
them with their class; `stage-check` reads their class, ends and lengths back (`GameMeshInstances.Tape.cs`).
`stage-selftest --barbed-cell <a legacy cell of Munster's>` writes the game's barbed wire again from its own values and
expects its bytes.

#### objects.templates.*.acr_facade (fork extension)

A template with `acr_facade` (ACRMapGenerator's building boxes of two storeys or more) is drawn as its render mesh's
box with façades, from one texture atlas in the Stage IR folder (`VisualObjects.Facades.cs`):

```json
"acrmg_building_facade_0": {
  "acr_facade": { "texture": "render/facades.dds", "bay_m": 3.4, "floor_m": 3.0, "balcony_share": 0.35,
                  "ground": [[0.0015, 0.0015, 0.2485, 0.2485], ...], "window": [[...], ...], "balcony": [[...]] },
  ...
}
```

| field | meaning |
|---|---|
| `texture` | a BC1 DDS with mips, its path in the Stage IR folder; the same file for every template that names it (one section, one MIC) |
| `bay_m`, `floor_m` | a cell's size: each wall is cut into as many columns of about `bay_m` as fit (stretched to fill it) and storeys `floor_m` high down from the roof, the ground floor what is left (half to one and a half storeys), so the pieces of a building on a slope, which share their roof, keep their floors level |
| `ground`, `window`, `balcony` | cells of the atlas, `[u0, v0, u1, v1]` (v down the image): the ground floor one of `ground`, the storeys above one of `window`, or of `balcony` up a whole column |
| `balcony_share` | optional, default 0: the share of a wall's columns that are balconies |

Which cell, which column: from the instance id, the wall, the column and the storey (the same every build). The cells
go into a section `objects:facade:<texture>` with their own UVs (not box-projected) and the texture through a generated
MIC; the roof goes into the concrete class section (`object_concrete_texture`). A façade texture makes the MIC writer
even without a ground bake (`Visuals.HasFacades`), so the stage's other textured objects get their MICs too. Without
the MIC writer, or with the texture missing, the section is drawn in the flat concrete colour; the report's
`objects."facade:<texture>"` says which, with the cells and vertices. Collision is the template's shapes as for any
template.

### pacenotes for non-DR2 IRs

`stage-build --pacenote-map` reads only `pacenotes.tokens`, one object per call, in driving order:

| field | type | meaning |
|---|---|---|
| `call`, `subcall` | int | ordering key: `call` increases along the route, `subcall` orders parts of one call (start at 1) |
| `gate_distance` | number | where the call is read, on the **`gates[].distance` scale** (not from the start line) |
| `kind` | string | `corner`, `distance` or `finish` (anything else is dropped as unmapped) |
| `direction` | string | corners: `left` / `right` |
| `severity` | string | corners: `"6"` (fastest) .. `"1"`, `"square"`, `"hairpin"` |
| `distance_call_m` | number | distances: the spoken distance (20 / 30 become "And"; 40 and more become DistNN rows, see `config/pacenote-map.toml`) |
| `modifiers` | string[] | optional; only `"dont_cut"` is mapped |
| `distance_m` | number | optional; metres from the start line, used in the report only |
| `corner_start_gate`, `corner_end_gate` | number | **fork extension**, corners, optional: the corner's own span on the `gates[].distance` scale |

The vocabulary is `config/pacenote-map.toml`. Without a span, the corner row's position and length come from the built
road's geometry: `stage-build` aligns the calls, in order, to the corners it finds after each reading point
(`gate_distance`, typically 50-150 m before the corner). One corner it does not see (e.g. a gentle bend under its
thresholds) shifts every later call of the walk onto the next bend, so long linked calls are fragile. With
`corner_start_gate` / `corner_end_gate` the row is placed on that span as given and the search is skipped for that
token; tokens without a span still use the search. `stage-build` writes `pacenotes-<id>.md` with every call checked
against the geometry either way (report key `corners_from_ir_span` counts the spans used).

### Menu images (fork extension; logo implemented, tile and art planned)

Optional files in the IR folder. The build uses each one that exists and keeps today's behaviour for the rest. Any size
is accepted; each image is cover-cropped (centred, aspect kept) to its target. PNG, 8-bit RGB or RGBA.

| file | menu use | target size | when missing |
|---|---|---|---|
| `menu/logo.png` | location logo plate (main menu, track select). **Implemented**: `gen-ir-spec.ps1` sets `Location.LogoPng` to it (or `-LogoPng <file>`); `scripts/location-logo-png.ps1` clears a white background connected to the border, crops to the logo and fits it (contain, not cover); with `-LogoFrame`, `scripts/location-logo-frame.ps1` puts it in the rally plate instead (cover, under the style's frame, with or without the ACRMG band) | 485 x 218, transparent background | generated "RALLY <location>" plate |
| `menu/tile.png` | location tile (portrait card on the main menu) | 406 x 737 | the vanilla template location's tile |
| `menu/art.png` | stage backdrop 1325 x 922, variant banner 1720 x 448, lobby thumbnail 170 x 100, all cropped from this one image | at least 1920 x 1080, landscape, no text near the edges | the template stage's (Hafren South) photos |

The track map, route map and height profile are always drawn from `centreline` / `gates`. Logo and tile belong to the
location, so stages that share a location should ship the same files (the first spec of that location wins).

## Batch: `stage-ir --all` and report.md

`stage-ir --all` builds every stage (no render meshes unless `--render`). It writes `work/ir/report.md` with:
- the handedness tally and totals;
- one row per stage: name, length, gates, ground triangles, surface count, objects, object shapes, object collision
  triangles, render triangles, pacenote calls/tokens (unknown), route-map fit, max gate dy, time, and
  status/failure message.

Unmapped surface codes or shape classes appear as failures naming the codes. The exit code is 1 if any stage failed.

Last full run (render off, about 6.5 minutes): **156/156 stages built**, with no unmapped surface codes or shape
classes.
- Totals: 169.9M ground triangles, 1,977,175 object instances in the corridors (2,332,699 collision shapes),
  18,424 pacenote tokens (1,432 of unknown kind).
- Handedness: 154/156 fit the route map better unmirrored. The two exceptions (`greece_rally_01_route_5` ratio 0.7,
  `france_rally_02_route_3` ratio 0.9) fit badly either way.
- Gate ground height is within 0.7 m on every stage except 8 Monte Carlo stages (max 15.8 m on
  `france_rally_01_route_0/1/2/5`, 22.8 m on `france_rally_02_route_0/1/3/4`). Their mean is still about 0.14 m, so
  only a few gates are affected, probably where the road passes under another surface (the height lookup takes the
  highest one). Not yet inspected.
- Argentina has very few objects (about 400-3,600 per stage), compared with 4,000-35,000 elsewhere.
- `scotland_rally_04_route_2`: `resetlines.cqtc` is unreadable (unsupported compression method); everything else
  builds.

## Reference output: `new_zealand_rally_01_route_5`

"Te Awanga Sprint Reverse", Hawkes Bay, New Zealand: 4688.5 m start to finish, 446 gates, 45 pacenote calls
(72 tokens: 63 corners, 8 distances, 1 finish), 6 timing lines.

- **Ground collision (250 m corridor):** 1,006,007 triangles. GR3+ grass 402,170; GD0+ gravel 316,041; DB3+ dirt bank
  287,699; CATG cattle grid 96; DEFA 1.
- **Objects:**
  - Instances: 10,609 of 23,025 within the corridor, from 99 templates, making 11,768 collision primitives
    (554,192 triangles).
  - By ACR material: bushes 7,114, tree trunks 2,491, fences 1,380, poles 253, guardrail 169, rocks 107, other 254.
  - 3 drivable vcqtc mesh shapes.
- **Render:** terrain detail 1,302,308 triangles; decals 24,691; low LOD 25,996; vista 223,300; 99 object
  prototypes 212,368.
- **Validation:**
  - Gate ground height: max |dy| 0.044 m, mean 0.008 m.
  - Route map: fits unmirrored (cost 3.4 px vs 5.6 px mirrored).
  - Object origins vs ground: median 0.21 m, p90 1.10 m.
  - Collision vs render bounds: box IoU 0.72 (0.08 with width/length swapped); cylinder 0.57 (0.22 if based at
    the origin).
