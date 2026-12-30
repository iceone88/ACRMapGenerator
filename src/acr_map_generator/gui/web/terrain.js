// Terrain and Props: per stage the road's surfaces along the route, its look in the game per surface kind, and what the
// build puts beside the road (guardrails, stone parapets, ditches, retaining walls, rockfaces of the game's boulders).
// One editor for two steps, the same stage, map and draft: Terrain (2) has the ground's part (surfaces, painted lines,
// ground look, ditches, walls, rockfaces, trees and buildings), Props (3) what stands along the road (guardrails,
// parapets). Each edits its own roadside kinds; the other step's are drawn faintly on the map.
// - Surfaces: the stretches of the route's surface placemarks (the same as 1 · Route's): Detect suggests them from OSM,
//   then each stretch's surface is picked in the list and each change dragged along the road, added or removed on the
//   map. They are route edits (set_marks): Save keeps them, Build writes them into the stage file.
// - Road look: one per surface stretch, picked with its surface (a word on its placemark: "GravelHard wales").
// - Beside the road: a row per kind. Place by terrain puts that kind by the rules on the LiDAR terrain
//   (export/roadside.py), keeping clear of the other kinds on the map, and writes where they go ([roadside] runs);
//   on the map they are then moved (drag an end along the road), added (the map's Roadside tool of the kind, then two
//   clicks along the road, on its side) or removed (right-click; Clear: the whole kind). What is on the map is what the build makes.
//   An older stage file with kinds turned on and none placed is built by the rules: the panel says so and offers to
//   place them. A ditch clicked (list or map) shows its depth (by the terrain, or its own) and lining.
// - Trees and buildings (LiDAR): [scenery], found in the stage's classified point cloud and placed by the build;
//   turned on only where the data can place them (scenery().support); what the last build placed shows on the map
//   when asked (scenery_view).
// - Advanced settings: the rest of [roadside] and [road_lines] the app shows (core.stage.ADVANCED); Defaults takes
//   them out.
// Every change but the surfaces goes into the stage's Terrain draft (<stage>.terrain.~draft.toml, core.stage
// edit_terrain); the one Save (Ctrl+S), with the rest of the project, puts it into the stage file.
// Ctrl+Z undoes a surface or roadside edit. Uses the globals of app.js and the files loaded after it (map, state, api, el, ...).
"use strict";

const ROADSIDE = {
  guardrail: { color: "#cfd8dc", casing: "#37474f", key: "guardrails" },
  ditch: { color: "#29b6f6", casing: "#01579b", key: "ditches" },
  wall: { color: "#bcaaa4", casing: "#4e342e", key: "walls" },
  parapet: { color: "#ffe0b2", casing: "#e65100", key: "parapets" },
  rockface: { color: "#8d6e63", casing: "#212121", key: "rockfaces" },
  // the game's pieces in a line, by hand only (export/roadside.py LINE_PROPS): no rule, no toggle
  wire_fence: { color: "#81c784", casing: "#1b5e20" },
  wooden_fence: { color: "#a1887f", casing: "#3e2723" },
  barbed_net: { color: "#90a4ae", casing: "#263238" },
  crowd_barrier_line: { color: "#e0e0e0", casing: "#424242" },
  tape_line: { color: "#d50000", casing: "#ffffff" }, // the rally day's tape along the road
  barbed_wire: { color: "#78909c", casing: "#eceff1" }, // the game's barbed wire on branches or posts, as the tape
  safety_net: { color: "#ff6d00", casing: "#3e2723" }, // the game's orange safety netting on stakes, as the tape
  ...RALLY, // the rally day's (rally_kinds.js): not runs along the road, free on the map (rally.js)
  ...TREES, // planted by hand (planting.js)
};
// a kind's name and plural in the language chosen (locales terrain.kind.<kind>): asked for when drawn, never at load
for (const kind of ["guardrail", "ditch", "wall", "parapet", "rockface", "wire_fence", "wooden_fence", "barbed_net", "crowd_barrier_line", "tape_line", "barbed_wire", "safety_net"])
  Object.defineProperties(ROADSIDE[kind], {
    name: { get: () => t(`terrain.kind.${kind}`), enumerable: true, configurable: true },
    plural: { get: () => t(`terrain.kind.${kind}.plural`), enumerable: true, configurable: true },
  });
// the panel's rows: the ground's kinds (Terrain), then what stands beside the road (Props)
const ROADSIDE_ORDER = ["ditch", "wall", "rockface", "guardrail", "parapet"];
const PART_KINDS = { terrain: ["ditch", "wall", "rockface"], props: ["guardrail", "parapet", "wire_fence", "wooden_fence", "barbed_net", "crowd_barrier_line", "tape_line", "barbed_wire", "safety_net"] };
// the kinds the rules can place (Place by terrain); the others are placed by hand only
const byRule = (kind) => ROADSIDE_ORDER.includes(kind);
// a ditch's lining: its colour on the map (the ditch's blue casing kept)
const DITCH_FINISH = { concrete: { color: "#b0bec5" }, gravel: { color: "#a1887f" }, earth: { color: "#8d6e3f" } };
for (const [k, f] of Object.entries(DITCH_FINISH)) Object.defineProperty(f, "name", { get: () => t(`terrain.finish.${k}`), enumerable: true });

const terrain = {
  layer: L.layerGroup(),
  saved: [], // the Route step's overlays, hidden while this step shows
  view: null, // roadside_view() of the selected stage
  look: null, // looks() row of the selected stage
  lookFor: null, // the stage that look and view were read for (another while a newly picked one is being read)
  previewFor: null, // the stage whose surfaces are being read (loadPreview), null when none is
  roadLooks: {}, // core.stage.ROAD_LOOKS: look -> {surface: [builder style, text]}
  roadAuto: {}, // the builder's own road per surface
  preview: null, // preview() of the selected stage: its route and surface stretches
  undo: {}, // stage label -> [{runs} or {marks}]: what was there before each edit (Ctrl+Z)
  adding: null, // {kind, first: {i, side}, marker}: placing a new run
  cutting: false, // Add a change: the next click on the road starts a new surface
  show: "", // under the roadside: "" the map, "terrain" the LiDAR terrain shaded, "3d" the last build in 3D
  on3d: false, // the 3D view is up (this step's)
  picked: null, // the ditch whose depth and lining show (its index in the stage file's runs)
  hl: null, // the run picked in the list or on the map: drawn with a glow (its index in the stage file's runs)
  scenery: null, // scenery() of the selected stage: its [scenery] choices and whether its data can place them
  sceneryView: null, // scenery_view() of the selected stage: the trees and buildings its last build placed
  sceneryLayer: L.layerGroup(), // the trees and buildings from the last build
  scenerySelectionLayer: L.layerGroup(), // saved exclusion areas and the area currently being selected
  scenerySelection: null, // {pointIndices, areaIndices, areas, rect}: editing automatically detected trees
  sceneryFor: null, // the stage whose scenery is loaded (Pacenotes loads it when it is another)
};

// which step's part shows: "terrain" or "props"; a kind of it is edited here, the others only drawn
terrain.part = () => (state.stepNo === STEP.props ? "props" : "terrain");
terrain.kindsHere = () => PART_KINDS[terrain.part()];
terrain.here = (kind) => terrain.kindsHere().includes(kind);
// the panel's part of the step: its sections, its advanced settings, its heading and Place all's words
terrain.showPart = function () {
  const part = terrain.part();
  for (const e of document.querySelectorAll("#terrain-box [data-part]")) e.hidden = e.dataset.part !== part;
  // the advanced settings: in Terrain right under Ground look, whose details they hold; in Props after its sections
  const adv = $("terrain-advanced");
  if (part === "terrain") $("roadside-head").before(adv);
  else $("rally-box").after(adv);
  $("roadside-head").textContent = t(part === "props" ? "terrain.roadside.head.props" : "terrain.roadside.head");
  $("terrain-generate").title = t(part === "props" ? "terrain.generate.title.props" : "terrain.generate.title");
};
// Terrain <-> Props: the same stage and map, the other part
terrain.switchPart = function () {
  terrain.cancelAdd(true);
  terrain.picked = terrain.hl = null;
  terrain.showPart();
  if (!state.stage) terrain.none();
  else if (terrain.look) terrain.render();
  if (state.stage && terrain.view && terrain.part() === "props") rally.load(state.stage); // the guardrails may have moved
  terrain.applyScenery();
  redrawProfile(); // the variant picked's part in Props, the full stage's in Terrain
};

// of the map's tools, Terrain keeps the line (L) and the road's edges (W): the roadside goes along them
const TERRAIN_HIDDEN_TOOLS = ["tools-view", "tool-edit", "tool-sideadd", "tool-zone"];
terrain.enter = function () {
  terrain.showPart();
  for (const id of TERRAIN_HIDDEN_TOOLS) {
    const b = document.getElementById(id);
    if (b) b.style.display = "none";
  }
  $("route-views").hidden = true;
  state.routeStale = true;
  const step1 = [layers.route, layers.overview, layers.marks, layers.osm, layers.drawn, layers.side, layers.variant, ...Object.values(lidarLayers), highlight];
  terrain.saved = step1.filter((g) => map.hasLayer(g));
  terrain.saved.forEach((g) => map.removeLayer(g));
  terrain.layer.addTo(map);
  for (const id of ["stage-box", "location-edit", "toml-panel"]) $(id).hidden = true;
  $("legend").hidden = true;
  $("terrain-box").hidden = false;
  map.invalidateSize();
  if (state.stage) terrain.select(state.stage, true);
  else terrain.none();
};

terrain.leave = function () {
  terrain.cancelAdd(true);
  if (terrain.gap.i !== null) terrain.hl = null;
  terrain.gap.hide();
  if (state.lineEdit) toggleLine(false);
  if (isOn(() => edgeEdit.on)) edgeEdit.toggle(false);
  if (measure.on) measure.finish();
  measure.clear(); // the distance measured here stays here
  for (const id of TERRAIN_HIDDEN_TOOLS) {
    const b = document.getElementById(id);
    if (b) b.style.display = "";
  }
  map.closePopup();
  map.removeLayer(terrain.layer);
  map.removeLayer(terrain.sceneryLayer);
  terrain.saved.forEach((g) => g.addTo(map));
  terrain.saved = [];
  terrain.clearShow();
  $("legend").hidden = true; // its side roads' box: each step draws its own legend
  $("terrain-views").hidden = true;
  $("terrain-box").hidden = true;
  $("route-views").hidden = false;
};

// the line edited here (L), as in Route; done, the stage's stretches and roadside are read again along the new line
terrain.lineEdit = function (on) {
  terrain.cancelAdd(true);
  const was = state.lineEdit;
  toggleLine(on);
  if (was && !state.lineEdit && state.stage) {
    state.preview = null; // read again along the line as edited
    state.routeStale = true;
    terrain.select(state.stage, true);
  }
};

// --- the view under the roadside (the switch over the map): the map, one of Route's LiDAR pictures (the terrain
// shaded, the canopy, the land cover, the Stage IR, the road surface, the point cloud: LIDAR), or the last build in 3D; each once the
// stage has what it is made from (VIEW_NEEDS: Fetch; the surface, the Stage IR and 3D: Build) ---
terrain.canShow = function (k) {
  const f = state.stage && state.fetch[state.stage.label];
  return !k || !!(f && (f.have || []).includes(VIEW_NEEDS[k]));
};
terrain.setShow = function (k) {
  terrain.show = k;
  terrain.applyShow();
};
// the switch's buttons: each on once the selected stage has what it is made from (again when the fetch states come in)
terrain.markViews = function () {
  for (const b of document.querySelectorAll("#terrain-views button")) {
    const k = b.dataset.tview;
    const ok = terrain.canShow(k);
    b.disabled = !ok;
    const none = !ok && state.stage && ((state.fetch[state.stage.label] || {}).none || []).includes(VIEW_NEEDS[k]); // no source here
    b.title = t(b.dataset.i18nTitle) + (ok ? "" : ` ${none ? `(${t(VIEW_WHY[0])})` : t(VIEW_BUILT.includes(k) ? "terrain.view.buildFirst" : "terrain.view.fetchFirst")}`);
  }
};
// the chosen view for the selected stage (the map when it has no such view yet)
terrain.applyShow = function () {
  const o = state.stage;
  terrain.markViews();
  const k = o && terrain.canShow(terrain.show) ? terrain.show : "";
  for (const b of document.querySelectorAll("#terrain-views button")) b.classList.toggle("on", b.dataset.tview === k);
  for (const kind of Object.keys(LIDAR)) {
    if (kind !== k) map.removeLayer(lidarLayers[kind]);
    else {
      lidarLayers[kind].addTo(map);
      fillLidar(kind); // the selected stage's (another stage chosen: its own)
    }
  }
  if (k === "3d") terrain.cancelAdd(true); // adding is on the map
  if (k === "3d" || terrain.on3d) set3d(k === "3d");
  terrain.on3d = k === "3d";
  terrain.legend(); // the view's own rows gone (the Stage IR's), and back from 3D (it hid the legend) at once
  const built = terrain.view && terrain.view.built;
  terrain.addButtons().forEach((b) => b.classList.toggle("disabled", !built || k === "3d"));
};
// back to the map alone (leaving the step, or no stage chosen); the choice stays for the next stage
terrain.clearShow = function () {
  for (const g of Object.values(lidarLayers)) map.removeLayer(g);
  if (terrain.on3d) set3d(false);
  terrain.on3d = false;
};
for (const b of document.querySelectorAll("#terrain-views button")) b.onclick = () => terrain.setShow(b.dataset.tview);

// no stage chosen: every stage's line, each one a click away
terrain.none = function (keepView = true) {
  terrain.cancelAdd(true);
  terrain.hl = null;
  terrain.gap.hide();
  terrain.view = null;
  terrain.look = null;
  terrain.lookFor = null;
  terrain.preview = null;
  $("legend").hidden = true; // the side roads' box is a stage's
  terrain.scenery = null;
  terrain.sceneryView = null;
  terrain.layer.clearLayers();
  terrain.drawScenery();
  terrain.clearShow();
  $("terrain-views").hidden = true;
  $("terrain-title").textContent = t(terrain.part() === "props" ? "steps.props" : "steps.terrain");
  $("terrain-meta").replaceChildren(el("div", { className: "muted", textContent: t("terrain.pickStage") }));
  $("terrain-controls").hidden = true;
  const shownStages = state.outlines.filter((o) => state.visible.has(o.label) && o.trace && o.trace.length > 1);
  for (const o of shownStages) {
    L.polyline(o.trace.map(ll), { color: stageColor(o), weight: 4, opacity: 0.9 })
      .bindTooltip(`${shown(o)} · ${km(o.length_km)}`, { sticky: true })
      .on("click", () => selectStage(o))
      .addTo(terrain.layer);
  }
  const all = shownStages.flatMap((o) => o.trace.map(ll));
  if (!keepView && all.length > 1) map.fitBounds(L.latLngBounds(all).pad(0.08));
};

terrain.select = async function (o, keepView = false) {
  stageProfile(o); // the elevation graph under the map, as in Route
  terrain.cancelAdd(true);
  terrain.gap.hide();
  terrain.picked = terrain.hl = null;
  state.stage = o;
  markSelected();
  if (terrain.part() === "props") variants.load(o); // its variants as they are now (the line may have moved): the list on the left
  $("terrain-title").textContent = shown(o);
  $("terrain-meta").replaceChildren(el("div", { className: "muted", textContent: t("terrain.reading") }));
  let looks, v;
  try {
    looks = await api("looks");
    const row = looks.stages[o.label];
    v = row && row.file && !row.error ? await api("roadside_view", o.label) : null; // a file that does not read: its error shown
  } catch (e) {
    if (state.stage === o) $("terrain-meta").replaceChildren(el("div", { className: "warning small", textContent: e.message }));
    return;
  }
  if (state.stage !== o || !onTerrainStep()) return;
  terrain.look = looks.stages[o.label];
  terrain.lookFor = o;
  terrain.roadLooks = looks.road_looks;
  terrain.roadAuto = looks.road_auto || {};
  terrain.view = v;
  // the surfaces: Route's preview when it is this stage's, else read now (the first time matches it to OSM roads)
  terrain.preview = state.preview && state.preview.label === o.label ? state.preview : null;
  terrain.loadScenery(o); // its own calls: the rest does not wait for them
  if (nativeGround.label === o.label) nativeGround.load(o); // built since: its land cover map may be there now
  boxes.load(o); // the rally items Terrain shows (the legend's counts)
  if (v && terrain.part() === "props") rally.load(o);
  terrain.render(!keepView);
  $("terrain-views").hidden = false;
  terrain.applyShow();
  if (!terrain.preview) await terrain.loadPreview(o);
};

terrain.loadPreview = async function (o) {
  terrain.previewFor = o;
  $("terrain-surf-source").textContent = t("terrain.surf.reading");
  try {
    const p = await api("preview", o.label, state.opts);
    state.matched[o.label] = p.route;
    if (state.stage !== o) return;
    state.preview = p; // Route's too: the same stage, the same options
    terrain.preview = p;
  } catch (e) {
    if (state.stage === o) $("terrain-surf-source").textContent = e.message;
    return;
  } finally {
    if (terrain.previewFor === o) terrain.previewFor = null;
  }
  if (onTerrainStep()) terrain.render();
};

// the panel and the map from terrain.view / terrain.look
terrain.render = function (fit = false) {
  const o = state.stage;
  const v = terrain.view;
  const look = terrain.look;
  $("terrain-controls").hidden = false;
  terrain.renderSurfaces();
  for (const b of document.querySelectorAll("#terrain-paint input")) b.checked = !!look[b.dataset.kind];
  terrain.renderAdvanced(look);
  const built = v && v.built;
  const meta = [];
  if (look.error) meta.push(el("div", { className: "warning small", textContent: t("terrain.meta.unreadable", { error: look.error }) }));
  else if (!look.file) meta.push(el("div", { className: "muted", textContent: t("terrain.meta.noFile") }));
  else if (!built) meta.push(el("div", { className: "muted", textContent: t("terrain.meta.fetchFirst") }));
  else if (v.runs === null && terrain.byRules().length) {
    // an older stage file: kinds turned on, none placed: the build places them by the rules, not shown on the map
    const now = el("button", { textContent: t("terrain.meta.placeNow"), title: t("terrain.meta.placeNow.title") });
    now.onclick = () => terrain.generate(terrain.byRules());
    const names = terrain.byRules().map((k) => ROADSIDE[k].plural.toLowerCase()).join(", ");
    meta.push(el("div", { className: "warning small" }, `${t("terrain.meta.byRules", { names })} `, now));
  }
  $("terrain-meta").replaceChildren(...meta);
  $("terrain-generate").disabled = !built;
  terrain.renderRows();
  terrain.addButtons().forEach((b) => b.classList.toggle("disabled", !built || terrain.show === "3d"));
  terrain.renderList();
  terrain.renderDitch();
  terrain.renderScenery();
  nativeGround.render(o); // Ground look (native_ground.js)
  rally.render(); // the rally day (rally.js)
  terrain.draw();
  if (fit) {
    const pts = built ? v.line.lat.map((la, i) => [la, v.line.lon[i]]) : (o.trace || []).map(ll);
    if (pts.length > 1) map.fitBounds(L.latLngBounds(pts).pad(0.08));
  }
};

// --- the road's surfaces: the stretches of the route's surface placemarks (preview().surfaces) ---
terrain.categoryOf = (name) => {
  const s = state.info && state.info.surfaces.find((x) => x.name === name);
  return s ? s.category : "Gravel";
};
// [{km, to_km, surface}] along the route, from its start
terrain.stretches = function () {
  const p = terrain.preview;
  if (!p) return [];
  const cuts = [
    { km: 0, surface: p.surfaces.start, look: p.surfaces.start_look || null },
    ...p.surfaces.changes.map((c) => ({ km: c.km, surface: c.surface, look: c.look || null })),
  ];
  return cuts.map((c, i) => ({ ...c, to_km: i + 1 < cuts.length ? cuts[i + 1].km : p.route_km }));
};
// the surface kinds of the stretches, longest first: [{kind, km}]
terrain.kinds = function () {
  const by = {};
  for (const s of terrain.stretches()) {
    const k = terrain.categoryOf(s.surface);
    by[k] = (by[k] || 0) + Math.max(0, s.to_km - s.km);
  }
  return Object.entries(by)
    .map(([kind, km]) => ({ kind, km }))
    .sort((a, b) => b.km - a.km);
};
terrain.surfacePick = function (value) {
  const sel = el("select", { title: t("terrain.surf.pick.title") });
  // the road's surfaces first (the stock stages' roads, which take a look); the others apart: kerbs, rock, grass, deep
  // snow, ice, for short stretches, untested or not for a road (docs/stage-format.md)
  const all = (state.info && state.info.surfaces) || [];
  const road = all.filter((s) => s.looks && s.looks.length);
  const other = all.filter((s) => !(s.looks && s.looks.length));
  const about = (s) => t(`terrain.surf.about.${s.name}`, { defaultValue: (s.looks && s.looks.length) || s.category === "Snow" ? s.category : t("terrain.surf.about.other") });
  const group = (label, list) => el("optgroup", { label }, ...list.map((s) => el("option", { value: s.name, textContent: surfaceLabel(s.name), title: about(s) })));
  sel.append(group(t("terrain.surf.group.road"), road), group(t("terrain.surf.group.other"), other));
  sel.value = value;
  const now = all.find((s) => s.name === value);
  if (now) sel.title = `${now.name}: ${about(now)}\n\n${sel.title}`;
  return sel;
};
terrain.lookPick = roadLookSelect; // view.js
terrain.stretchName = (s) => [s.surface, s.look].filter(Boolean).join(" ");
terrain.renderSurfaces = function () {
  const p = terrain.preview;
  const list = $("terrain-surf-list");
  const can = !!p && !p.errors.length;
  // the loose stones' amount, where the road has any (export/pebbles.py: every gravel look, the dirt roads too, Alsace's asphalt)
  const stones = terrain.stretches().some((s) => (terrain.categoryOf(s.surface) === "Gravel" ? ["GravelFine", "GravelHard"].includes(s.surface) : /^alsace/.test(s.look || "")));
  $("terrain-stones").hidden = !can || !stones;
  $("terrain-stones-none").hidden = !can || stones;
  $("terrain-surf-detect").disabled = !can;
  $("terrain-surf-add").disabled = !can;
  if (!p) {
    list.replaceChildren();
    // still being read: say so in the language chosen (an error shown stays)
    if (terrain.previewFor && terrain.previewFor === state.stage) $("terrain-surf-source").textContent = t("terrain.surf.reading");
    return;
  }
  const from = {
    placemarks: t("terrain.surf.from.placemarks"),
    "--surface": t("terrain.surf.from.surface"),
    OSM: t("terrain.surf.from.osm"),
  };
  $("terrain-surf-source").textContent = p.errors.length ? p.errors.map((e) => e.text).join(" · ") : from[p.surfaces.source] || p.surfaces.source;
  const st = terrain.stretches();
  // the columns' heads: the surface is the physics (how the stretch drives), the look only how it is drawn
  // the × column's place, kept where there is no ×, so every row's menus are as wide
  const gap = () => el("button", { className: "icon", textContent: "×", disabled: true, style: "visibility:hidden" });
  const head = el(
    "li",
    { className: "head" },
    el("span", { className: "swatch", style: "visibility:hidden" }),
    el("span", { className: "km", textContent: "0.00–0.00 km", style: "visibility:hidden" }),
    el("span", { className: "col", textContent: t("terrain.surf.col.drives"), title: t("terrain.surf.col.drives.title") }),
    el("span", { className: "col", textContent: t("terrain.surf.col.looks"), title: t("terrain.surf.col.looks.title") }),
    gap(),
  );
  list.replaceChildren(
    head,
    ...st.map((s, i) => {
      const pick = terrain.surfacePick(s.surface);
      pick.onclick = (e) => e.stopPropagation();
      const lookOf = (surface) => (terrain.lookPick(surface, s.look).value || null); // kept when the new surface takes it
      pick.onchange = () =>
        terrain.setStretches(st.map((x, j) => (j === i ? { ...x, surface: pick.value, look: lookOf(pick.value) } : x)), `${km(s.km)}: ${pick.value}`);
      const lookSel = terrain.lookPick(s.surface, s.look);
      lookSel.onclick = (e) => e.stopPropagation();
      lookSel.onchange = () =>
        terrain.setStretches(st.map((x, j) => (j === i ? { ...x, look: lookSel.value || null } : x)), `${km(s.km)}: ${lookSel.value || t("terrain.surf.ownLook")}`);
      const items = [
        el("span", { className: "swatch", style: `background:${surfaceColor(s.surface)}` }),
        el("span", { className: "km", textContent: `${s.km.toFixed(2)}–${s.to_km.toFixed(2)} km` }),
        pick,
        lookSel,
      ];
      if (i) {
        const del = el("button", { className: "icon", textContent: "×", title: t("terrain.surf.remove.title") });
        del.onclick = (e) => {
          e.stopPropagation();
          terrain.setStretches(st.filter((_, j) => j !== i), t("terrain.surf.removed", { at: km(s.km) }));
        };
        items.push(del);
      } else {
        // the first stretch is the surface at the line start ([route] surface, look), not a change: it cannot go, only
        // change (a disabled button shows no title, so the span carries it)
        const first = gap();
        first.style.visibility = "";
        const why = t("terrain.surf.first.title");
        items.push(el("span", { title: why, onclick: (e) => e.stopPropagation() }, first));
      }
      const li = el("li", { title: t("terrain.surf.stretch.title", { name: terrain.stretchName(s), m: Math.round((s.to_km - s.km) * 1000) }) }, ...items);
      li.onclick = () => {
        const pts = terrain.routeBetween(s.km, s.to_km);
        if (pts.length > 1) map.fitBounds(L.latLngBounds(pts).pad(0.15));
      };
      return li;
    })
  );
};

// --- along the route (preview().route, its km as the marks') ---
terrain.cum = () => kmAlong(terrain.preview.route);
terrain.routeBetween = (a, b) => lineBetween(terrain.preview.route, a, b);
terrain.pointAtKm = (k) => pointAtKm(terrain.preview.route, k); // [lon, lat]
// km along the route of the nearest point to a map point
terrain.kmAt = function (latlng) {
  const r = terrain.preview.route;
  const cum = terrain.cum();
  const c = Math.cos((latlng.lat * Math.PI) / 180);
  let best = Infinity,
    at = 0;
  for (let i = 1; i < r.length; i++) {
    const ax = r[i - 1][0] * c,
      ay = r[i - 1][1],
      bx = r[i][0] * c,
      by = r[i][1];
    const px = latlng.lng * c,
      py = latlng.lat;
    const dx = bx - ax,
      dy = by - ay;
    const t = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy || 1)));
    const d = Math.hypot(ax + t * dx - px, ay + t * dy - py);
    if (d < best) {
      best = d;
      at = cum[i - 1] + t * (cum[i] - cum[i - 1]);
    }
  }
  return at;
};

// --- surface edits: the stretches become the stage's surface placemarks (set_marks, as 1 · Route's), Ctrl+Z undoes ---
// stretches: [{km, surface}], the first from the route's start. A placemark with a surface and nothing else is
// replaced; one that is also a timing point (start GravelHard) keeps its timing and loses the surface.
terrain.setStretches = async function (stretches, what) {
  const o = state.stage;
  const p = terrain.preview;
  if (!o || !p) return;
  // no change to the same surface and look
  const st = [...stretches]
    .sort((a, b) => a.km - b.km)
    .filter((s, i, a) => !i || terrain.stretchName(s) !== terrain.stretchName(a[i - 1]));
  const before = o.marks.map((m) => ({ name: m.name, lat: m.lat, lon: m.lon }));
  const ms = [];
  for (const m of o.marks) {
    if (m.surface && !m.timing) continue;
    ms.push({ name: m.surface ? markName(m.timing) : m.name, lat: m.lat, lon: m.lon });
  }
  st.forEach((s, i) => {
    const [lon, lat] = i ? terrain.pointAtKm(s.km) : p.route[0];
    ms.push({ name: markName(terrain.stretchName(s)), lon: +lon.toFixed(7), lat: +lat.toFixed(7) });
  });
  await terrain.commitMarks(o, ms, before, what);
};
terrain.commitMarks = async function (o, ms, before, what) {
  try {
    await api("set_marks", o.label, ms);
    if (before) (terrain.undo[o.label] = terrain.undo[o.label] || []).push({ marks: before });
    await refreshOutline(o);
    state.routeStale = true; // 1 · Route reads them again
    const p = await api("preview", o.label, state.opts);
    state.matched[o.label] = p.route;
    if (state.stage !== o) return;
    state.preview = terrain.preview = p;
    terrain.render();
    setStatus(t("terrain.surf.status", { stage: shown(o), what }));
  } catch (e) {
    reportError(e.message);
    terrain.render(); // a dragged change back where it was
  }
};
terrain.detect = function () {
  const p = terrain.preview;
  if (!p) return;
  const osm = [{ km: 0, surface: p.osm_surfaces.start }, ...p.osm_surfaces.changes.map((c) => ({ km: c.km, surface: c.surface }))];
  if (p.surfaces.source === "placemarks" && !confirm(t("terrain.surf.detect.confirm", { count: osm.length }))) return;
  terrain.setStretches(osm, t("terrain.surf.detected", { count: osm.length }));
};
// Add a change: a click on the road starts a new stretch there, of the other kind (tarmac after gravel, gravel after
// the rest); its surface is then picked in the list
terrain.startCut = function () {
  if (terrain.cutting) return terrain.cancelCut();
  terrain.cancelAdd(true);
  terrain.cutting = true;
  $("terrain-surf-add").classList.add("on");
  map.getContainer().style.cursor = "crosshair";
  map.on("click", terrain.cutClick);
  setStatus(t("terrain.surf.cut.status"));
};
terrain.cutClick = function (e) {
  const p = terrain.preview;
  const k = terrain.kmAt(e.latlng);
  terrain.cancelCut(true);
  if (k < 0.01 || k > p.route_km - 0.01) return setStatus(t("terrain.surf.cut.off"));
  const st = terrain.stretches();
  const here = st.find((s) => k >= s.km && k < s.to_km) || st[st.length - 1];
  const surface = terrain.categoryOf(here.surface) === "Tarmac" ? "GravelHard" : "TarmacSmooth";
  terrain.setStretches([...st, { km: k, surface }], t("terrain.surf.cut.added", { surface, at: km(k) }));
};
terrain.cancelCut = function (quiet = false) {
  if (!terrain.cutting) return;
  terrain.cutting = false;
  $("terrain-surf-add").classList.remove("on");
  map.off("click", terrain.cutClick);
  map.getContainer().style.cursor = "";
  if (!quiet) setStatus(t("terrain.surf.cut.cancel"));
};
// the stretches on the map, under the roadside: the route in each one's colour, each change a handle to drag along
// the road (right-click removes it)
terrain.drawSurfaces = function () {
  const p = terrain.preview;
  if (!p || !boxOn("surfaces")) return; // hidden: the legend's box
  const st = terrain.stretches();
  for (const s of st) {
    L.polyline(terrain.routeBetween(s.km, s.to_km), { color: surfaceColor(s.surface), weight: 9, opacity: 0.55 })
      .bindTooltip(`${terrain.stretchName(s)} · ${km(s.km)} – ${km(s.to_km)} (${Math.round((s.to_km - s.km) * 1000)} m)`, { sticky: true })
      .addTo(terrain.layer);
  }
  st.forEach((s, i) => {
    if (!i || terrain.part() !== "terrain") return; // the changes are moved in Terrain
    const mk = L.marker(ll(terrain.pointAtKm(s.km)), {
      draggable: true,
      icon: L.divIcon({ className: "surface-cut", html: `<span style="background:${surfaceColor(s.surface)}"></span>`, iconSize: [14, 14] }),
      title: t("terrain.surf.handle.title", { from: terrain.stretchName(st[i - 1]), to: terrain.stretchName(s), at: km(s.km) }),
      zIndexOffset: 500,
    }).addTo(terrain.layer);
    mk.on("dragend", () => {
      const k = terrain.kmAt(mk.getLatLng());
      const lo = st[i - 1].km + 0.01,
        hi = (i + 1 < st.length ? st[i + 1].km : p.route_km) - 0.01;
      if (k < lo || k > hi) {
        setStatus(t("terrain.surf.handle.far"));
        return terrain.draw();
      }
      terrain.setStretches(st.map((x, j) => (j === i ? { ...x, km: k } : x)), t("terrain.surf.moved", { surface: s.surface, at: km(k) }));
    });
    mk.on("contextmenu", (e) => {
      L.DomEvent.preventDefault(e.originalEvent);
      terrain.setStretches(st.filter((_, j) => j !== i), t("terrain.surf.removed", { at: km(s.km) }));
    });
  });
};

// the map's Roadside tools (view.js), one per kind, with a picture of it on the mouse over
terrain.addButtons = () => [...document.querySelectorAll(".map-tools a[data-add]")];
// Drawn to one scale, 1 m = 20 px: the road's top at y 58 (its edge at x 72, the ground beyond from y 62), and a
// person 1.75 m tall standing on the road beside it (PERSON). Ditches, walls, parapets, guardrails and rockfaces in
// cross-section (the road on the left); the line props seen from the road, beyond the verge.
const ROAD = '<path class="r" d="M0 58h72v4H0z"/>';
const FLAT = '<path class="g" d="M0 62h160v28H0z"/>';
const PERSON = (x) =>
  `<g class="p"><circle cx="${x}" cy="26.5" r="3.4"/><rect x="${x - 4.5}" y="31" width="9" height="13" rx="3"/>` +
  `<rect x="${x - 6.6}" y="32" width="2.3" height="12" rx="1.1"/><rect x="${x + 4.3}" y="32" width="2.3" height="12" rx="1.1"/>` +
  `<rect x="${x - 4}" y="43" width="3.5" height="15" rx="1.2"/><rect x="${x + 0.5}" y="43" width="3.5" height="15" rx="1.2"/></g>` +
  `<text class="pl" x="${x}" y="20" text-anchor="middle">1.75 m</text>`;
// a picture's person: smaller beside what is drawn smaller to fit (a third entry: its scale, rally_kinds.js RP_CAR)
const personBeside = (kind) => {
  const k = ROADSIDE_PICTURE[kind]?.[2];
  return k ? `<g class="small" transform="translate(28 58) scale(${k}) translate(0 -58)">${PERSON(0)}</g>` : PERSON(40);
};
const posts = (x0, x1, step, top, w, cls) => {
  let d = "";
  for (let x = x0; x <= x1 + 0.1; x += step) d += `M${x - w / 2} ${top}h${w}v${62 - top}h${-w}z`;
  return `<path class="${cls}" d="${d}"/>`;
};
// [text, svg]: the text in the language chosen (pictureText: terrain.picture.<kind>), the rally day's from rally_kinds.js
const ROADSIDE_PICTURE = {
  ...RALLY_PICTURE,
  guardrail: [null,
    '<path class="g" d="M0 62h86l46 26h28v2H0z"/>' + ROAD + '<path class="k" d="M81 47v19"/><path class="m" d="M75 47h5v6h-5z"/>'],
  ditch: [null,
    '<path class="g" d="M0 62h74l8 10h6l8-10 16-3 48-25v56H0z"/>' + ROAD + '<path class="w" d="M76 64.5l6 7.5h6l6-7.5-2 0-5 5.5h-4l-5-5.5z"/>'],
  wall: [null,
    '<path class="g" d="M0 62h160v28H0zM92 22l68-14v54H92z"/>' + ROAD +
    '<path class="s" d="M82 22h10v40H82z"/><path class="k" d="M82 32h10M82 42h10M82 52h10M87 22v10M85 32v10M89 42v10M87 52v10"/>'],
  parapet: [null,
    '<path class="g" d="M0 62h86l16 26H0z"/>' + ROAD + '<path class="s" d="M74 50h10v12H74z"/><path class="k" d="M74 56h10M79 50v6"/>' +
    '<path class="sea" d="M102 80c10-4 20 4 30 0s20 4 28 0v10h-58z"/>'],
  rockface: [null,
    FLAT + '<path class="rock" d="M108 62l8-36 18-12 26-4v52z"/>' + ROAD + '<path class="b" d="M78 62l3-10 9-3 7 5 2 8zM96 62l5-14 10 2 4 12z"/>'],
  wire_fence: [null,
    FLAT + ROAD + '<svg x="86" y="29" width="74" height="33"><path class="n" d="' + // a nested svg clips the mesh
    Array.from({ length: 19 }, (_, i) => `M${(i - 6) * 6} 33l33 -33M${i * 6} 33l-33 -33`).join("") +
    'M0 0h74"/></svg>' + posts(86, 160, 40, 29, 1.6, "fp")],
  wooden_fence: [null,
    FLAT + ROAD + '<path class="wood" d="M86 41.5l74 -1.5v3l-74 1.5zM86 51.5l74 -1v3l-74 1z"/>' + posts(88, 160, 60, 38, 3, "wood")],
  barbed_net: [null, // square netting 0.32-1.1 m, one barbed strand on top at 1.22 m, posts 0.98 m every 4 m
    FLAT + ROAD + '<svg x="88" y="40" width="72" height="16"><path class="n" d="' +
    Array.from({ length: 7 }, (_, i) => `M0 ${0.5 + i * 2.5}h72`).join("") +
    Array.from({ length: 25 }, (_, i) => `M${i * 3} 0v16`).join("") + '"/></svg>' +
    '<path class="n" d="M88 38.3h72' + Array.from({ length: 12 }, (_, i) => `M${90 + i * 6} 37v2.6`).join("") + '"/>' +
    posts(88, 160, 72, 43, 2.4, "wood")],
  crowd_barrier_line: [null,
    FLAT + ROAD + '<path class="bar" d="' +
    [86, 128].map((x) => `M${x} 61v-19q0-2 2-2h36q2 0 2 2v19M${x} 59h40` +
      Array.from({ length: 13 }, (_, i) => `M${x + 3 + i * 3} 42v17`).join("") + `M${x - 3} 62h6M${x + 37} 62h6`).join("") + '"/>'],
  tape_line: [null, RALLY_PICTURE.tape[1]],
  // three wires, barbed, tied to the tops of two crooked branches (1.2 m) and sagging a little between
  barbed_wire: [null,
    FLAT + ROAD + '<path class="wood" d="M88 62l1.5-8-1-8 1.2-8h2.2l-.8 8 1 8-1.6 8zM148 62l-1.2-7 1.4-9-1-8h2.2l1 8-1.4 9 1.2 7z"/>' +
    '<path class="bw" d="' + [40.5, 46, 51].map((y) => `M90 ${y}Q120 ${y + 1.5} 150 ${y}` +
      Array.from({ length: 8 }, (_, i) => { const x = 95 + i * 7, u = (x - 90) / 60, z = y + 3 * u * (1 - u); return `M${x - 1} ${z - 1}l2 2M${x + 1} ${z - 1}l-2 2`; }).join("")).join("") + '"/>'],
  // orange netting 0.2-1 m high, hanging a little, between two wooden stakes 6 m apart
  safety_net: [null,
    FLAT + ROAD + '<svg x="90" y="40" width="68" height="20"><path class="sn" d="' +
    Array.from({ length: 23 }, (_, i) => `M${(i - 6) * 4} 20l8 -20M${i * 4} 20l-8 -20`).join("") +
    '"/></svg><path class="sn-edge" d="M90 41.5Q124 43.5 158 41.5M90 57.5Q124 59.5 158 57.5"/>' + posts(90, 158, 68, 41, 2, "wood")],
};
// The newer tree families use the closest stock tree illustration in the picker.
// This is preview art only; the selected kind and its game asset remain unchanged.
const TREE_PICTURE_FALLBACKS = {
  tree_blackmaple: "tree_broadleaf",
  tree_blackpine: "tree_conifer",
  tree_cypress_wild: "tree_cypress",
  tree_larch: "tree_conifer",
  tree_silverbirch: "tree_broadleaf",
  tree_spruce: "tree_conifer",
  tree_spruce_monte_carlo: "tree_conifer",
  tree_spruce_sweden: "tree_conifer",
  tree_spruce_wales: "tree_conifer",
  tree_aleppo_pine: "tree_conifer",
  tree_fig: "tree_broadleaf",
  tree_smoketree: "tree_broadleaf",
};
for (const [kind, fallback] of Object.entries(TREE_PICTURE_FALLBACKS)) {
  const picture = ROADSIDE_PICTURE[fallback];
  if (TREES[kind] && picture) ROADSIDE_PICTURE[kind] = picture;
}
const pictureText = (kind) => ROADSIDE_PICTURE[kind]?.[0] ?? t(`terrain.picture.${kind}`);
// the map's Roadside tools' cards, filled as the mouse comes over (in the language chosen then)
for (const b of terrain.addButtons().filter((x) => !x.dataset.set)) {
  const kind = b.dataset.add;
  const card = el("span", { className: "tool-card" });
  b.addEventListener("mouseenter", () => {
    card.innerHTML = `<b>${ROADSIDE[kind].name}</b><svg viewBox="0 0 160 90">${ROADSIDE_PICTURE[kind]?.[1] ?? ""}${personBeside(kind)}</svg><span>${t("terrain.card.tool", { text: pictureText(kind) })}</span>`;
  });
  b.append(card);
}

// the same picture beside a row's icon in the panel, on the mouse over: fixed, as the panel clips what leaves it
terrain.rowCard = el("div", { className: "tool-card roadside-card", hidden: true });
document.body.append(terrain.rowCard);
terrain.showRowCard = function (kind, at) {
  const art = ROADSIDE_PICTURE[kind]?.[1] ?? "";
  const card = terrain.rowCard;
  card.innerHTML = `<b>${ROADSIDE[kind].plural}</b><svg viewBox="0 0 160 90">${art}${personBeside(kind)}</svg><span>${t("terrain.card.row", { text: pictureText(kind) })}</span>`;
  terrain.placeRowCard(at);
};
// over a split button's ▾: what it opens, its category and the kinds in it
terrain.showSetCard = function (set, at) {
  const kinds = set.kinds.map((k) => `<div>${toolIcon(k)}<span>${ROADSIDE[k].name}</span></div>`).join("");
  terrain.rowCard.innerHTML = `<b>${set.name}</b><div class="set-kinds">${kinds}</div><span class="muted">${t("terrain.set.caret.card")}</span>`;
  terrain.placeRowCard(at);
};
terrain.placeRowCard = function (at) {
  const card = terrain.rowCard;
  card.hidden = false;
  const r = at.getBoundingClientRect();
  card.style.left = `${r.right + 10}px`;
  card.style.top = `${Math.max(6, Math.min(r.top - 6, innerHeight - card.offsetHeight - 6))}px`;
};

// --- Props' split buttons (view.js PROP_SETS): the button places the kind used last (kept from session to session),
// ▾ opens the set's picker: its kinds (the recent ones first), each with its picture on the mouse over ---
const PROP_LAST = "acrmg.props.last.";
const PROP_MODEL = "acrmg.props.model.";
const PROP_RECENT = "acrmg.props.recent.";
const PROP_SEARCH_FROM = 9;
const toolIcon = (kind) => `<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${ICONS[kind]}</svg>`;
const stored = (key, fallback) => {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? fallback;
  } catch {
    return fallback;
  }
};
// Preserve saved roadside selections from the former combined Road lines picker.
const ROAD_TAPE_KINDS = ["tape_line", "barbed_wire", "safety_net"];
const legacyRoadKind = stored(PROP_LAST + "road-lines", null);
const legacyRoadSet = legacyRoadKind === "crowd_barrier_line"
  ? "road-barriers"
  : ROAD_TAPE_KINDS.includes(legacyRoadKind) ? "road-tapes" : null;
if (legacyRoadSet && !stored(PROP_LAST + legacyRoadSet, null)) {
  localStorage.setItem(PROP_LAST + legacyRoadSet, JSON.stringify(legacyRoadKind));
}
// The tool button keeps the last category and exact mesh separately, preserving old localStorage entries.
terrain.setKind = function (set, kind, model = null) {
  const b = document.getElementById(`tool-set-${set.id}`);
  if (!b) return;
  b.dataset.add = kind;
  b.dataset.model = model || "";
  const cat = RALLY_CATEGORIES[rallyCategory(kind)];
  b.innerHTML = `${toolIcon(kind)}${cat ? `<span class="strip" style="background:${cat.color}"></span>` : ""}<span class="caret">▾</span>`;
};
terrain.setKindTitle = function (set) {
  const b = document.getElementById(`tool-set-${set.id}`);
  if (!b) return;
  const model = b.dataset.model ? ` · ${b.dataset.model}` : "";
  b.title = `${t("terrain.set.title", { set: set.name, kind: ROADSIDE[b.dataset.add].name })}${model}`;
  const caret = b.querySelector(".caret");
  if (caret) caret.title = "";
};
for (const set of PROP_SETS.filter((s) => s.kinds.length)) {
  const savedKind = stored(PROP_LAST + set.id, null);
  const kind = set.kinds.includes(savedKind) ? savedKind : set.kinds[0];
  terrain.setKind(set, kind, stored(PROP_MODEL + set.id, null));
  const b = document.getElementById(`tool-set-${set.id}`);
  b.addEventListener("mouseenter", () => terrain.setKindTitle(set));
  b.addEventListener("mouseover", (e) => {
    if (!terrain.picker.hidden) return;
    if (set.kinds.length > 1 && e.target.closest(".caret")) terrain.showSetCard(set, b);
    else terrain.showRowCard(b.dataset.add, b);
  });
  b.addEventListener("mouseleave", () => (terrain.rowCard.hidden = true));
}
terrain.picker = el("div", { className: "prop-picker", hidden: true });
document.body.append(terrain.picker);
terrain.closePicker = function () {
  terrain.picker.hidden = true;
  terrain.rowCard.hidden = true;
  document.removeEventListener("mousedown", terrain.pickerAway, true);
  document.removeEventListener("keydown", terrain.pickerKeydown, true);
};
terrain.pickerKeydown = (e) => {
  if (e.key !== "Escape" || terrain.picker.hidden) return;
  e.preventDefault();
  e.stopPropagation();
  terrain.closePicker();
};
terrain.pickerAway = (e) => {
  if (!terrain.picker.contains(e.target) && !e.target.closest(".caret")) terrain.closePicker();
};
// A picked item records both its public kind and its exact game mesh. A null mesh means the legacy auto choice.
terrain.pickKind = function (set, kind, model = null) {
  terrain.closePicker();
  terrain.setKind(set, kind, model);
  terrain.setKindTitle(set);
  localStorage.setItem(PROP_LAST + set.id, JSON.stringify(kind));
  if (model) localStorage.setItem(PROP_MODEL + set.id, JSON.stringify(model));
  else localStorage.removeItem(PROP_MODEL + set.id);
  localStorage.setItem(PROP_RECENT + set.id, JSON.stringify([kind, ...stored(PROP_RECENT + set.id, []).filter((k) => k !== kind)].slice(0, 6)));
  terrain.startAdd(kind, model);
};

const meshItems = (kind, models, labelPrefix = "") => [
  { kind, model: null, label: "Auto / game default" },
  ...models.map((model) => ({ kind, model, label: labelPrefix ? `${labelPrefix}${model}` : model })),
];
// Two-stage browser: column one is a manageable family/region, column two only materializes the chosen family's models.
// Rally groups without model variants keep the existing single-list picker; only real multi-model groups cascade.
terrain.pickerGroups = function (set) {
  if (set.id === "trees") {
    const groups = [];
    for (const [key, spec] of Object.entries(TREES)) {
      if (spec.patch || spec.kind === "bush") continue;
      const models = planting.modelsFor(spec.kind);
      groups.push({ id: key, name: spec.name, items: meshItems(key, models) });
    }
    groups.push({
      id: "bushes", name: "Bushes",
      items: meshItems("tree_bush", planting.modelsFor("bush")),
    });
    const cover = planting.catalog?.cover_models || [];
    const inCatalog = (names) => names.filter((name) => cover.includes(name));
    const coverGroups = [
      { id: "green-grass", name: "Green grass", kind: "tree_grass",
        models: ["FieldGrass_01", "FieldGrass_02", "WildGrass01", "WildGrass02", "Ribwort_01", "GrassClump_01", "GrassTall_01"] },
      { id: "tall-grass", name: "Tall grass", kind: "tree_tall_grass", models: ["HighGrass_01", "Drygrass07"] },
      { id: "dry-grass", name: "Dry grass", kind: "tree_dry_grass",
        models: ["Drygrass04", "Drygrass05", "DryStrawGrass_01", "WildGrass03", "WildGrass05"] },
      { id: "flowers", name: "Flowers & low plants", kind: "tree_grass",
        models: ["Starwort_01", "Flowerplant01", "Willow_01", "WillowFlower_01", "WillowFlower_02", "BareBushSweden_02", "Sorrel_01", "BroomCreeper01", "BroomCreeper02", "BroomCreeper04"] },
      { id: "forest-floor", name: "Forest floor & debris", kind: "tree_grass",
        models: ["Dead_Leaves_01", "Dead_Leaves_02", "PlantDebri_01", "PlantDebri_02", "BranchDebri_01", "BranchDebri_03", "SpruceDebriSweden_01", "SpruceDebriSweden_02"] },
    ];
    const assignedCover = new Set();
    for (const group of coverGroups) {
      const models = inCatalog(group.models);
      models.forEach((name) => assignedCover.add(name));
      if (models.length) groups.push({ id: group.id, name: group.name, items: meshItems(group.kind, models) });
    }
    // Never hide a measured game mesh just because it was added after this menu's named families.
    // All remaining GROUND_COVER assets are valid for the generic grass/low-plant patch.
    const otherCover = cover.filter((name) => !assignedCover.has(name));
    if (otherCover.length) {
      groups.push({ id: "other-cover", name: "Other ground cover", items: meshItems("tree_grass", otherCover) });
    }
    const gravel = planting.catalog?.gravel_models || [];
    const stones = planting.catalog?.stone_models || [];
    if (gravel.length) groups.push({ id: "gravel", name: "Gravel & pebbles", items: meshItems("tree_gravel", gravel) });
    if (stones.length) groups.push({ id: "stones", name: "Loose stones", items: meshItems("tree_stones", stones) });
    return groups.filter((g) => g.items.length);
  }
  if (set.id === "scenery") {
    const models = rally.data?.models || {};
    const houses = Object.keys(models.house || {});
    const regions = [
      { id: "sweden", name: "Sweden", prefix: ["SweVar"] },
      { id: "france", name: "France / Alsace", prefix: ["FraSav"] },
      { id: "greece", name: "Greece", prefix: ["GreLou", "GreTar"] },
      { id: "monte-carlo", name: "Monte Carlo", prefix: ["MonBol", "MonCol", "MonSis"] },
      { id: "italy", name: "Italy / Livigno", prefix: ["ItaLiv"] },
      { id: "wales", name: "Wales", prefix: ["WalCom"] },
    ];
    const groups = regions.map((region) => ({
      id: region.id, name: region.name,
      items: houses.filter((name) => region.prefix.some((prefix) => name.startsWith(prefix)))
        .map((model) => ({ kind: "house", model, label: model })),
    })).filter((g) => g.items.length);
    const legacy = houses.filter((name) => !/^(SweVar|FraSav|GreLou|GreTar|MonBol|MonCol|MonSis|ItaLiv|WalCom)/.test(name));
    if (legacy.length) groups.push({ id: "legacy-houses", name: "Existing house presets",
      items: legacy.map((model) => ({ kind: "house", model, label: model })) });
    for (const [kind, id, name] of [
      ["arch", "gantries", "Rally gantries"],
      ["boulder", "boulders", "Large boulders"],
      ["fallen_branch", "branches", "Fallen branches"],
    ]) {
      const options = Object.keys(models[kind] || {}).map((model) => ({ kind, model, label: model }));
      if (options.length) groups.push({ id, name, items: options });
    }
    return groups.length ? groups : null;
  }
  // Other rally categories can also have exact game model variants (vehicles, signs, and course markers).
  // Only make a second pane when the selected category actually has model choices.
  if (set.cat && rally.data?.models) {
    const modelCatalog = rally.data.models;
    const groups = set.kinds
      .map((kind) => {
        const models = Object.keys(modelCatalog[kind] || {});
        return models.length
          ? { id: kind, name: ROADSIDE[kind].name, items: meshItems(kind, models) }
          : null;
      })
      .filter(Boolean);
    // Course marking also has a single-mesh tool (corner_cut) with no selectable model variants.
    // Keep it visible alongside the model-driven signs instead of filtering it out of the picker.
    if (set.id === "course") {
      const simple = set.kinds.filter((kind) => !Object.keys(modelCatalog[kind] || {}).length);
      if (simple.length) {
        groups.push({
          id: "other-course-marking",
          name: "Other course marking",
          items: simple.map((kind) => ({ kind, model: null, label: ROADSIDE[kind].name })),
        });
      }
    }
    if (groups.length) return groups;
  }
  return null;
};
terrain.openPicker = function (set, at) {
  const p = terrain.picker;
  if (!p.hidden) return terrain.closePicker();
  terrain.rowCard.hidden = true;
  const how = t(`terrain.picker.${set.how}`);
  const item = (entry) => {
    const kind = typeof entry === "string" ? entry : entry.kind;
    const model = typeof entry === "string" ? null : entry.model || null;
    const label = typeof entry === "string" ? ROADSIDE[kind].name : entry.label;
    const b = el("button", { className: "prop-item", title: model || pictureText(kind) });
    b.innerHTML = `${toolIcon(kind)}<span>${label}</span>`;
    b.onclick = () => terrain.pickKind(set, kind, model);
    return b;
  };
  const groups = terrain.pickerGroups(set);
  const parts = [el("div", { className: "prop-head" }, el("b", { textContent: set.name }), el("span", { className: "muted small", textContent: how }))];
  if (groups) {
    let active = groups[0];
    const columns = el("div", { className: "prop-columns" });
    const categories = el("div", { className: "prop-categories" });
    const models = el("div", { className: "prop-models" });
    const search = el("input", { type: "search", placeholder: t("terrain.picker.search"), spellcheck: false });
    const fillModels = (q = "") => {
      const hit = active.items.filter((entry) => entry.label.toLowerCase().includes(q.toLowerCase()));
      models.replaceChildren(...(hit.length ? hit.map(item) : [el("div", { className: "muted small", textContent: t("terrain.picker.none") })]));
    };
    for (const group of groups) {
      const button = el("button", { className: "prop-category", textContent: group.name });
      button.onclick = () => {
        active = group;
        categories.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === button));
        search.value = "";
        fillModels();
      };
      categories.append(button);
    }
    categories.firstElementChild?.classList.add("on");
    search.oninput = () => fillModels(search.value);
    fillModels();
    columns.append(categories, el("div", { className: "prop-model-column" }, search, models));
    parts.push(columns);
  } else {
    const list = el("div", { className: "prop-list" });
    const fill = (q = "") => {
      const hit = set.kinds.filter((k) => ROADSIDE[k].name.toLowerCase().includes(q.toLowerCase()));
      list.replaceChildren(...(hit.length ? hit.map(item) : [el("div", { className: "muted small", textContent: t("terrain.picker.none") })]));
    };
    if (set.kinds.length >= PROP_SEARCH_FROM) {
      const q = el("input", { type: "search", placeholder: t("terrain.picker.search"), spellcheck: false });
      q.oninput = () => fill(q.value);
      parts.push(q);
    }
    const recent = stored(PROP_RECENT + set.id, []).filter((k) => set.kinds.includes(k));
    if (recent.length && set.kinds.length >= PROP_SEARCH_FROM) {
      parts.push(el("div", { className: "prop-sub", textContent: t("terrain.picker.recent") }),
        el("div", { className: "prop-list" }, ...recent.map(item)),
        el("div", { className: "prop-sub", textContent: t("terrain.picker.all") }));
    }
    fill();
    parts.push(list);
  }
  p.replaceChildren(...parts);
  p.hidden = false;
  const r = at.getBoundingClientRect();
  const width = Math.min(p.offsetWidth, innerWidth - 16);
  const right = r.right + 8;
  p.style.left = `${right + width > innerWidth ? Math.max(8, r.left - width - 8) : right}px`;
  p.style.top = `${Math.max(6, Math.min(r.top, innerHeight - p.offsetHeight - 6))}px`;
  const q = p.querySelector("input");
  if (q) q.focus();
  document.addEventListener("mousedown", terrain.pickerAway, true);
  document.addEventListener("keydown", terrain.pickerKeydown, true);
};

// the kinds an older stage file has the build place by the rules (turned on, none placed)
terrain.byRules = () => {
  const v = terrain.view;
  const look = terrain.look || {};
  return v && v.runs === null ? ROADSIDE_ORDER.filter((k) => look[ROADSIDE[k].key]) : [];
};

// one row per kind: its icon (its picture on the mouse over), how many are on the map and how long, Place by terrain, Clear (adding one by hand:
// the map's Roadside tools)
terrain.renderRows = function () {
  const box = $("roadside-rows");
  terrain.rowCard.hidden = true;
  const v = terrain.view;
  const built = v && v.built;
  const runs = v && v.runs ? v.runs.filter((r) => r.from_m !== null) : [];
  box.replaceChildren(
    ...terrain.kindsHere().map((kind) => {
      const d = ROADSIDE[kind];
      const mine = runs.filter((r) => r.kind === kind);
      const m = mine.reduce((a, r) => a + (r.to_m - r.from_m), 0);
      const pic = el("span", { className: "roadside-icon" });
      pic.innerHTML = `<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${ICONS[kind]}</svg>`;
      pic.onmouseenter = () => terrain.showRowCard(kind, pic);
      pic.onmouseleave = () => (terrain.rowCard.hidden = true);
      const place = el("button", { textContent: t("terrain.row.place"), disabled: !built, hidden: !byRule(kind), title: t("terrain.row.place.title", { kinds: d.plural }) });
      place.onclick = () => terrain.generate([kind]);
      const clear = el("button", { textContent: t("terrain.row.clear"), title: t("terrain.row.clear.title", { kind: d.name.toLowerCase() }), hidden: !mine.length });
      clear.onclick = () => terrain.clear(kind);
      return el(
        "div",
        { className: "roadside-row" },
        pic,
        el("span", { className: "roadside-name" }, el("b", { textContent: d.plural }), el("span", { className: "muted small", textContent: mine.length ? `${mine.length} · ${Math.round(m)} m` : t("terrain.row.none") })),
        el("span", { className: "roadside-acts" }, place, clear)
      );
    })
  );
};

// the runs listed by kind: count and length; a click shows the run, × removes it
terrain.renderList = function () {
  const list = $("terrain-list");
  list.replaceChildren();
  const v = terrain.view;
  if (!v || !v.runs) return;
  const runs = v.runs.filter((r) => r.from_m !== null && terrain.here(r.kind));
  $("terrain-list-sum").textContent = `· ${runs.length}`;
  for (const r of [...runs].sort((a, b) => a.from_m - b.from_m)) {
    const kind = ROADSIDE[r.kind];
    const del = el("button", { className: "icon", textContent: "×", title: t("terrain.list.remove.title") });
    del.onclick = (e) => {
      e.stopPropagation();
      terrain.remove(r.i);
    };
    const li = el(
      "li",
      {
        title: t(r.kind === "ditch" ? "terrain.list.show.ditch" : "terrain.list.show"),
        className: terrain.picked === r.i || terrain.hl === r.i ? "sel" : "",
      },
      el("span", { className: "swatch", style: `background:${terrain.colour(r)};border-color:${kind.casing}` }),
      el("span", { className: "km", textContent: km(r.from_m / 1000) }),
      el("span", { textContent: `${kind.name}, ${terrain.sideName(r.side)} · ${Math.round(r.to_m - r.from_m)} m${terrain.ditchText(r)}` }),
      del
    );
    li.onclick = () => {
      const pts = terrain.offsetLine(r.kind, r.side, r.from_m, r.to_m, r.offset_m);
      if (pts.length) map.fitBounds(L.latLngBounds(pts).pad(0.6), { maxZoom: 18 });
      terrain.hl = r.i;
      if (r.kind === "ditch") terrain.pick(r.i, pts.length ? pts[Math.floor(pts.length / 2)] : null);
      else {
        terrain.picked = null;
        terrain.renderDitch();
        terrain.renderList();
        terrain.draw();
        if (terrain.gap.of(r)) terrain.gap.open(r.i);
      }
    };
    list.append(li);
  }
};

// --- geometry along the built centre line ---
terrain.index = function (m) {
  const a = terrain.view.line.m;
  let lo = 0,
    hi = a.length - 1;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (a[mid] < m) lo = mid + 1;
    else hi = mid;
  }
  return lo;
};
// the run's line beside the road: the centre line from a to b moved out to the road edge plus the kind's offset
// (off: the run's own offset_m, when it has one)
terrain.offsetLine = (kind, side, a, b, off) => terrain.offsetLineOf(terrain.view, kind, side, a, b, off);
// the same on another roadside view (v: roadside_view's; the Pacenotes step draws the props from one of its own)
terrain.offsetLineOf = function (v, kind, side, a, b, off = null) {
  const L_ = v.line;
  if (off == null) off = v.offsets[kind];
  const sg = side === "left" ? 1 : -1;
  const at = (m) => {
    let lo = 0,
      hi = L_.m.length - 1;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (L_.m[mid] < m) lo = mid + 1;
      else hi = mid;
    }
    return lo;
  };
  const i0 = at(a),
    i1 = Math.max(at(b), i0 + 1);
  const out = [];
  for (let i = i0; i <= Math.min(i1, L_.m.length - 1); i++) {
    const j0 = Math.max(i - 1, 0),
      j1 = Math.min(i + 1, L_.m.length - 1);
    const c = Math.cos((L_.lat[i] * Math.PI) / 180);
    const dx = (L_.lon[j1] - L_.lon[j0]) * c,
      dy = L_.lat[j1] - L_.lat[j0];
    const len = Math.hypot(dx, dy) || 1;
    const d = (sg * ((sg > 0 ? L_.left_m : L_.right_m)[i] + off)) / 111320; // degrees of latitude
    out.push([L_.lat[i] + (dx / len) * d, L_.lon[i] - ((dy / len) * d) / c]);
  }
  return out;
};
// the nearest centre-line point to a map point, and which side of the road it is on
terrain.at = function (latlng) {
  const L_ = terrain.view.line;
  const across = Math.cos((latlng.lat * Math.PI) / 180);
  let i = 0,
    least = Infinity;
  for (let k = 0; k < L_.lat.length; k++) {
    const y = L_.lat[k] - latlng.lat,
      x = (L_.lon[k] - latlng.lng) * across;
    const d = x * x + y * y;
    if (d < least) [i, least] = [k, d];
  }
  const j = Math.min(i + 1, L_.m.length - 1),
    h = j === i ? Math.max(i - 1, 0) : i;
  const c = Math.cos((L_.lat[i] * Math.PI) / 180);
  const dx = (L_.lon[j] - L_.lon[h]) * c,
    dy = L_.lat[j] - L_.lat[h];
  const px = (latlng.lng - L_.lon[i]) * c,
    py = latlng.lat - L_.lat[i];
  return { i, side: dx * py - dy * px > 0 ? "left" : "right", away: map.distance(latlng, [L_.lat[i], L_.lon[i]]) };
};
terrain.pointAt = (i) => [terrain.view.line.lon[i], terrain.view.line.lat[i]];
// a run's side ("left", "right": the stage file's) as shown
terrain.sideName = (side) => t(`terrain.side.${side}`, { defaultValue: side });

// --- the map ---
// the stage's side roads, to see where the roadside meets them (read only: they are edited in Route); the legend's
// box shows or hides them (boxes.js)
terrain.drawSideRoads = function () {
  const sr = terrain.preview && terrain.preview.side_roads;
  if (!sr || !sr.roads.length) return;
  if (boxOn("side"))
    for (const r of sr.roads) {
      const pts = r.coords.map(ll);
      L.polyline(pts, { color: SIDE_COLOR, weight: 7, opacity: 0.9, interactive: false }).addTo(terrain.layer);
      L.polyline(pts, { color: r.surface ? surfaceColor(r.surface) : SIDE_COLOR, weight: 3.5, opacity: 1 })
        .bindTooltip(t("terrain.sideRoad.tip", { name: r.name || t("terrain.sideRoad.noName"), surface: r.surface || t("terrain.sideRoad.noSurface") }), { sticky: true })
        .addTo(terrain.layer);
    }
};
// the map's legend in Terrain and Props: the map's boxes (boxes.js), when there are any; under the Stage IR's rows
// (drawIr) or the land cover's (landCover) while that view shows
terrain.legend = function () {
  if (!onTerrainStep(state.stepNo)) return;
  if (!map.hasLayer(lidarLayers.ir)) legendRows = landCover.rows();
  fillLegend();
  $("legend").hidden = !$("legend").children.length || terrain.on3d;
};

terrain.draw = function () {
  terrain.layer.clearLayers();
  terrain.gap.check();
  $("legend").hidden = true;
  const o = state.stage;
  const v = terrain.view;
  terrain.drawSideRoads(); // under the road's own lines
  terrain.legend();
  terrain.drawSurfaces();
  boxes.drawTiming(terrain.layer);
  if (!v || !v.built) {
    if (o && o.trace) L.polyline(o.trace.map(ll), { color: stageColor(o), weight: 3, opacity: 0.9, interactive: false }).addTo(terrain.layer);
    return;
  }
  const line = v.line.lat.map((la, i) => [la, v.line.lon[i]]);
  // Props with a variant picked (the list under the stage): its road, the rest faded, and the runs all outside it (#530)
  const span = terrain.part() === "props" ? variants.span(v.line) : null;
  L.polyline(line, { color: stageColor(o), weight: 3, opacity: span ? 0.3 : 0.8, interactive: false }).addTo(terrain.layer);
  if (span) {
    variants.wash(terrain.layer, line, terrain.index(span.a), terrain.index(span.b));
    const part = line.slice(terrain.index(span.a), terrain.index(span.b) + 1);
    L.polyline(part, { color: "#fff", weight: 7, opacity: 0.8, interactive: false }).addTo(terrain.layer);
    L.polyline(part, { color: VARIANT_COLOR, weight: 4, opacity: 0.8, interactive: false }).addTo(terrain.layer);
  }
  for (const r of v.runs || []) {
    if (r.from_m === null || r.off_road) continue;
    if (PART_KINDS.props.includes(r.kind) && !boxOn("props")) continue; // hidden: the legend's box
    const kind = ROADSIDE[r.kind];
    const pts = terrain.offsetLine(r.kind, r.side, r.from_m, r.to_m, r.offset_m);
    // the other step's, or outside the variant's road: drawn faintly, edited there (or with the full stage picked)
    if (!terrain.here(r.kind) || (span && (r.to_m < span.a || r.from_m > span.b))) {
      // the other step's: drawn faintly, to see what it keeps clear of; edited there
      L.polyline(pts, { color: kind.casing, weight: 5, opacity: 0.3, interactive: false }).addTo(terrain.layer);
      L.polyline(pts, { color: terrain.colour(r), weight: 3, opacity: 0.35, interactive: false }).addTo(terrain.layer);
      continue;
    }
    const style = { opacity: 1 }; // every run on the map is built
    if (terrain.hl === r.i) L.polyline(pts, { color: "#ffd400", weight: 16, opacity: 0.6, interactive: false }).addTo(terrain.layer); // picked
    L.polyline(pts, { color: kind.casing, weight: 7, ...style, interactive: false }).addTo(terrain.layer);
    const picked = terrain.picked === r.i;
    const pl = L.polyline(pts, { color: terrain.colour(r), weight: picked ? 6 : 4, ...style, ...terrain.dash(r) })
      .bindTooltip(
        `${kind.name}, ${terrain.sideName(r.side)} · ${km(r.from_m / 1000)} – ${km(r.to_m / 1000)} (${Math.round(r.to_m - r.from_m)} m)${terrain.ditchText(r)}<br><span class="muted">${t(r.kind === "ditch" ? "terrain.run.tip.ditch" : terrain.gap.of(r) ? "terrain.run.tip.gap" : "terrain.run.tip")}</span>`,
        { sticky: true }
      )
      .addTo(terrain.layer);
    if (r.kind === "ditch")
      pl.on("click", (e) => {
        if (terrain.adding) return;
        L.DomEvent.stop(e); // not on to the map, which would close the popup it opens
        terrain.pick(r.i, e.latlng);
      });
    if (terrain.gap.of(r))
      pl.on("click", (e) => {
        if (terrain.adding || rally.adding || planting.adding || measure.on) return; // a point of theirs, on the map
        L.DomEvent.stop(e);
        terrain.gap.open(r.i);
      });
    pl.on("contextmenu", (e) => {
      L.DomEvent.preventDefault(e.originalEvent);
      terrain.remove(r.i);
    });
    for (const end of ["start", "end"]) {
      const p = end === "start" ? pts[0] : pts[pts.length - 1];
      const mk = L.marker(p, {
        draggable: true,
        icon: L.divIcon({ className: "roadside-end", html: `<span style="border-color:${kind.casing};background:${kind.color}"></span>`, iconSize: [12, 12] }),
        title: t("terrain.run.end.title", { kind: kind.name.toLowerCase() }),
      }).addTo(terrain.layer);
      mk.on("drag", () => {
        const { i } = terrain.at(mk.getLatLng());
        const m = v.line.m[i];
        const [a, b] = end === "start" ? [m, r.to_m] : [r.from_m, m];
        pl.setLatLngs(terrain.offsetLine(r.kind, r.side, Math.min(a, b), Math.max(a, b), r.offset_m));
      });
      mk.on("dragend", () => {
        const { i } = terrain.at(mk.getLatLng());
        terrain.change((runs) => {
          runs[r.i][end] = terrain.pointAt(i);
        }, t("terrain.run.moved", { kind: kind.name }));
      });
    }
  }
  rally.draw();
};

// the stage has Terrain edits not saved yet (its Terrain draft): the one Save (Ctrl+S) puts them into its stage file
terrain.markUnsaved = function (o) {
  if (!o || !state.file) return;
  const ids = new Set(state.file.terrain_unsaved || []);
  ids.add(o.stage_id);
  state.file.terrain_unsaved = [...ids];
  updateSave();
};

// --- edits: each one into the stage's Terrain draft (set_roadside_runs), the runs before kept for Ctrl+Z ---
terrain.runs = () =>
  (terrain.view.runs || []).map((r) => ({
    kind: r.kind,
    side: r.side,
    start: r.start,
    end: r.end,
    ...(r.depth_m != null ? { depth_m: r.depth_m } : {}), // a ditch's own depth and lining
    ...(r.finish ? { finish: r.finish } : {}),
    ...(r.offset_m != null ? { offset_m: r.offset_m } : {}), // a fence's or crowd barrier's own distance from the road
    ...(r.color ? { color: r.color } : {}), // a tape's
    ...(r.poles ? { poles: r.poles } : {}), // a barbed wire's
  }));
terrain.save = async function (runs, what, before = terrain.view && terrain.view.runs ? terrain.runs() : null) {
  const o = state.stage;
  try {
    const v = await api("set_roadside_runs", o.label, runs);
    terrain.markUnsaved(o);
    (terrain.undo[o.label] = terrain.undo[o.label] || []).push({ runs: before });
    if (state.stage !== o) return;
    terrain.view = v;
    terrain.render();
    setStatus(t("terrain.status.edit", { stage: shown(o), what }));
  } catch (e) {
    reportError(e.message);
    terrain.draw(); // a dragged end back where it was
  }
};
terrain.change = function (fn, what) {
  const runs = terrain.runs();
  fn(runs);
  return terrain.save(runs, what);
};
terrain.remove = function (i) {
  const r = terrain.view.runs[i];
  if (!confirm(t("terrain.run.remove.confirm", { kind: ROADSIDE[r.kind].name.toLowerCase(), side: terrain.sideName(r.side), m: Math.round(r.to_m - r.from_m) }))) return;
  terrain.picked = terrain.hl = null; // the indices after it move
  terrain.change((runs) => runs.splice(i, 1), t("terrain.run.removed", { kind: ROADSIDE[r.kind].name }));
};
terrain.undoLast = async function () {
  rally.settle();
  const o = state.stage;
  const stack = o && terrain.undo[o.label];
  if (!stack || !stack.length) return setStatus(t("terrain.status.nothingToUndo"));
  const last = stack.pop();
  if (last.rally) return rally.undo(last.rally, last.drive);
  if (last.planting) return planting.undo(last.planting);
  if (last.marks) return terrain.commitMarks(o, last.marks, null, t("terrain.surf.undone"));
  if (last.sceneryExclusions) {
    await terrain.setScenery({ tree_exclusions: last.sceneryExclusions }, t("terrain.scenery.edit.undone"));
    return;
  }
  try {
    const was = terrain.view.runs;
    terrain.view = await api("set_roadside_runs", o.label, last.runs);
    const now = terrain.view.runs;
    const kinds = (runs) => (runs || []).map((r) => r.kind + r.side).join();
    if (kinds(was) !== kinds(now)) terrain.picked = terrain.hl = null; // one back or gone: the indices move
    terrain.markUnsaved(o);
    terrain.render();
    setStatus(t("terrain.status.undone", { stage: shown(o) }));
  } catch (e) {
    stack.push(last);
    reportError(e.message);
  }
};

// Place by terrain: the kinds given by the rules, replacing theirs on the map; the others stay. In an older stage
// file whose build places kinds by the rules (none on the map), those come onto the map too: left out, the build
// would drop them once anything is placed.
terrain.generate = async function (kinds = ROADSIDE_ORDER) {
  const o = state.stage;
  const v = terrain.view;
  kinds = [...new Set([...kinds, ...terrain.byRules()])];
  const mine = v && v.runs ? v.runs.filter((r) => kinds.includes(r.kind)) : [];
  const names = kinds.map((k) => ROADSIDE[k].plural.toLowerCase()).join(", ");
  if (mine.length && !confirm(t("terrain.generate.confirm", { count: mine.length, names }))) return;
  const before = v && v.runs ? terrain.runs() : null;
  try {
    const nv = await api("roadside_generate", o.label, kinds);
    terrain.markUnsaved(o);
    (terrain.undo[o.label] = terrain.undo[o.label] || []).push({ runs: before });
    if (state.stage !== o) return;
    terrain.view = nv;
    terrain.picked = terrain.hl = null; // the indices move
    terrain.render();
    const n = nv.runs.filter((r) => kinds.includes(r.kind)).length;
    setStatus(t("terrain.generate.done", { stage: shown(o), names, count: n }));
  } catch (e) {
    reportError(e.message);
  }
};

// Clear: every run of a kind off the map, and so out of the build
terrain.clear = function (kind) {
  const n = terrain.view.runs.filter((r) => r.kind === kind).length;
  if (!confirm(t("terrain.clear.confirm", { count: n, kinds: ROADSIDE[kind].plural.toLowerCase() }))) return;
  terrain.picked = terrain.hl = null; // the indices move
  terrain.change((runs) => runs.splice(0, runs.length, ...runs.filter((r) => r.kind !== kind)), t("terrain.clear.done", { kinds: ROADSIDE[kind].plural }));
};

// adding: the kind's button, then two clicks along the road (the first one's side of the road is the run's side)
terrain.startAdd = function (kind, like = null) {
  if (rally.has(kind)) return rally.startAdd(kind, null, like && typeof like === "object" ? like : like ? { model: like } : {});
  if (planting.has(kind)) return planting.startAdd(kind, model);
  const btn = terrain.addButtons().find((b) => b.dataset.add === kind);
  if (btn && btn.classList.contains("disabled")) return setStatus(t("terrain.add.fetchFirst"));
  if (terrain.adding && terrain.adding.kind === kind) return terrain.cancelAdd();
  terrain.cancelAdd(true);
  terrain.gap.close();
  terrain.adding = { kind, first: null, marker: null };
  if (terrain.gap.of(terrain.adding)) terrain.gap.openTool(kind); // how far from the road, before it is drawn
  terrain.addButtons().forEach((b) => b.classList.toggle("active", b.dataset.add === kind));
  map.getContainer().style.cursor = "crosshair";
  map.on("click", terrain.addClick);
  map.on("mousemove", terrain.addMove);
  setStatus(t("terrain.add.status", { kind: ROADSIDE[kind].name }));
};
terrain.addClick = function (e) {
  const a = terrain.adding;
  if (!a) return;
  const p = terrain.at(e.latlng);
  if (!a.first) {
    a.first = p;
    const at = terrain.offsetLine(a.kind, p.side, terrain.view.line.m[p.i], terrain.view.line.m[p.i], terrain.gap.last[a.kind])[0]; // on its side
    a.marker = L.circleMarker(at, { radius: 6, color: ROADSIDE[a.kind].casing, fillColor: ROADSIDE[a.kind].color, fillOpacity: 1, interactive: false }).addTo(terrain.layer);
    setStatus(t("terrain.add.second", { kind: ROADSIDE[a.kind].name, side: terrain.sideName(p.side) }));
    return;
  }
  const [i0, i1] = [a.first.i, p.i].sort((x, y) => x - y);
  if (i0 === i1) return;
  const run = { kind: a.kind, side: a.first.side, start: terrain.pointAt(i0), end: terrain.pointAt(i1) };
  if (terrain.gap.last[a.kind] != null) run.offset_m = terrain.gap.last[a.kind]; // as the last one was set
  if (a.kind === "tape_line" && terrain.gap.color) run.color = terrain.gap.color;
  if (a.kind === "barbed_wire" && terrain.gap.poles) run.poles = terrain.gap.poles;
  // the kind stays picked: the next two clicks add another, Esc ends
  for (const m of [a.marker, a.rubber]) if (m) terrain.layer.removeLayer(m);
  Object.assign(a, { first: null, marker: null, rubber: null });
  terrain.change((runs) => runs.push(run), t("terrain.add.added", { kind: ROADSIDE[run.kind].name, side: terrain.sideName(run.side) }));
};
// after the first click: the run as it would go, dashed, on the side clicked, from there to the mouse
terrain.addMove = function (e) {
  const a = terrain.adding;
  if (!a || !a.first) return;
  const L_ = terrain.view.line;
  const p = terrain.at(e.latlng);
  const [i0, i1] = [a.first.i, p.i].sort((x, y) => x - y);
  const pts = i0 === i1 ? [] : terrain.offsetLine(a.kind, a.first.side, L_.m[i0], L_.m[i1], terrain.gap.last[a.kind]);
  if (!a.rubber)
    a.rubber = L.polyline(pts, { color: terrain.colour({ kind: a.kind, color: terrain.gap.color }), weight: 4, opacity: 0.95, dashArray: "6 6", interactive: false }).addTo(terrain.layer);
  else a.rubber.setLatLngs(pts);
};
terrain.cancelAdd = function (quiet = false) {
  terrain.cancelCut(quiet);
  rally.cancelAdd(quiet);
  planting.cancelAdd(quiet);
  if (terrain.cancelScenerySelection) terrain.cancelScenerySelection(true);
  const a = terrain.adding;
  if (!a) return;
  if (a.marker) terrain.layer.removeLayer(a.marker);
  if (a.rubber) terrain.layer.removeLayer(a.rubber);
  terrain.adding = null;
  if (terrain.gap.tool) terrain.gap.hide();
  map.off("click", terrain.addClick);
  map.off("mousemove", terrain.addMove);
  map.getContainer().style.cursor = "";
  terrain.addButtons().forEach((b) => b.classList.remove("active"));
  if (!quiet) setStatus(t(a.first ? "terrain.add.cancelled" : "terrain.add.done", { kind: ROADSIDE[a.kind].name }));
};

// --- the panel's controls: the kinds, painted lines and advanced settings into the Terrain draft (set_look) ---
// one change at a time, in the order made: two quick ticks each get the other's answer
let terrainLookQueue = Promise.resolve();
function terrainSetLook(change) {
  terrainLookQueue = terrainLookQueue.then(() => terrainSendLook(change));
  return terrainLookQueue;
}
async function terrainSendLook(change) {
  const o = state.stage;
  if (!o) return;
  try {
    const res = await api("set_look", o.label, change);
    if (res.stage.file) terrain.markUnsaved(o);
    terrain.look = res.stage;
    if (terrain.view && terrain.view.built) terrain.view = await api("roadside_view", o.label);
    terrain.render();
    setStatus(t(res.stage.file ? "terrain.status.saveKeeps" : "terrain.status.untilFetched", { stage: shown(o) }));
  } catch (e) {
    reportError(e.message);
    terrain.render(); // the controls back as they are
  }
}
$("terrain-surf-detect").onclick = () => terrain.detect();
$("terrain-surf-add").onclick = () => terrain.startCut();
for (const b of document.querySelectorAll("#terrain-paint input")) b.onchange = () => terrainSetLook({ [b.dataset.kind]: b.checked });

// --- advanced settings: [roadside] and [road_lines] keys beyond the kinds (core.stage.ADVANCED), each into the stage
// file at once (set_look advanced: {table: {key: value}}; Defaults: every one null, taken out of the file) ---
// The loose stones' slider is one of them, up at the road's surfaces: Defaults leaves it.
const ADVANCED_INPUTS = () => document.querySelectorAll("#terrain-advanced [data-key], #terrain-stones [data-key]");
terrain.advancedShown = function (i) {
  const out = i.parentElement.querySelector("output");
  if (!out) return;
  const v = Number(i.value);
  out.textContent = v === 0 && i.dataset.zero ? t("terrain.adv.off") : `${+v.toFixed(2)}${i.dataset.unit || ""}`;
};
terrain.renderAdvanced = function (look) {
  const adv = look.advanced || {};
  const ranges = (state.info && state.info.advanced_ranges) || {}; // core.stage.ADVANCED_RANGES
  for (const i of ADVANCED_INPUTS()) {
    const r = (ranges[i.dataset.table] || {})[i.dataset.key];
    if (r) [i.min, i.max, i.step] = r; // before the value: a range input clamps it to its bounds
    const v = (adv[i.dataset.table] || {})[i.dataset.key];
    if (i.type === "checkbox") i.checked = !!v;
    else if (v !== undefined) i.value = v;
    terrain.advancedShown(i);
  }
};
for (const i of ADVANCED_INPUTS()) {
  const value = () => (i.type === "checkbox" ? i.checked : i.type === "range" ? Number(i.value) : i.value);
  if (i.type === "range") i.oninput = () => terrain.advancedShown(i);
  i.onchange = () => terrainSetLook({ advanced: { [i.dataset.table]: { [i.dataset.key]: value() } } });
}
$("terrain-advanced-defaults").onclick = () => {
  const change = {};
  for (const i of document.querySelectorAll("#terrain-advanced .adv-group:not([hidden]) [data-key]")) (change[i.dataset.table] ||= {})[i.dataset.key] = null; // this step's
  // one after the other, both write the draft; the stage of the click, another may be chosen by then
  const o = state.stage,
    ground = terrain.part() === "terrain" ? nativeGround.defaults() : null;
  terrainSetLook({ advanced: change }).then(() => ground && nativeGround.set(ground, o));
};
$("terrain-generate").onclick = () => terrain.generate(terrain.kindsHere().filter(byRule));

// --- a ditch's depth and lining (the run clicked) ---
terrain.finishOf = (r) => r.finish || (terrain.view && terrain.view.ditch ? terrain.view.ditch.finish : "concrete");
terrain.colour = (r) => (r.kind === "ditch" ? (DITCH_FINISH[terrain.finishOf(r)] || DITCH_FINISH.concrete).color : r.kind === "tape_line" ? TAPE_COLORS[r.color || ""] : ROADSIDE[r.kind].color);
terrain.dash = (r) => (r.kind === "tape_line" && !r.color ? { dashArray: "7 7", lineCap: "butt" } : {}); // red and white: its white edge between
terrain.ditchText = function (r) {
  if (r.kind !== "ditch") return "";
  const f = DITCH_FINISH[terrain.finishOf(r)];
  return ` · ${f ? f.name.toLowerCase() : terrain.finishOf(r)} · ${r.depth_m != null ? `${Math.round(r.depth_m * 100)} cm` : t("terrain.ditch.byTerrain")}`;
};
// a ditch clicked (on the map, or in the list): its depth and lining in a popup there (the #terrain-ditch box, moved
// into the popup while it is open and back under the panel when it closes)
const DITCH_HOME = $("terrain-ditch").parentElement;
terrain.ditchPopup = L.popup({ closeButton: true, autoPan: true, minWidth: 250, className: "ditch-popup" }).setContent($("terrain-ditch"));
terrain.ditchPopup.on("remove", () => {
  DITCH_HOME.append(terrain.ditchPopup.getContent());
  if (terrain.picked === null) return;
  terrain.picked = null; // closed by hand: nothing picked
  terrain.renderList();
  terrain.draw();
});
terrain.pick = function (i, at) {
  terrain.picked = i;
  terrain.hl = i;
  terrain.renderList();
  terrain.renderDitch();
  terrain.draw();
  if (!at || terrain.picked === null) return;
  if (map.hasLayer(terrain.ditchPopup)) terrain.ditchPopup.setLatLng(at); // open already: moved (reopening closes it first)
  else terrain.ditchPopup.setLatLng(at).openOn(map);
};
terrain.renderDitch = function () {
  const v = terrain.view;
  const r = v && v.runs && terrain.picked !== null ? v.runs[terrain.picked] : null;
  const box = $("terrain-ditch");
  if (!r || r.kind !== "ditch") {
    terrain.picked = null;
    box.hidden = true;
    if (map.hasLayer(terrain.ditchPopup)) map.closePopup(terrain.ditchPopup);
    return;
  }
  box.hidden = false;
  const about = v.ditch ? v.ditch.depth_m : 0.12;
  $("terrain-ditch-title").textContent = `${ROADSIDE.ditch.name}, ${terrain.sideName(r.side)} · ${km(r.from_m / 1000)} · ${Math.round(r.to_m - r.from_m)} m`;
  const auto = r.depth_m == null;
  $("terrain-ditch-auto").checked = auto;
  const depth = $("terrain-ditch-depth");
  depth.value = Math.round((auto ? about : r.depth_m) * 100);
  depth.disabled = auto;
  $("terrain-ditch-depth-v").textContent = auto ? t("terrain.ditch.about", { cm: Math.round(about * 100) }) : `${depth.value} cm`;
  const sel = $("terrain-ditch-finish");
  const def = DITCH_FINISH[v.ditch ? v.ditch.finish : "concrete"];
  sel.replaceChildren(
    el("option", { value: "", textContent: t("terrain.ditch.stages", { finish: (def || DITCH_FINISH.concrete).name.toLowerCase() }) }),
    ...Object.entries(DITCH_FINISH).map(([k, f]) => el("option", { value: k, textContent: f.name }))
  );
  sel.value = r.finish || "";
};
terrain.setDitch = function (patch, what) {
  const i = terrain.picked;
  if (i === null) return;
  terrain.change((runs) => {
    const r = runs[i];
    for (const [k, val] of Object.entries(patch)) {
      if (val === null || val === "") delete r[k];
      else r[k] = val;
    }
  }, what);
};
$("terrain-ditch-auto").onchange = (e) => {
  const about = terrain.view && terrain.view.ditch ? terrain.view.ditch.depth_m : 0.12;
  terrain.setDitch({ depth_m: e.target.checked ? null : Math.round(about * 100) / 100 }, t(e.target.checked ? "terrain.ditch.sized" : "terrain.ditch.depthSet"));
};
$("terrain-ditch-depth").oninput = (e) => ($("terrain-ditch-depth-v").textContent = `${e.target.value} cm`);
$("terrain-ditch-depth").onchange = (e) => terrain.setDitch({ depth_m: Number(e.target.value) / 100 }, t("terrain.ditch.deep", { cm: e.target.value }));
$("terrain-ditch-finish").onchange = (e) =>
  terrain.setDitch({ finish: e.target.value || null }, t("terrain.ditch.lined", { finish: e.target.value ? DITCH_FINISH[e.target.value].name.toLowerCase() : t("terrain.ditch.stagesOwn") }));

// --- how far from the road a fence or crowd barrier stands (a run's offset_m): the one clicked has a card on the map's
// right, as a rally item has (rally.js), never over it; × or Esc closes it, and a click beside everything. While one of
// them is being added the card is the tool's: how far the next one drawn stands (openTool) ---
terrain.gap = {
  last: {}, // kind -> m, as last set: the next one put on the map has it too
  color: "", // a tape's, as last chosen ("": red and white)
  poles: "", // a barbed wire's, as last chosen ("": branches)
  i: null, // the run the card is of
  tool: null, // the kind being added, while the card is the tool's
  dragging: false, // its slider held: not moved from here
  next: null, // the distance to save once the one being saved is in: the slider's keys are faster than that
  saving: false,
  of: (r) => ["wire_fence", "wooden_fence", "barbed_net", "crowd_barrier_line", "tape_line", "barbed_wire", "safety_net"].includes(r.kind), // export/roadside.py LINE_KINDS
  reach: (kind) => (kind === "tape_line" ? { min: 0, max: 3 } : { min: 0.5, max: 10 }), // m, core/stage.py RoadsideRun
  openTool(kind) {
    rally.closeCard();
    Object.assign(this, { i: null, tool: kind, stage: state.stage, dragging: false });
    this.render();
  },
  open(i) {
    rally.closeCard(); // one card at a time
    Object.assign(this, { i, tool: null, stage: state.stage, dragging: false });
    terrain.hl = i;
    terrain.renderList();
    this.render();
    terrain.draw();
  },
  close() {
    if (this.tool) return this.hide();
    if (this.i === null) return;
    this.hide();
    terrain.hl = null;
    terrain.renderList();
    terrain.draw();
  },
  hide() {
    this.i = this.tool = null;
    this.box.hidden = true;
  },
  // at each drawing of the map: closed when its run is gone, hidden or not the one picked; else as the run is now
  check() {
    if (this.i === null) return;
    const r = terrain.view && (terrain.view.runs || [])[this.i];
    if (!r || !this.of(r) || terrain.hl !== this.i || this.stage !== state.stage || !terrain.here(r.kind) || !boxOn("props")) return this.hide();
    if (!this.dragging && !this.saving) this.fill(r);
  },
  fill(r) {
    const { range, value, where, all } = this.parts;
    range.value = r.offset_m ?? terrain.view.offsets[r.kind];
    value.textContent = this.says(range.value);
    if (this.tool) {
      where.textContent = t("terrain.gap.next");
      all.hidden = true;
      return;
    }
    where.textContent = `${terrain.sideName(r.side)} · ${km(r.from_m / 1000)} · ${Math.round(r.to_m - r.from_m)} m`;
    const n = terrain.view.runs.filter((x) => x.kind === r.kind).length;
    all.textContent = t("terrain.gap.all", { count: n });
    all.hidden = n < 2;
  },
  says: (m) => t("terrain.gap.m", { m: (+m).toFixed(1) }),
  async set(all) {
    const kind = this.tool || terrain.view.runs[this.i].kind;
    const m = +this.parts.range.value;
    this.last[kind] = m;
    if (this.tool) return;
    this.next = { i: this.i, stage: this.stage, kind, m, all };
    if (this.saving) return;
    this.saving = true;
    while (this.next) {
      const { i, stage, kind, m, all } = this.next;
      this.next = null;
      if (stage !== state.stage) break;
      const did = t(all ? "terrain.gap.setAll" : "terrain.gap.set", { kind: ROADSIDE[kind].name, kinds: ROADSIDE[kind].plural, m: m.toFixed(1) });
      const change = (runs) =>
        runs.forEach((x, k) => {
          if (k !== i && !(all && x.kind === kind)) return;
          x.offset_m = m;
          if (all && kind === "tape_line") x.color = runs[i].color;
          if (all && kind === "barbed_wire") x.poles = runs[i].poles;
        });
      await terrain.change(change, did);
    }
    this.saving = false;
    this.check();
  },
  // a tape's colour: of the one clicked, and of the next ones drawn
  async paint(color) {
    this.color = color;
    const { i, stage } = this;
    if (!this.tool) await terrain.change((runs) => (runs[i].color = color || undefined), t("props.did.coloured", { name: ROADSIDE.tape_line.name }));
    else if (terrain.adding && terrain.adding.rubber) terrain.adding.rubber.setStyle({ color: TAPE_COLORS[color] });
    if (this.tool || (this.i === i && i !== null && stage === state.stage)) this.render();
  },
  // a barbed wire's poles: of the one clicked, and of the next ones drawn
  async stake(poles) {
    this.poles = poles;
    const { i, stage } = this;
    if (!this.tool) await terrain.change((runs) => (runs[i].poles = poles || undefined), t("terrain.poles.did", { name: ROADSIDE.barbed_wire.name, poles: t(`terrain.poles.${poles || "branch"}`).toLowerCase() }));
    if (this.tool || (this.i === i && i !== null && stage === state.stage)) this.render();
  },
  render() {
    const r = this.tool ? { kind: this.tool, offset_m: this.last[this.tool], color: this.color, poles: this.poles } : terrain.view.runs[this.i];
    const kind = ROADSIDE[r.kind];
    const range = el("input", { type: "range", ...this.reach(r.kind), step: 0.1 });
    const value = el("span");
    const where = el("div", { className: "muted" });
    const all = el("button", { title: t("terrain.gap.all.title", { kinds: kind.plural.toLowerCase() }) });
    const close = el("button", { className: "close", textContent: "×", title: t("props.card.close") });
    this.parts = { range, value, where, all };
    range.oninput = () => {
      this.dragging = true;
      value.textContent = this.says(range.value);
      if (this.tool) this.last[this.tool] = +range.value; // the line being drawn follows at once
    };
    range.onpointerup = range.onblur = () => (this.dragging = false); // let go where it was: no change event
    range.onchange = () => {
      this.dragging = false;
      this.set(false);
    };
    all.onclick = () => this.set(true);
    close.onclick = () => this.close();
    const colours = el("div", { className: "row tight", hidden: r.kind !== "tape_line" }, t("props.card.color"), " ");
    if (r.kind === "tape_line")
      for (const c of Object.keys(TAPE_COLORS)) {
        const b = el("button", { textContent: t(`props.card.color.${c || "red_white"}`), disabled: c === (r.color || "") });
        b.onclick = () => this.paint(c);
        colours.append(b);
      }
    const stakes = el("div", { className: "row tight", hidden: r.kind !== "barbed_wire" }, t("terrain.poles"), " ");
    if (r.kind === "barbed_wire")
      for (const p of ["branch", "post"]) {
        const b = el("button", { textContent: t(`terrain.poles.${p}`), disabled: p === (r.poles || "branch") });
        b.onclick = () => this.stake(p === "branch" ? "" : p);
        stakes.append(b);
      }
    this.box.replaceChildren(
      el("div", { className: "rally-card-head" }, el("i", { style: `background:${terrain.colour(r)}` }), el("b", { textContent: kind.name }), close),
      where,
      el("div", { className: "row tight gap-row", title: t("terrain.gap.title") }, el("span", { textContent: t("terrain.gap") }), " ", range, " ", value),
      colours,
      stakes,
      el("div", { className: "row tight" }, all)
    );
    this.box.hidden = false;
    this.fill(r);
  },
};
const GapCard = L.Control.extend({
  options: { position: "topright" },
  onAdd() {
    terrain.gap.box = el("div", { className: "rally-card", hidden: true });
    L.DomEvent.disableClickPropagation(terrain.gap.box);
    // a button its own click redraws is gone when Leaflet looks where the click was: it would take it for one on the map
    terrain.gap.box.addEventListener("click", (e) => e.stopPropagation());
    L.DomEvent.disableScrollPropagation(terrain.gap.box);
    return terrain.gap.box;
  },
});
new GapCard().addTo(map);
map.on("click", () => !terrain.adding && terrain.gap.close()); // beside everything
addEventListener("keydown", (e) => {
  if (e.key === "Escape" && terrain.scenerySelection) return terrain.cancelScenerySelection();
});
addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || terrain.gap.i === null || terrain.adding || rally.adding || planting.adding) return;
  const field = e.target.closest && e.target.closest("input, textarea, select");
  if (!field || terrain.gap.box.contains(field)) terrain.gap.close();
});

// --- trees and buildings from the LiDAR ([scenery]): the choices into the stage file at once (set_scenery), turned on
// only where the stage's data can place them (scenery().support) ---
const SCENERY_INPUTS = ["scenery-enabled", "scenery-trees", "scenery-buildings", "scenery-cover", "scenery-distance", "scenery-clearance",
  "scenery-palette", "scenery-cover-band", "scenery-grass-density"];
// a palette's and a grass density's name in the language chosen (its value when the app has no name for it)
const paletteName = (p) => t(`terrain.palette.${p}`, { defaultValue: p });
const densityName = (d) => t(`terrain.density.${d}`, { defaultValue: d });
const sceneryCanvas = L.canvas({ padding: 0.5 }); // many trees: drawn on one canvas
terrain.loadScenery = async function (o) {
  terrain.cancelScenerySelection(true);
  planting.load(o); // those planted by hand: its own call
  terrain.sceneryFor = o;
  terrain.scenery = null;
  terrain.sceneryView = null;
  terrain.renderScenery();
  terrain.drawScenery();
  let s,
    v = null;
  try {
    s = await api("scenery", o.label);
    if (s.file) v = await api("scenery_view", o.label).catch(() => null); // none on the map when it cannot be read
  } catch (e) {
    if (state.stage === o) $("scenery-support").replaceChildren(el("div", { className: "warning", textContent: e.message }));
    return;
  }
  if (state.stage !== o) return;
  terrain.scenery = s;
  terrain.sceneryView = v;
  terrain.renderScenery();
  terrain.drawScenery();
};
terrain.renderScenery = function () {
  const s = terrain.scenery;
  const box = $("scenery-support");
  const [enabled, trees, buildings, cover, dist, clear, pal, band, dens] = SCENERY_INPUTS.map($);
  if (!s) {
    box.replaceChildren(el("div", { className: "muted", textContent: t("terrain.scenery.reading") }));
    enabled.parentElement.title = t("terrain.scenery.enabled.title");
    for (const i of [enabled, trees, buildings, cover, dist, clear, pal, band, dens]) i.disabled = true;
    $("scenery-data").hidden = true;
    return;
  }
  const c = s.config;
  const sup = s.support;
  const notes = sup.notes || [];
  if (sup.ok) {
    const density = sup.density ? ` (${t("terrain.scenery.points", { n: sup.density })})` : "";
    box.replaceChildren(
      el("div", { className: "ok", textContent: t("terrain.scenery.ok", { data: `${sup.pointcloud_title || sup.pointcloud}${density}` }) }),
      ...notes.map((n) => el("div", { className: "muted small", textContent: n }))
    );
  } else
    box.replaceChildren(
      el("div", { className: "warning", textContent: t("terrain.scenery.notAvailable") }),
      ...(notes.length ? notes : [t("terrain.scenery.cannot")]).map((n) => el("div", { className: "warning small", textContent: n }))
    );
  enabled.checked = !!c.enabled;
  enabled.disabled = !sup.ok && !c.enabled; // turned on before: it can still be turned off
  enabled.parentElement.title = sup.ok
    ? t("terrain.scenery.enabled.title")
    : t("terrain.scenery.enabled.off", { why: notes.join("; ") || t("terrain.scenery.noLidar") });
  trees.checked = !!c.trees;
  buildings.checked = !!c.buildings;
  trees.disabled = !c.enabled || (sup.ok && !sup.trees);
  buildings.disabled = !c.enabled || (sup.ok && !sup.buildings);
  $("scenery-cover").checked = c.ground_cover !== false;
  $("scenery-cover").disabled = !c.enabled;
  const ds = [...s.distances];
  if (!ds.includes(c.max_distance_m)) ds.push(c.max_distance_m); // one set in the stage file by hand
  dist.replaceChildren(...ds.sort((a, b) => a - b).map((d) => el("option", { value: String(d), textContent: `${d} m` })));
  dist.value = String(c.max_distance_m);
  clear.min = s.clearance_min.toFixed(2);
  clear.value = c.clearance_m.toFixed(2);
  dist.disabled = clear.disabled = !c.enabled;
  const far = $("scenery-far");
  const fr = s.far_trees || { min: 100, max: 240, step: 10 };
  far.min = fr.min;
  far.max = fr.max;
  far.step = fr.step;
  far.value = String(Math.max(c.far_trees_m, fr.min));
  far.disabled = trees.disabled || !c.trees; // as the Trees box: off where the data gives no trees
  terrain.farLabel(c.far_trees_m, c.max_distance_m);
  pal.replaceChildren(...s.palettes.map((p) =>
    el("option", { value: p, textContent: p === "auto" ? terrain.autoPaletteLabel(s) : paletteName(p) })));
  pal.value = c.palette;
  pal.disabled = !c.enabled;
  const bs = [...s.cover_bands];
  if (!bs.includes(c.cover_band_m)) bs.push(c.cover_band_m); // one set in the stage file by hand
  band.replaceChildren(...bs.sort((a, b) => a - b).map((d) => el("option", { value: String(d), textContent: `${d} m` })));
  band.value = String(c.cover_band_m);
  dens.replaceChildren(...s.grass_densities.map((d) => el("option", { value: d, textContent: densityName(d) })));
  dens.value = c.grass_density;
  band.disabled = dens.disabled = !c.enabled || c.ground_cover === false;
  terrain.renderSceneryData();
};
// what the trees and buildings cost in the game: about how much the last Stage IR's trees, houses and ground cover add
// to the installed stage (the LiDAR downloaded for them on this computer: Settings)
const fmtBytes = (n) => (n >= 1e9 ? `${(n / 1e9).toFixed(2)} GB` : n >= 1e6 ? `${Math.round(n / 1e6)} MB` : `${Math.max(1, Math.round(n / 1e3))} KB`);
terrain.renderSceneryData = function () {
  const d = terrain.scenery && terrain.scenery.data;
  const box = $("scenery-data");
  box.hidden = !d || !d.mod;
  if (box.hidden) return;
  const m = d.mod;
  $("scenery-data-mod").textContent = m
    ? t("terrain.scenery.cost", { total: fmtBytes(m.total), trees: fmtBytes(m.trees), houses: fmtBytes(m.houses), cover: fmtBytes(m.ground_cover) })
    : "";
};
// one change at a time, in the order made (as the road and roadside choices)
let sceneryQueue = Promise.resolve();
terrain.setScenery = function (change, what) {
  sceneryQueue = sceneryQueue.then(() => terrain.sendScenery(change, what));
  return sceneryQueue;
};
terrain.sendScenery = async function (change, what) {
  const o = state.stage;
  if (!o) return;
  try {
    const s = await api("set_scenery", o.label, change);
    if (s.file) terrain.markUnsaved(o);
    if (state.stage !== o) return;
    terrain.scenery = s;
    terrain.renderScenery();
    terrain.drawScenery();
    setStatus(t(s.file ? "terrain.scenery.status" : "terrain.scenery.status.unfetched", { stage: shown(o), what }));
  } catch (e) {
    reportError(e.message);
    terrain.renderScenery(); // the controls back as they are
  }
};
// a box ticked or not, in the status: "trees on" (terrain.scenery.on.trees)
const sceneryOnOff = (what, on) => t(`terrain.scenery.${on ? "on" : "off"}.${what}`);
$("scenery-enabled").onchange = (e) => terrain.setScenery({ enabled: e.target.checked }, sceneryOnOff("enabled", e.target.checked));
$("scenery-trees").onchange = (e) => terrain.setScenery({ trees: e.target.checked }, sceneryOnOff("trees", e.target.checked));
$("scenery-cover").onchange = (e) => terrain.setScenery({ ground_cover: e.target.checked }, sceneryOnOff("cover", e.target.checked));
$("scenery-buildings").onchange = (e) => terrain.setScenery({ buildings: e.target.checked }, sceneryOnOff("buildings", e.target.checked));
$("scenery-palette").onchange = (e) =>
  terrain.setScenery({ palette: e.target.value }, t("terrain.scenery.palette.set", { name: e.target.selectedOptions[0]?.textContent || e.target.value }));
$("scenery-cover-band").onchange = (e) => terrain.setScenery({ cover_band_m: Number(e.target.value) }, t("terrain.scenery.band.set", { m: e.target.value }));
$("scenery-grass-density").onchange = (e) =>
  terrain.setScenery({ grass_density: e.target.value }, t("terrain.scenery.density.set", { name: e.target.selectedOptions[0]?.textContent || e.target.value }));
// the far trees' slider: its value, or why there are none (0 in the stage file; within the near trees' distance)
// The "auto" option: the palette auto draws with here, said to be a guess where the country has none of its own
terrain.autoPaletteLabel = function (s) {
  const name = paletteName(s.auto_palette);
  return t(s.auto_palette_known === false ? "terrain.palette.autoGuess" : "terrain.palette.autoIs", { name });
};
terrain.farLabel = function (m, near) {
  $("scenery-far-out").textContent = !m ? t("terrain.scenery.far.off") : m <= near ? t("terrain.scenery.far.within", { m }) : `${m} m`;
};
$("scenery-far").oninput = (e) => terrain.farLabel(Number(e.target.value), terrain.scenery?.config.max_distance_m ?? 0);
$("scenery-far").onchange = (e) => terrain.setScenery({ far_trees_m: Number(e.target.value) }, t("terrain.scenery.far.set", { m: e.target.value }));
$("scenery-distance").onchange = (e) => terrain.setScenery({ max_distance_m: Number(e.target.value) }, t("terrain.scenery.distance.set", { m: e.target.value }));
$("scenery-clearance").onchange = (e) => {
  const s = terrain.scenery;
  if (!s) return;
  const min = s.clearance_min;
  const max = Number(e.target.max) || 5;
  const v = Math.round(Number(e.target.value) * 100) / 100;
  if (e.target.value === "" || !Number.isFinite(v) || v < min - 1e-9 || v > max) {
    reportError(t("terrain.scenery.clearance.bad", { min: min.toFixed(2), max: max.toFixed(2) }));
    return terrain.renderScenery();
  }
  terrain.setScenery({ clearance_m: v }, t("terrain.scenery.clearance.set", { m: v.toFixed(2) }));
};

// Trees in scenery_view are from the last build. Saved polygons hide unwanted automatic trees at once,
// and export/scenery.py applies the same exclusions when the next Stage IR is built.
function sceneryInside(lon, lat, polygon) {
  let inside = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const xi = polygon[i][0], yi = polygon[i][1];
    const xj = polygon[j][0], yj = polygon[j][1];
    if ((yi > lat) !== (yj > lat) && lon < ((xj - xi) * (lat - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}
function sceneryTreeExcluded(tree, exclusions) {
  return exclusions.some((polygon) => sceneryInside(tree[0], tree[1], polygon));
}
function sceneryPointExclusion(lon, lat, radius = 0.2) {
  const dLat = radius / 111320;
  const dLon = radius / (111320 * Math.max(0.01, Math.cos((lat * Math.PI) / 180)));
  return Array.from({ length: 16 }, (_, i) => {
    const a = (2 * Math.PI * i) / 16;
    return [lon + Math.cos(a) * dLon, lat + Math.sin(a) * dLat];
  });
}
terrain.sceneryVisibleTrees = function () {
  const v = terrain.sceneryView;
  const exclusions = (terrain.scenery && terrain.scenery.config && terrain.scenery.config.tree_exclusions) || [];
  return (v && v.trees ? v.trees : []).map((tree, index) => ({ tree, index }))
    .filter(({ tree }) => !sceneryTreeExcluded(tree, exclusions));
};
terrain.scenerySelectedCount = function () {
  const s = terrain.scenerySelection;
  return s ? new Set([...s.pointIndices, ...s.areaIndices]).size : 0;
};
terrain.updateSceneryEditControls = function () {
  const v = terrain.sceneryView;
  const exclusions = (terrain.scenery && terrain.scenery.config && terrain.scenery.config.tree_exclusions) || [];
  const available = terrain.sceneryVisibleTrees().length > 0;
  const row = $("scenery-tree-edit");
  row.hidden = !available && !exclusions.length;
  const active = !!terrain.scenerySelection;
  const start = $("scenery-select-trees");
  start.textContent = t(active ? "terrain.scenery.edit.stop" : "terrain.scenery.edit.start");
  start.classList.toggle("active", active);
  start.disabled = !available && !active;
  const count = terrain.scenerySelectedCount();
  $("scenery-remove-selected").disabled = !count;
  $("scenery-remove-selected").textContent = t("terrain.scenery.edit.remove", { count });
  $("scenery-restore-trees").hidden = !exclusions.length;
  $("scenery-selection-help").hidden = !active;
};
terrain.drawScenerySelection = function () {
  const layer = terrain.scenerySelectionLayer;
  layer.clearLayers();
  const exclusions = (terrain.scenery && terrain.scenery.config && terrain.scenery.config.tree_exclusions) || [];
  for (const ring of exclusions)
    L.polygon(ring.map(ll), { renderer: sceneryCanvas, color: "#d32f2f", weight: 1.5, dashArray: "5 4", fillColor: "#e53935", fillOpacity: 0.08, interactive: false }).addTo(layer);
  const selection = terrain.scenerySelection;
  if (selection) {
    for (const area of selection.areas)
      L.polygon(area.polygon.map(ll), { renderer: sceneryCanvas, color: "#ffd400", weight: 2, dashArray: "5 4", fillColor: "#ffd400", fillOpacity: 0.16, interactive: false }).addTo(layer);
    if (selection.rect) selection.rect.addTo(layer);
  }
};
terrain.drawScenery = function () {
  const g = terrain.sceneryLayer;
  g.clearLayers();
  const v = terrain.sceneryView;
  const trees = terrain.sceneryVisibleTrees();
  const nt = trees.length;
  const nb = v && v.buildings ? v.buildings.length : 0;
  const on = !!(terrain.scenery && terrain.scenery.config && terrain.scenery.config.enabled);
  $("scenery-stats").textContent = nt + nb
    ? t("terrain.scenery.stats", { trees: t("terrain.scenery.trees.n", { count: nt }), buildings: t("terrain.scenery.buildings.n", { count: nb }) })
    : on
      ? t("terrain.scenery.notPlaced")
      : "";
  $("scenery-show-row").hidden = !$("scenery-stats").textContent;
  if (nt + nb) {
    for (const b of v.buildings)
      L.polygon(b.map(ll), { renderer: sceneryCanvas, color: "#5d4037", weight: 1, fillColor: "#a1887f", fillOpacity: 0.7, interactive: false }).addTo(g);
    for (const { tree, index } of trees) {
      const selection = terrain.scenerySelection;
      const picked = selection && (selection.pointIndices.has(index) || selection.areaIndices.has(index));
      const [lon, lat, h, kind] = tree;
      const marker = L.circleMarker([lat, lon], {
        renderer: sceneryCanvas,
        radius: picked ? 5 : 3,
        color: picked ? "#b71c1c" : "#1b5e20",
        weight: picked ? 2 : 1,
        fillColor: picked ? "#ff5252" : "#43a047",
        fillOpacity: picked ? 1 : 0.85,
        interactive: !!(selection && selection.active),
        bubblingMouseEvents: false,
      }).bindTooltip(`${kind || t("terrain.scenery.tree")}${h != null ? ` · ${Math.round(h)} m` : ""}`).addTo(g);
      if (selection && selection.active) {
        marker.on("mousedown", (e) => L.DomEvent.stopPropagation(e.originalEvent));
        marker.on("click", (e) => {
          L.DomEvent.stop(e.originalEvent);
          const current = terrain.scenerySelection;
          if (!current) return;
          if (current.pointIndices.has(index)) current.pointIndices.delete(index);
          else current.pointIndices.add(index);
          marker.setStyle({
            radius: current.pointIndices.has(index) || current.areaIndices.has(index) ? 5 : 3,
            color: current.pointIndices.has(index) || current.areaIndices.has(index) ? "#b71c1c" : "#1b5e20",
            weight: current.pointIndices.has(index) || current.areaIndices.has(index) ? 2 : 1,
            fillColor: current.pointIndices.has(index) || current.areaIndices.has(index) ? "#ff5252" : "#43a047",
            fillOpacity: current.pointIndices.has(index) || current.areaIndices.has(index) ? 1 : 0.85,
          });
          terrain.updateSceneryEditControls();
        });
      }
    }
  }
  terrain.drawScenerySelection();
  terrain.updateSceneryEditControls();
  terrain.applyScenery();
  queueMicrotask(() => boxes.legend());
};
terrain.startScenerySelection = function () {
  if (terrain.scenerySelection) return terrain.cancelScenerySelection();
  if (!terrain.sceneryVisibleTrees().length) return setStatus(t("terrain.scenery.edit.none"));
  terrain.cancelAdd(true);
  rally.closeCard();
  planting.closeCard();
  terrain.scenerySelection = { active: true, pointIndices: new Set(), areaIndices: new Set(), areas: [], rect: null, start: null, move: null, up: null };
  map.dragging.disable();
  map.getContainer().classList.add("scenery-selecting");
  map.on("mousedown", terrain.scenerySelectionDown);
  terrain.drawScenery();
  setStatus(t("terrain.scenery.edit.help"));
};
terrain.cancelScenerySelection = function (quiet = false) {
  const selection = terrain.scenerySelection;
  if (!selection) return;
  map.off("mousedown", terrain.scenerySelectionDown);
  if (selection.move) map.off("mousemove", selection.move);
  if (selection.up) document.removeEventListener("mouseup", selection.up);
  map.dragging.enable();
  map.getContainer().classList.remove("scenery-selecting");
  terrain.scenerySelection = null;
  terrain.drawScenery();
  if (!quiet) setStatus(t("terrain.scenery.edit.stop"));
};
terrain.scenerySelectionDown = function (e) {
  const selection = terrain.scenerySelection;
  if (!selection || e.originalEvent.button !== 0) return;
  if (e.originalEvent.target.closest && e.originalEvent.target.closest(".leaflet-interactive")) return;
  selection.start = e.latlng;
  selection.rect = L.rectangle([e.latlng, e.latlng], { color: "#ffd400", weight: 2, dashArray: "5 4", fillColor: "#ffd400", fillOpacity: 0.16, interactive: false });
  terrain.drawScenerySelection();
  selection.move = (move) => {
    if (selection.rect) {
      selection.rect.setBounds(L.latLngBounds(selection.start, move.latlng));
      terrain.drawScenerySelection();
    }
  };
  selection.up = (up) => {
    map.off("mousemove", selection.move);
    const end = map.mouseEventToLatLng(up);
    const bounds = L.latLngBounds(selection.start, end);
    if (map.distance(selection.start, end) >= 3) {
      const polygon = [
        [bounds.getWest(), bounds.getSouth()],
        [bounds.getEast(), bounds.getSouth()],
        [bounds.getEast(), bounds.getNorth()],
        [bounds.getWest(), bounds.getNorth()],
      ];
      const indices = terrain.sceneryVisibleTrees()
        .filter(({ tree }) => bounds.contains([tree[1], tree[0]]))
        .map(({ index }) => index);
      if (indices.length) {
        selection.areas.push({ polygon, indices });
        indices.forEach((i) => selection.areaIndices.add(i));
      }
    }
    selection.rect = null;
    selection.start = null;
    selection.move = selection.up = null;
    terrain.drawScenery();
  };
  map.on("mousemove", selection.move);
  document.addEventListener("mouseup", selection.up, { once: true });
};
terrain.removeSelectedSceneryTrees = async function () {
  const selection = terrain.scenerySelection;
  const stage = state.stage;
  if (!selection || !stage) return;
  const indices = new Set([...selection.pointIndices, ...selection.areaIndices]);
  if (!indices.size) return setStatus(t("terrain.scenery.edit.none"));
  if (!confirm(t("terrain.scenery.edit.confirm", { count: indices.size }))) return;
  const current = (terrain.scenery.config && terrain.scenery.config.tree_exclusions) || [];
  const additions = selection.areas.map((area) => area.polygon);
  for (const index of selection.pointIndices) {
    if (selection.areaIndices.has(index)) continue;
    const tree = terrain.sceneryView.trees[index];
    if (tree) additions.push(sceneryPointExclusion(tree[0], tree[1]));
  }
  const next = [...current, ...additions];
  if (next.length > 2000) return reportError(t("terrain.scenery.edit.limit"));
  (terrain.undo[stage.label] = terrain.undo[stage.label] || []).push({ sceneryExclusions: structuredClone(current) });
  terrain.cancelScenerySelection(true);
  await terrain.setScenery({ tree_exclusions: next }, t("terrain.scenery.edit.didRemove", { count: indices.size }));
};
terrain.restoreSceneryTrees = async function () {
  const stage = state.stage;
  const current = (terrain.scenery && terrain.scenery.config && terrain.scenery.config.tree_exclusions) || [];
  if (!stage || !current.length) return;
  if (!confirm(t("terrain.scenery.edit.restoreConfirm", { count: current.length }))) return;
  (terrain.undo[stage.label] = terrain.undo[stage.label] || []).push({ sceneryExclusions: structuredClone(current) });
  terrain.cancelScenerySelection(true);
  await terrain.setScenery({ tree_exclusions: [] }, t("terrain.scenery.edit.restored"));
};
$("scenery-select-trees").onclick = () => terrain.startScenerySelection();
$("scenery-remove-selected").onclick = () => terrain.removeSelectedSceneryTrees();
$("scenery-restore-trees").onclick = () => terrain.restoreSceneryTrees();
// the box in the map's legend (boxes.js), or null when the last build placed none
terrain.sceneryLegend = function () {
  const v = terrain.sceneryView;
  const nt = terrain.sceneryVisibleTrees().length + planting.count();
  const nb = v && v.buildings ? v.buildings.length : 0;
  if (!(nt + nb) || terrain.sceneryFor !== state.stage) return null;
  return boxRow("scenery", boxSwatch("background:#43a047"), t("map.box.scenery", { trees: nt, buildings: nb }), t("map.box.scenery.title"));
};
terrain.applyScenery = function () {
  planting.draw();
  const step = onBoxStep();
  const selection = terrain.scenerySelection;
  const belongs = step && terrain.sceneryFor === state.stage;
  const on = (boxOn("scenery") || selection) && belongs && terrain.sceneryLayer.getLayers().length > 0;
  if (on) terrain.sceneryLayer.addTo(map);
  else map.removeLayer(terrain.sceneryLayer);
  const exclusions = terrain.scenery && terrain.scenery.config && terrain.scenery.config.tree_exclusions;
  // Keep saved exclusion outlines visible even when the exclusion removed the last tree (and the legend row disappeared).
  if (belongs && (selection || (exclusions && exclusions.length))) terrain.scenerySelectionLayer.addTo(map);
  else map.removeLayer(terrain.scenerySelectionLayer);
};

// the language changed (Settings): what this file drew, drawn again from what it has (no call to the app)
onLanguage(() => {
  terrain.markViews();
  for (const set of PROP_SETS.filter((s) => s.kinds.length)) {
    terrain.setKindTitle(set);
  }
  terrain.rowCard.hidden = true;
  if (!terrain.picker.hidden) terrain.closePicker();
  if (!onTerrainStep()) return;
  terrain.showPart();
  if (!state.stage) return terrain.none();
  // only what was read for the stage selected: while another one is being read, its words (and no half-done add or cut
  // left without its marker: render() draws the map again)
  if (terrain.look && terrain.lookFor === state.stage) {
    terrain.cancelAdd(true);
    terrain.render();
  } else $("terrain-meta").replaceChildren(el("div", { className: "muted", textContent: t("terrain.reading") }));
  terrain.drawScenery();
  if (terrain.gap.i !== null || terrain.gap.tool) terrain.gap.render();
});
