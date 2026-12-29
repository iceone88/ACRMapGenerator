"use strict";
// --- compare with the aerial: toggles and keys (R route, M marks, B background, hold Space to peek) ---
let baseName = "OpenStreetMap";
// known by its own name (bases), not by the layers menu's, which is in the language chosen (labelLayers)
map.on("baselayerchange", (e) => (baseName = Object.keys(bases).find((n) => bases[n] === e.layer) || e.name));
function setBase(name) {
  map.removeLayer(bases[baseName]);
  bases[name].addTo(map);
  map.fire("baselayerchange", { name, layer: bases[name] });
  updateTools();
}
// B: the map, or the sharpest imagery here (the country's own aerial where there is one, else aerial / satellite)
function nextBase() {
  if (baseName !== "OpenStreetMap") return setBase("OpenStreetMap");
  const names = shownBases();
  setBase(SHARPEST.find((n) => names.includes(n)) || "Aerial / satellite");
}
// a country's own backgrounds are in the menu while the map's centre is in that country; leaving it with one of
// them on goes back to the aerial / satellite one
const listed = new Set(shownBases());
function listNational() {
  const view = map.getBounds();
  for (const [layer, area] of OVER_SATELLITE) {
    const g = bases["Aerial / satellite"];
    if (area.intersects(view)) g.hasLayer(layer) || g.addLayer(layer);
    else if (g.hasLayer(layer)) g.removeLayer(layer);
  }
  for (const [name, area] of Object.entries(NATIONAL)) {
    const here = area.contains(map.getCenter());
    if (here && !listed.has(name)) {
      layersControl.addBaseLayer(bases[name], name);
      listed.add(name);
    } else if (!here && listed.has(name)) {
      if (baseName === name) setBase("Aerial / satellite");
      layersControl.removeLayer(bases[name]);
      listed.delete(name);
    }
  }
}
map.on("moveend", listNational);
// zoomed in where a country's servers may not answer from here: asked now, so that a Fetch need not wait (reach_check)
const ASKED_FIRST = []; // [west, south, east, north], from backgrounds()
const ASK_ZOOM = 9;
function askAhead() {
  const { lng, lat } = map.getCenter();
  if (map.getZoom() >= ASK_ZOOM && ASKED_FIRST.some(([w, s, e, n]) => w <= lng && lng <= e && s <= lat && lat <= n))
    window.pywebview.api.reach_check(lng, lat).then((asked) => asked === true && pullLog());
}
map.on("moveend", askAhead);
const routeOn = { value: true };
function setRoute(on) {
  routeOn.value = on;
  for (const g of [layers.route, layers.overview]) on ? g.addTo(map) : map.removeLayer(g);
  on && view.sideRoads !== false ? layers.side.addTo(map) : map.removeLayer(layers.side); // the legend can hide them
  if (!on) map.removeLayer(layers.osm);
  updateTools();
}
// the elevation graph under the map (Route, Terrain, Build; in Pacenotes its timeline): G shows or hides it, kept between runs
function toggleProfile(on = document.body.classList.contains("no-profile")) {
  document.body.classList.toggle("no-profile", !on);
  localStorage.setItem("acrmg.profile.off", on ? "" : "1");
  map.invalidateSize();
  if (on && typeof redrawProfile === "function") redrawProfile();
  if (on && state.stepNo === STEP.notes) notes.timeline();
  updateTools();
}
if (localStorage.getItem("acrmg.profile.off")) document.body.classList.add("no-profile");
function setMarks(on) {
  on ? layers.marks.addTo(map) : map.removeLayer(layers.marks);
  updateTools();
}
// Props' kinds, by way of placing (a line: two clicks along the road; points: a line's, anywhere; a point: one) and by what they are for: a button
// each on the map, its picker listing the kinds (issue #125). Sets with no kinds yet show no button. The rally day's
// are its categories (rally_kinds.js RALLY_CATEGORIES: cat), named in the language chosen (props.category.<cat>).
// side: those that follow the road, two clicks along it (Side props), under their own caption on the map apart from
// those put anywhere (Free props)
const PROP_SETS = [
  { id: "road-lines", side: true, name: "Guardrails and fences", how: "line", kinds: ["guardrail", "parapet", "wire_fence", "wooden_fence", "barbed_net"] },
  { id: "road-barriers", side: true, name: "Roadside barriers", how: "line", kinds: ["crowd_barrier_line"] },
  { id: "road-tapes", side: true, name: "Roadside tapes and nets", how: "line", kinds: ["tape_line", "barbed_wire", "safety_net"] },
  { id: "rally-tapes", cat: "tapes", name: "Rally tapes", how: "points" },
  { id: "rally-crowd-barriers", cat: "crowd_barriers", name: "Crowd barriers", how: "points" },
  { id: "control", cat: "control", name: "Control signs", how: "point" },
  { id: "safety", cat: "safety", name: "Safety points", how: "point" },
  { id: "objects", cat: "objects", name: "Objects", how: "point" },
  { id: "barriers", cat: "barriers", name: "Barriers", how: "point" },
  { id: "course", cat: "course", name: "Course marking", how: "point" },
  { id: "chicane", cat: "chicane", name: "Chicane", how: "point" },
  { id: "bales", cat: "bales", name: "Hay and straw bales", how: "point" },
  { id: "vehicles", cat: "vehicles", name: "Vehicles", how: "point" },
  { id: "spectators", cat: "spectators", name: "Spectators", how: "point" },
  { id: "scenery", cat: "scenery", name: "Objects and scenery", how: "point" },
  { id: "branches", cat: "branches", name: "Fallen branches", how: "point" },
  { id: "trees", cat: "trees", name: "Trees and plants", how: "plant" },
];
for (const set of PROP_SETS.filter((s) => s.cat)) {
  const { cat, name } = set;
  set.kinds = RALLY_CATEGORIES[cat].kinds;
  Object.defineProperty(set, "name", { get: () => rallyText(`props.category.${cat}`, name), enumerable: true });
}
// the boards' pictures (ICONS draws them on their board; a badge on the map shows them alone: rally.js)
const SIGN_ART = {
  radio_point: '<path d="M11 4l-3 4h3l-2 4" />',
  radio_warning: '<path d="M11 4l-3 4h3l-2 4" stroke-dasharray="2 1.5" />',
  medical_point: '<path d="M10 5v6M7 8h6" />',
  medical_warning: '<path d="M10 5v6M7 8h6" stroke-dasharray="2 1" />',
  start: '<path d="M8 12V4l5 2-5 2" />',
  time_control: '<circle cx="10" cy="8" r="3.5" /><path d="M10 6v2l1 1" />',
  zone_end: '<path d="M6 11l6-6M9 11l5-5" />',
  finish_warning: '<path d="M7 5h2v2H7zM11 5h2v2h-2zM9 8h2v2H9z" stroke-width="1" />',
  finish: '<path d="M7 5h2v2H7zM11 5h2v2h-2zM9 8h2v2H9z" fill="currentColor" stroke-width="1" />',
  stop_3: '<path d="M6 5h8M6 8h8M6 11h8" />',
  stop_2: '<path d="M6 6.5h8M6 9.5h8" />',
  stop_1: '<path d="M6 8h8" />',
  stop: '<path d="M8 4.5h4l2 2v3l-2 2H8l-2-2v-3z" fill="currentColor" />',
};
// the map's tools in three groups: what shows (view), what is edited (one mode at a time), and tools. Icons with
// their key in the corner; the title says what each does.
const ICONS = {
  house: '<path d="M4 10.5L11 4l7 6.5M6 9.5V18h10V9.5M9.5 18v-4.5h3V18" />',
  arch: '<path d="M3 19V4h16v15M6 19V8h10v11" />',
  boulder: '<path d="M3 18l2-8 6-4 6 3 2 9z" />',
  fallen_branch: '<path d="M3 16l16-5M9 14l2-5M14 12.5l4 4" />',
  route: '<path d="M3 15c4 0 4-10 8-10s4 10 6 10" />',
  marks: '<path d="M10 17s-5-5-5-8.5a5 5 0 0 1 10 0C15 12 10 17 10 17z" /><circle cx="10" cy="8.5" r="1.6" />',
  editMarks:
    '<path d="M8 16s-4-4.2-4-7a4 4 0 0 1 8 0c0 1.2-.7 2.6-1.5 3.8" /><path d="M12.5 16.5l4.5-4.5 1.5 1.5-4.5 4.5h-1.5z" />',
  line: '<path d="M3 15l5-8 5 5 4-8" /><circle cx="3" cy="15" r="1.5" /><circle cx="8" cy="7" r="1.5" /><circle cx="13" cy="12" r="1.5" /><circle cx="17" cy="4" r="1.5" />',
  sideAdd: '<path d="M7 18V10L3 4M7 10l6-6" /><path d="M14 12v6M11 15h6" />',
  zone: '<path d="M4 6l11-3 2 11-11 3z" stroke-dasharray="2.5 2" />',
  edges: '<path d="M3 17C7 12 8 6 7 3" /><path d="M13 17c-1-5 1-10 4-14" /><path d="M10 15v-2M10 10V8M10 5V3" stroke-dasharray="1 0" />',
  measure: '<path d="M3 13l10-10 4 4-10 10z" /><path d="M6 10l1.5 1.5M8.5 7.5l1.5 1.5M11 5l1.5 1.5" />',
  base: '<path d="M10 3l8 4-8 4-8-4z" /><path d="M2 11l8 4 8-4" />',
  guardrail: '<path d="M2 7.5h16M2 11h16" /><path d="M5 7.5V17M10 7.5V17M15 7.5V17" />',
  ditch: '<path d="M1 8h6l2.5 5.5h1L13 8h6" /><path d="M8.5 11.5h3" stroke-dasharray="1 1.5" />',
  wall: '<path d="M3 3.5h14v14H3z" /><path d="M3 8h14M3 12.5h14M8 3.5V8M12 8v4.5M8 12.5v5" />',
  parapet: '<path d="M2 5.5h16v5.5H2z" /><path d="M7 5.5V11M12 5.5V11" /><path d="M2 16c2-1.5 4 1.5 6 0s4 1.5 6 0 3 1 4 0" />',
  rockface: '<path d="M2 17l2.5-5 3.5 1 2-5.5 4 3 4 6.5z" /><path d="M8 13l2 4" />',
  wire_fence: '<path d="M4 4v13M16 4v13M4 5h12" /><path d="M4 8l12 8M16 8L4 16M4 12l8 5M16 12l-8 5" stroke-width="1" />',
  wooden_fence: '<path d="M4 3v15M15 3v15" /><path d="M2 7l16-1M2 12.5l16-1" stroke-width="2.2" />',
  barbed_net: '<path d="M4 5v13M16 5v13" stroke-width="2" /><path d="M2 9h16M2 12h16M2 15h16M7 8v8M10 8v8M13 8v8" stroke-width="0.8" /><path d="M2 5h16M6 3.5v3M10 3.5v3M14 3.5v3" stroke-width="1" />',
  crowd_barrier_line: '<path d="M3 6h14v9H3z" /><path d="M6 6v9M9 6v9M12 6v9M15 6v9" stroke-width="1" /><path d="M2 18l2-3M18 18l-2-3" />',
  // the rally day's (rally_kinds.js)
  crowd_barrier: '<path d="M3 6h14v9H3z" /><path d="M6 6v9M9 6v9M12 6v9M15 6v9" stroke-width="1" /><path d="M2 18l2-3M18 18l-2-3" />',
  tape_line: '<path d="M4 4v14M16 4v14" /><path d="M4 7c4 2.5 8 2.5 12 0" stroke-dasharray="3 2" stroke-width="2.4" />',
  barbed_wire: '<path d="M4 3l.8 7-.8 8M16 3l-.8 7 .8 8" /><path d="M4 6c4 1.5 8 1.5 12 0M4 11c4 1.5 8 1.5 12 0" stroke-width="1" /><path d="M7 6l2 2M9 6l-2 2M12 6l2 2M14 6l-2 2M7 11l2 2M9 11l-2 2M12 11l2 2M14 11l-2 2" stroke-width=".8" />',
  safety_net: '<path d="M4 4v14M16 4v14" /><path d="M4 6h12M4 13h12" stroke-width="1.4" /><path d="M5 13l3.5-7 3.5 7 3.5-7M5 6l3.5 7 3.5-7 3.5 7" stroke-width=".7" />',
  tape: '<path d="M4 4v14M16 4v14" /><path d="M4 7c4 2.5 8 2.5 12 0" stroke-dasharray="3 2" stroke-width="2.4" />',
  no_public: '<circle cx="10" cy="8" r="6" /><path d="M6 12l8-8M10 14v4" />',
  junction_arrow: '<path d="M11.5 9.5V18" /><path d="M3 7l12-4v8z" />',
  distance_sign: '<path d="M2.5 3h15v9h-15zM10 12v6" /><path d="M6 5.8v3.6M9.4 5.8h1.6v3.6H9.4zM13.2 5.8h1.6v3.6h-1.6z" stroke-width="1.2" />',
  jump_measure: '<path d="M4 3h12v9H4zM10 12v6" /><path d="M6 9.5c2-5 6-5 8 0" stroke-width="1.3" stroke-dasharray="2 1.4" />',
  corner_cut: '<path d="M10 2v10M7 12h6v6H7zM9 4.5h2" />',
  canopy_tent: '<path d="M3 9L10 3l7 6zM3 9v2h14V9M4.5 11v7M15.5 11v7" />',
  plastic_barrier: '<path d="M5 6h10l2.5 10h-15zM4 11h12" />',
  hay_bale: '<circle cx="10" cy="10" r="7.5" /><path d="M4.5 5q5.5 3 11 0M4.5 15q5.5-3 11 0" />',
  straw_bale: '<circle cx="10" cy="10" r="7.5" /><path d="M10 10c1-1.5 3 0 2 2s-5 1.5-5-1.5 4-5 6.5-3" />',
  hay_bale_standing: '<path d="M4 17V5q0-2.5 6-2.5T16 5v12z" /><path d="M4 5q6 2.5 12 0M4 11h12" />',
  straw_bale_standing: '<path d="M4 17V7q0-2.5 6-2.5T16 7v10z" /><path d="M4 7q6 2.5 12 0M4 12h12" />',
  tree_broadleaf: '<path d="M10 18v-7M10 14l3-2" /><path d="M10 2.5a4 4 0 0 1 3.8 2.8A3.6 3.6 0 0 1 13 12H7a3.6 3.6 0 0 1-.8-6.7A4 4 0 0 1 10 2.5z" />',
  tree_conifer: '<path d="M10 18v-3M10 2l3.5 5h-2l3.5 4h-2l3 4H4l3-4H5l3.5-4h-2z" />',
  tree_olive: '<path d="M10 18v-7M10 14l-3-3" /><ellipse cx="10" cy="7" rx="7" ry="4.5" />',
  tree_cypress: '<path d="M10 18v-2" /><ellipse cx="10" cy="9" rx="3" ry="7" />',
  tree_blackmaple: '<path d="M10 18v-7M10 14l3-2" /><path d="M10 2.5a4 4 0 0 1 3.8 2.8A3.6 3.6 0 0 1 13 12H7a3.6 3.6 0 0 1-.8-6.7A4 4 0 0 1 10 2.5z" />',
  tree_blackpine: '<path d="M10 18v-3M10 2l3.5 5h-2l3.5 4h-2l3 4H4l3-4H5l3.5-4h-2z" />',
  tree_cypress_wild: '<path d="M10 18v-2" /><ellipse cx="10" cy="9" rx="3" ry="7" />',
  tree_larch: '<path d="M10 18v-3M10 2l3.5 5h-2l3.5 4h-2l3 4H4l3-4H5l3.5-4h-2z" />',
  tree_silverbirch: '<path d="M10 18v-7M10 14l3-2" /><path d="M10 2.5a4 4 0 0 1 3.8 2.8A3.6 3.6 0 0 1 13 12H7a3.6 3.6 0 0 1-.8-6.7A4 4 0 0 1 10 2.5z" />',
  tree_spruce: '<path d="M10 18v-3M10 2l3.5 5h-2l3.5 4h-2l3 4H4l3-4H5l3.5-4h-2z" />',
  tree_spruce_monte_carlo: '<path d="M10 18v-3M10 2l3.5 5h-2l3.5 4h-2l3 4H4l3-4H5l3.5-4h-2z" />',
  tree_spruce_sweden: '<path d="M10 18v-3M10 2l3.5 5h-2l3.5 4h-2l3 4H4l3-4H5l3.5-4h-2z" />',
  tree_spruce_wales: '<path d="M10 18v-3M10 2l3.5 5h-2l3.5 4h-2l3 4H4l3-4H5l3.5-4h-2z" />',
  tree_aleppo_pine: '<path d="M10 18v-3M10 2l3.5 5h-2l3.5 4h-2l3 4H4l3-4H5l3.5-4h-2z" />',
  tree_fig: '<path d="M10 18v-7M10 14l-3-3" /><ellipse cx="10" cy="7" rx="7" ry="4.5" />',
  tree_smoketree: '<path d="M10 18v-7M10 14l-3-3" /><ellipse cx="10" cy="7" rx="7" ry="4.5" />',
  tree_bush: '<path d="M3 17a3.5 3.5 0 0 1 2-6 5 5 0 0 1 9.5-.5A3.5 3.5 0 0 1 17 17z" />',
  tree_grass: '<path d="M3 17l1-6 2 6 1-9 2 9 2-7 1 7 2-10 1 10 2-6" />',
  tree_dry_grass: '<path d="M3 17l-1-5 4 5-1-8 4 8 1-9 2 9 3-8-1 8 4-5-2 5" />',
  tree_tall_grass: '<path d="M4 18c0-6 0-10-2-13M8 18c0-8 0-12 1-16M12 18c0-7 1-11 3-13M16 18c0-4 0-6 2-8" />',
  tree_gravel: '<circle cx="4" cy="15" r="1.5" /><circle cx="9" cy="13" r="1.8" /><circle cx="15" cy="15" r="1.6" /><circle cx="6" cy="9" r="1.2" /><circle cx="13" cy="9" r="1.4" /><circle cx="11" cy="17" r="1" />',
  tree_stones: '<path d="M2 16l2-5 5 1 2 4zM11 16l2-8 4 1 1 7zM6 9l2-3 3 1v3z" />',
  spectator_group: '<circle cx="6" cy="4.5" r="2" /><circle cx="14" cy="4.5" r="2" /><path d="M3 11c0-4.5 6-4.5 6 0M11 11c0-4.5 6-4.5 6 0" /><path d="M2 12v6M18 12v6" /><path d="M2 14.5h16" stroke-dasharray="3 2" stroke-width="2.2" />',
  spectator: '<circle cx="10" cy="5" r="2.6" /><path d="M6 12c0-5 8-5 8 0M8 11v7M12 11v7" />',
  ambulance: '<path d="M4.2 15H2.5V5.5a1 1 0 0 1 1-1H12c1 0 1.8.4 2.4 1.2L17 9.5l1 .5c.5.3.8.8.8 1.4V15h-1.7M7.8 15h5.7" /><circle cx="6" cy="15" r="1.8" /><circle cx="15.3" cy="15" r="1.8" /><path d="M7.5 7v4M5.5 9h4" />',
  intervention_car: '<path d="M4.2 14.5H2.3v-4c0-.6.2-1 .6-1.5L5 6.4c.4-.6 1-.9 1.8-.9h4.6c.8 0 1.5.3 2 .8l2.8 2.9 1.8.5c.7.2 1.1.7 1.1 1.4v3.4h-2M7.8 14.5h5.7" /><circle cx="6" cy="14.5" r="1.8" /><circle cx="15.3" cy="14.5" r="1.8" /><path d="M3.5 9.2H16M9.5 5.6v3.5" stroke-width="1.2" />',
  service_car: '<path d="M4.2 14.5H2.3v-4c0-.6.2-1 .6-1.5L5 6.4c.4-.6 1-.9 1.8-.9h4.6c.8 0 1.5.3 2 .8l2.8 2.9 1.8.5c.7.2 1.1.7 1.1 1.4v3.4h-2M7.8 14.5h5.7" /><circle cx="6" cy="14.5" r="1.8" /><circle cx="15.3" cy="14.5" r="1.8" /><path d="M3.5 9.2H16M9.5 5.6v3.5" stroke-width="1.2" /><path d="M8 3.2h3.5" stroke-width="2" />',
  parked_car: '<path d="M4.2 14.5H2V12c0-.8.5-1.3 1.2-1.5L5.5 10l2-2.4c.4-.5 1-.8 1.6-.8h2.6c.7 0 1.3.3 1.8.7L16 10l1.6.4c.8.2 1.4.8 1.4 1.6v2.5h-1.9M7.8 14.5h5.7" /><circle cx="6" cy="14.5" r="1.8" /><circle cx="15.3" cy="14.5" r="1.8" /><path d="M5.5 10H16M10.5 6.9V10" stroke-width="1.2" />',
  crew_van: '<path d="M4.2 15H2.5V5.5a1 1 0 0 1 1-1H12c1 0 1.8.4 2.4 1.2L17 9.5l1 .5c.5.3.8.8.8 1.4V15h-1.7M7.8 15h5.7" /><circle cx="6" cy="15" r="1.8" /><circle cx="15.3" cy="15" r="1.8" /><path d="M16.4 9.8H12V7" stroke-width="1.2" />',
  recovery_tractor: '<circle cx="6" cy="13" r="4.2" /><circle cx="6" cy="13" r="1" /><circle cx="15.8" cy="15" r="2.2" /><path d="M3.5 3.5h7M4.5 8.6V3.5M9.8 3.5l1.2 5h4.7c.8 0 1.3.5 1.3 1.3v2.7M10.4 13.5h3.6" />',
  bale_left: '<rect x="3" y="4" width="14" height="13" rx="2" /><path d="M9 7l-3 3.5L9 14M14 7l-3 3.5 3 3.5" stroke-width="2" />',
  bale_right: '<rect x="3" y="4" width="14" height="13" rx="2" /><path d="M6 7l3 3.5L6 14M11 7l3 3.5-3 3.5" stroke-width="2" />',
  chevron_left: '<path d="M2 5h16v8H2zM5 13v4M15 13v4" /><path d="M8 6.5L6 9l2 2.5M13 6.5L11 9l2 2.5" />',
  chevron_right: '<path d="M2 5h16v8H2zM5 13v4M15 13v4" /><path d="M7 6.5L9 9l-2 2.5M12 6.5L14 9l-2 2.5" />',
  cone: '<path d="M10 3l4 13H6zM3 16.5h14M8 10h4" />',
  ...Object.fromEntries(Object.entries(SIGN_ART).map(([k, art]) => [k, `<path d="M3 2h14v12H3zM7 14v4M13 14v4" />${art}`])),
  points: '<path d="M4 15C5 8 8 12 10 9s3-5 5-4" /><circle cx="4" cy="16" r="1.8" fill="currentColor" /><circle cx="10" cy="9" r="1.8" fill="currentColor" /><circle cx="16" cy="5" r="1.8" fill="currentColor" />',
  profile: '<path d="M2 16l4-6 3 3 4-8 5 7" /><path d="M2 18h16" />',
};
const Tools = L.Control.extend({
  options: { position: "topleft" },
  onAdd() {
    const d = L.DomUtil.create("div", "map-tools");
    let bar = null;
    // captions and titles by their keys (map.json): labelTools puts them in the language chosen
    const group = (id, caption) => {
      const g = L.DomUtil.create("div", "tools-group", d);
      g.id = id;
      L.DomUtil.create("div", "tools-cap", g).dataset.cap = caption;
      bar = L.DomUtil.create("div", "leaflet-bar", g);
    };
    const mk = (id, icon, key, title, fn) => {
      const b = L.DomUtil.create("a", "", bar);
      b.id = id;
      b.href = "#";
      if (title) Object.assign(b.dataset, { tip: title, key });
      b.innerHTML = `<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${ICONS[icon]}</svg>${key ? `<span class="key">${key}</span>` : ""}`;
      L.DomEvent.on(b, "click", (e) => {
        L.DomEvent.preventDefault(e);
        if (e.target.closest(".tool-card")) return; // the picture beside it is not the button
        fn(e);
      });
      return b;
    };
    group("tools-view", "map.tools.view");
    mk("tool-route", "route", "R", "map.tools.route", () => setRoute(!map.hasLayer(layers.route)));
    mk("tool-marks", "marks", "M", "map.tools.marks", () => setMarks(!map.hasLayer(layers.marks)));
    group("tools-edit", "map.tools.edit");
    mk("tool-edit", "editMarks", "E", "map.tools.editMarks", () => toggleEdit());
    mk("tool-line", "line", "L", "", () => (state.stepNo === STEP.build ? togglePins() : onTerrainStep() ? terrain.lineEdit() : toggleLine())); // its title: updateTools
    mk("tool-points", "points", "P", "map.tools.points", () => toggleLine(undefined, true));
    mk("tool-sideadd", "sideAdd", "A", "map.tools.sideAdd", () => sideDraw.toggle());
    mk("tool-zone", "zone", "Z", "map.tools.zone", () => zone.toggle());
    mk("tool-edges", "edges", "W", "map.tools.edges", () => {
      if (onTerrainStep()) terrain.cancelAdd(true);
      edgeEdit.toggle();
    });
    group("tools-tools", "map.tools.tools");
    mk("tool-measure", "measure", "D", "map.tools.measure", () => measure.toggle());
    mk("tool-profile", "profile", "G", "map.tools.profile", () => toggleProfile());
    mk("tool-base", "base", "B", "", nextBase); // its title: updateTools
    // Terrain: one of each kind put beside the road by hand (its picture shows on the mouse over; terrain.js)
    group("tools-roadside", "map.tools.roadside");
    for (const kind of ["ditch", "wall", "rockface"]) mk(`tool-add-${kind}`, kind, "", "", () => terrain.startAdd(kind)).dataset.add = kind;
    // Props: a split button per set (PROP_SETS): the kind used last, ▾ the others (terrain.js); those that follow the
    // road under one caption, those put anywhere under another
    for (const [id, caption, side] of [["tools-props-side", "map.tools.propsSide", true], ["tools-props", "map.tools.propsFree", false]]) {
      group(id, caption);
      for (const set of PROP_SETS.filter((s) => s.kinds.length && !!s.side === side)) {
        const b = mk(`tool-set-${set.id}`, set.kinds[0], "", "", (e) => (e.target.closest(".caret") ? terrain.openPicker(set, b) : terrain.startAdd(b.dataset.add, b.dataset.model || null)));
        b.dataset.set = set.id;
        b.classList.add("split");
      }
    }
    L.DomEvent.disableClickPropagation(d);
    L.DomEvent.disableScrollPropagation(d); // scrolling the long Props toolbar must not zoom the map
    return d;
  },
});
new Tools().addTo(map);

// The Props tool sets can exceed a short map viewport (especially Free props: scenery and trees are last).
// Keep the full toolbar reachable inside the map and update its height when the map/profile is resized.
const mapToolsElement = document.querySelector(".map-tools");
const fitMapTools = () => {
  if (!mapToolsElement) return;
  mapToolsElement.style.maxHeight = `${Math.max(80, map.getSize().y - 20)}px`;
};
fitMapTools();
map.on("resize", fitMapTools);
new ResizeObserver(fitMapTools).observe(map.getContainer());
// the map tools' captions and titles in the language chosen (those set as things change: updateTools)
function labelTools() {
  for (const c of document.querySelectorAll(".map-tools .tools-cap")) c.textContent = t(c.dataset.cap);
  for (const b of document.querySelectorAll(".map-tools a[data-tip]")) b.title = b.dataset.key ? `${t(b.dataset.tip)} (${b.dataset.key})` : t(b.dataset.tip);
  updateTools();
}
onLanguage(labelTools);
// the layers button and + / − start level with the left tools' first button (under the place search)
function alignRightTools() {
  const bar = [...document.querySelectorAll(".map-tools .leaflet-bar")].find((b) => b.offsetParent && b.closest(".tools-group").style.display !== "none");
  const corner = map.getContainer().querySelector(".leaflet-top.leaflet-right");
  if (!bar || !corner) return;
  const top = bar.getBoundingClientRect().top - map.getContainer().getBoundingClientRect().top - 10; // 10: the control's own margin
  corner.style.top = `${Math.max(0, Math.round(top))}px`;
}
new ResizeObserver(() => alignRightTools()).observe(document.querySelector(".map-tools"));
function updateTools() {
  const set = (id, on) => {
    const b = document.getElementById(id);
    if (b) b.classList.toggle("off", !on);
  };
  set("tool-route", map.hasLayer(layers.route));
  set("tool-marks", map.hasLayer(layers.marks));
  const eb = document.getElementById("tool-edit");
  if (eb) eb.classList.toggle("active", state.edit);
  const lb = document.getElementById("tool-line");
  if (lb) {
    const step2 = state.stepNo === STEP.build;
    lb.classList.toggle("active", step2 ? typeof build !== "undefined" && build.pinEdit : state.lineEdit && !state.linePoints);
    lb.title = t(step2 ? "map.tools.line.build" : "map.tools.line");
  }
  const rp = document.getElementById("tool-points");
  if (rp) {
    rp.classList.toggle("active", state.linePoints);
    rp.style.display = state.stepNo === STEP.route ? "" : "none";
  }
  const mb = document.getElementById("tool-measure");
  if (mb) mb.classList.toggle("active", measure.on);
  const ab = document.getElementById("tool-sideadd");
  if (ab) ab.classList.toggle("active", isOn(() => sideDraw.on));
  const zb = document.getElementById("tool-zone");
  if (zb) zb.classList.toggle("active", isOn(() => zone.on));
  const wb = document.getElementById("tool-edges");
  if (wb) wb.classList.toggle("active", isOn(() => edgeEdit.on));
  requestAnimationFrame(alignRightTools);
  const rg = document.getElementById("tools-roadside");
  if (rg) rg.style.display = state.stepNo === STEP.terrain ? "" : "none";
  for (const id of ["tools-props-side", "tools-props"]) {
    const pg = document.getElementById(id);
    if (pg) pg.style.display = state.stepNo === STEP.props ? "" : "none";
  }
  const pb = document.getElementById("tool-profile");
  if (pb) {
    pb.classList.toggle("off", document.body.classList.contains("no-profile"));
    pb.style.display = [STEP.route, STEP.terrain, STEP.props, STEP.notes, STEP.build].includes(state.stepNo) ? "" : "none"; // where there is one
  }
  const b = document.getElementById("tool-base");
  if (b) b.title = t(baseName === "OpenStreetMap" ? "map.tools.base.toImagery" : "map.tools.base.toMap", { name: baseLabel(baseName) });
  updateModeBanner();
}

// a mode's flag, false while its object is not made yet (updateTools runs before the script's end)
function isOn(get) {
  try {
    return !!get();
  } catch (_) {
    return false;
  }
}
// while a mode takes the map's clicks, a band over the map says which and how to leave it
function updateModeBanner() {
  const box = document.getElementById("mode-banner");
  if (!box) return;
  const step2 = state.stepNo === STEP.build;
  // [on, its key in map.json: the mode's name, and .help how to use it and leave it]
  const modes = [
    [isOn(() => sideDraw.on), "map.mode.sideAdd"],
    [isOn(() => zone.on), "map.mode.zone"],
    [state.edit, "map.mode.marks"],
    [isOn(() => edgeEdit.on), "map.mode.edges"],
    [!step2 && state.linePoints, "map.mode.points"],
    [!step2 && state.lineEdit, "map.mode.line"],
    [step2 && isOn(() => build.pinEdit), "map.mode.refine"],
    [measure.on, "map.mode.measure"],
  ];
  const on = modes.find((m) => m[0]);
  box.hidden = !on;
  if (on) box.replaceChildren(el("b", { textContent: t(on[1]) }), el("span", { textContent: ` · ${t(`${on[1]}.help`)}` }));
}
let peek = null; // [layer, the group or map it was taken from] hidden while Space is held
// keys go where the mouse is: over the map (or the 3D view over it), what was clicked before (a field, a list, a
// button) lets go of the focus, so the map's keys work; elsewhere a field keeps its keys (typing a name)
let overMap = false;
$("map-wrap").addEventListener("mouseenter", () => (overMap = true));
$("map-wrap").addEventListener("mouseleave", () => (overMap = false));
document.addEventListener(
  "keydown",
  () => {
    const f = document.activeElement;
    if (overMap && f && f !== document.body && !$("map-wrap").contains(f) && !f.closest("dialog")) f.blur();
  },
  true // before every other key handler
);
// a checkbox or button clicked with the mouse does not keep the focus: Space and Enter are the app's keys, not a
// second click on it (the keyboard can still tab to one: that keeps it)
document.addEventListener("click", (e) => {
  if (!e.detail) return; // from the keyboard
  const c = e.target instanceof Element && e.target.closest("button, input[type=checkbox], input[type=radio]");
  if (c && !c.closest("dialog")) c.blur();
});
document.addEventListener("keydown", (e) => {
  const f = document.activeElement; // the focus now (let go of above when the mouse is over the map)
  // typing in a field: not one hidden since (e.g. the 3D view's boxes, kept focused once the map is back)
  const inField = f instanceof Element && f.closest("input, select, textarea") && f.getClientRects().length > 0;
  const redoKey = (e.ctrlKey || e.metaKey) && (e.key.toLowerCase() === "y" || (e.shiftKey && e.key.toLowerCase() === "z"));
  // a slider or a list on a card over the map has nothing of its own to undo
  const typing = inField && !f.matches(".rally-card :is(select, input[type=range])");
  if (!typing && redoKey) {
    e.preventDefault();
    if (state.stepNo === STEP.build) {
      const lineRedo = build.redo.length && state.stage && build.vertsKey === state.stage.label;
      if (build.pinEdit || lineRedo) redoManual();
      else redoEdit();
      return;
    }
    if (state.stepNo === STEP.route) redoEdit();
    return;
  }
  if (!typing && (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
    e.preventDefault();
    if (state.stepNo === STEP.build) {
      const lineUndo = build.undo.length && state.stage && build.vertsKey === state.stage.label;
      if (build.pinEdit || lineUndo) undoManual(); // the line refined (also by Use on a LiDAR suggestion)
      else undoEdit(); // e.g. a side road changed in Build
      return;
    }
    if (state.stepNo === STEP.notes) return notes.undoLast();
    if (state.stepNo === STEP.replay) return replay.undoLast();
    if (drawing.on) return drawing.undoChange();
    if (isOn(() => edgeEdit.on)) return edgeEdit.undo();
    if (onTerrainStep() && !state.lineEdit) return terrain.undoLast();
    undoEdit();
    return;
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "f" && state.stepNo === STEP.route && !$("map").hidden) {
    e.preventDefault();
    placeSearch.focus();
    return;
  }
  if ((e.ctrlKey || e.metaKey) && ["1", "2", "3", "4", "5", "6", "7", "8"].includes(e.key)) {
    e.preventDefault();
    setStep(+e.key);
    return;
  }
  if ((e.ctrlKey || e.metaKey) && e.key === "`") {
    e.preventDefault();
    showLog();
    return;
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
    e.preventDefault();
    saveFile();
    return;
  }
  // no reload: it would lose unsaved edits (left on with ACRMG_GUI_DEBUG=1)
  if ((e.key === "F5" || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "r")) && !(state.info && state.info.debug)) {
    e.preventDefault();
    return;
  }
  if (inField || e.ctrlKey || e.altKey || e.metaKey) return;
  const k = e.key.toLowerCase();
  if (state.stepNo === STEP.notes && !notes.drive && k === " " && !e.repeat) {
    e.preventDefault();
    return notes.playToggle(); // Map: play / pause the calls along the road
  }
  if (state.stepNo === STEP.notes && notes.drive) {
    // Drive: Space plays / pauses, C changes the call there (Recce), ← → 50 m back / on, Esc closes the call's box
    if (k === " " && !e.repeat) {
      e.preventDefault();
      window.viewer3d.space();
    } else if (k === "c" && !e.repeat) notes.recce();
    else if (k === "escape") notes.closeRecce();
    else if (k === "arrowleft" || k === "arrowright") {
      e.preventDefault();
      window.viewer3d.step(k === "arrowleft" ? -50 : 50);
    }
    return;
  }
  if (state.stepNo === STEP.notes) {
    // the map's B (background) and D (measure), as in Route; S the surfaces' colours
    if (!e.repeat && k === "b") nextBase();
    else if (!e.repeat && k === "s" && !e.ctrlKey && !e.metaKey) $("legend-box-surfaces") && $("legend-box-surfaces").click();
    else if (!e.repeat && k === "g") toggleProfile();
    else if (!e.repeat && k === "d") measure.toggle();
    else if (k === "escape" && (measure.on || measure.points.length)) measure.escape();
    else if (k === "backspace" && measure.on) {
      e.preventDefault();
      measure.undo();
    }
    return;
  }
  if (state.stepNo === STEP.replay) return replay.key(e, k);
  if (onTerrainStep()) {
    // the line (L) and the road's edges (W) are edited here too, beside the roadside they decide
    if (k === " ") {
      // held: the roadside, the line and the edges away, the ground under them shows
      e.preventDefault();
      if (!peek) {
        peek = [terrain.layer, terrain.sceneryLayer, lineLayer, edgeLayer].filter((g) => map.hasLayer(g)).map((g) => [g, map]);
        peek.forEach(([g, from]) => from.removeLayer(g));
      }
    } else if (k === "escape" && (measure.on || measure.points.length)) measure.escape();
    else if (k === "backspace" && measure.on) {
      e.preventDefault();
      measure.undo();
    } else if (!e.repeat && k === "escape") {
      if (!terrain.picker.hidden) return terrain.closePicker();
      terrain.cancelAdd();
      if (state.lineEdit) terrain.lineEdit(false);
      if (isOn(() => edgeEdit.on)) edgeEdit.toggle(false);
    } else if (!e.repeat && k === "b") nextBase();
    else if (!e.repeat && k === "g") toggleProfile();
    else if (!e.repeat && k === "d") {
      terrain.cancelAdd(true);
      measure.toggle();
    }
    else if (!e.repeat && k === "l") terrain.lineEdit();
    else if (!e.repeat && k === "w") {
      terrain.cancelAdd(true);
      edgeEdit.toggle();
    }
    return;
  }
  if (state.stepNo === STEP.build && build.show === "3d") {
    if (k === " " && !e.repeat) {
      e.preventDefault();
      window.viewer3d && window.viewer3d.space();
    }
    return;
  }
  if (state.stepNo === STEP.build) {
    // the build view: B for the background, P to correct the line (pins), hold Space to hide the lines: over a
    // picture (terrain, canopy, point cloud) all of them, in the centre line view the centre line and the side roads
    if (sideDraw.on && !e.repeat && k === "enter") sideDraw.finish();
    else if (sideDraw.on && !e.repeat && k === "escape") sideDraw.cancel();
    else if (sideDraw.on && k === "backspace") {
      e.preventDefault();
      sideDraw.undo();
    } else if (!e.repeat && k === "a") sideDraw.toggle();
    else if (!e.repeat && k === "b") nextBase();
    else if (!e.repeat && k === "g") toggleProfile();
    else if (!e.repeat && k === "l") togglePins();
    else if (!e.repeat && k === "escape" && build.pinEdit) togglePins(false);
    else if (!e.repeat && k === "escape" && sideSel) clearSideSelection();
    else if (k === " ") {
      e.preventDefault();
      if (!peek) {
        const pg = peekGroups().filter((g) => build.layer.hasLayer(g));
        if (pg.length) peek = pg.map((g) => [g, build.layer]);
        else peek = map.hasLayer(build.layer) ? [[build.layer, map]] : [];
        peek.forEach(([g, from]) => from.removeLayer(g));
      }
    }
    return;
  }
  if (state.stepNo !== STEP.route) return; // the map's keys belong to Route
  if (k === " ") {
    e.preventDefault();
    if (!peek) {
      peek = [...Object.values(layers), highlight, lineLayer, edgeLayer].filter((g) => map.hasLayer(g)).map((g) => [g, map]);
      peek.forEach(([g, from]) => from.removeLayer(g));
    }
  } else if (!e.repeat && k === "r") setRoute(!map.hasLayer(layers.route));
  else if (!e.repeat && k === "m") setMarks(!map.hasLayer(layers.marks));
  else if (!e.repeat && k === "b") nextBase();
  else if (!e.repeat && k === "g") toggleProfile();
  else if (!e.repeat && k === "d") measure.toggle();
  else if (!e.repeat && k === "e") toggleEdit();
  else if (!e.repeat && k === "z") zone.toggle();
  else if (!e.repeat && k === "w") edgeEdit.toggle();
  else if (!e.repeat && k === "escape" && isOn(() => edgeEdit.on)) edgeEdit.toggle(false);
  else if (sideDraw.on && !e.repeat && k === "enter") sideDraw.finish();
  else if (sideDraw.on && !e.repeat && k === "escape") sideDraw.cancel();
  else if (sideDraw.on && k === "backspace") {
    e.preventDefault();
    sideDraw.undo();
  } else if (!e.repeat && k === "a") sideDraw.toggle();
  else if (!e.repeat && k === "escape" && sideSel && !zone.on && !drawing.on && !measure.on) clearSideSelection();
  else if (zone.on && !e.repeat && k === "enter") zone.finish();
  else if (zone.on && !e.repeat && k === "escape") zone.cancel();
  else if (zone.on && k === "backspace") {
    e.preventDefault();
    zone.undo();
  }
  else if (drawing.on && !e.repeat && k === "f") drawing.toggleFollow();
  else if (state.lineEdit && !e.repeat && k === "f") {
    drawing.follow = !drawing.follow;
    toggleLine(true, state.linePoints); // the hint says which
  }
  else if (drawing.on && k === "backspace") {
    e.preventDefault();
    drawing.undo();
  } else if (drawing.on && !e.repeat && k === "enter") drawing.finish();
  else if (drawing.on && !e.repeat && k === "escape") drawing.cancel();
  else if (!e.repeat && k === "n" && state.file) newStage();
  else if (!e.repeat && k === "l") toggleLine();
  else if (!e.repeat && k === "p" && !drawing.on) toggleLine(undefined, true);
  else if (!e.repeat && e.key === "F2" && state.stage) {
    e.preventDefault();
    startRename(state.stage);
  }
  else if (k === "escape" && (measure.on || measure.points.length)) measure.escape();
  else if (k === "backspace" && measure.on) {
    e.preventDefault();
    measure.undo();
  }
});
document.addEventListener("keyup", (e) => {
  if (e.key === " ") e.preventDefault();
  if (e.key === " " && peek) {
    // a group goes back only while its view still shows (a redraw meanwhile draws it anew)
    for (const [g, from] of peek) if (from === map || (peekGroups().includes(g) && !from.hasLayer(g))) from.addLayer(g);
    peek = null;
  }
});
updateTools();

const ll = (c) => [c[1], c[0]];
// a casing that contrasts with a line colour: white under dark lines, dark grey under pale ones (snow, concrete)
function casingFor(color) {
  const n = parseInt(color.slice(1), 16);
  const lum = 0.299 * ((n >> 16) & 255) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255);
  return lum > 170 ? "#3a3f45" : "#ffffff";
}
function surfaceColor(name) {
  const s = state.info && state.info.surfaces.find((x) => x.name === name);
  return s ? s.color : "#2e7dff";
}
// stages in one colour (default: Google Earth's yellow), or each in its own: the file's line colour, else a palette
const view = { oneColour: true, colour: "#fbc02d" };
try {
  const v = JSON.parse(localStorage.getItem("acrmg.view") || "{}");
  Object.assign(view, v);
} catch (_) {}
function saveView() {
  try {
    localStorage.setItem("acrmg.view", JSON.stringify(view));
  } catch (_) {}
}
// a stage's name as shown: its new name when renamed, else the file's
function shown(o) {
  return (o && (o.name || o.label)) || "";
}

// the stage's name in the tree; double-click (or F2 on the selected stage) to rename it
// code in bold, place light: "SS1 Maurines" (or folder "SS1" with description "Maurines")
function codeOf(o) {
  return shown(o).split(" ")[0];
}
function placeOf(o) {
  return (o && o.place) || shown(o).split(" ").slice(1).join(" ");
}
function stageName(o) {
  const span = el(
    "span",
    { className: "name", title: t("map.tree.rename.title") },
    el("b", { textContent: codeOf(o) }),
    placeOf(o) ? el("span", { className: "place", textContent: ` ${placeOf(o)}` }) : null
  );
  span.ondblclick = (e) => {
    e.stopPropagation();
    startRename(o, span);
  };
  return span;
}

function startRename(o, span) {
  span = span || $("tree").querySelector(`li[data-label="${CSS.escape(o.label)}"] .node.stage .name`);
  if (!span) return;
  const input = el("input", { className: "rename", value: shown(o) });
  let done = false;
  const finish = async (keep) => {
    if (done) return;
    done = true;
    const name = input.value.trim();
    if (keep && name && name !== shown(o)) {
      try {
        await api("rename", o.label, name);
        await refreshOutline(o);
        drawOverview();
        if (state.stage === o) {
          $("stage-title").textContent = shown(o);
          await loadPreview(); // the stage file id may have changed
        }
        return;
      } catch (e) {
        reportError(e.message);
      }
    }
    input.replaceWith(span);
  };
  input.onkeydown = (e) => {
    e.stopPropagation();
    if (e.key === "Enter") finish(true);
    else if (e.key === "Escape") finish(false);
  };
  input.onblur = () => finish(true);
  input.onclick = (e) => e.stopPropagation();
  span.replaceWith(input);
  input.focus();
  input.select();
}

function stageColor(o) {
  if (view.oneColour) return view.colour;
  return o.color || STAGE_COLORS[state.outlines.indexOf(o) % STAGE_COLORS.length];
}
// the stage's colour in the tree: a swatch, or (one colour per stage) a picker that saves into the file
function stageSwatch(o) {
  if (view.oneColour) return el("span", { className: "lineicon", style: `background:${stageColor(o)}` });
  const pick = el("input", { type: "color", className: "stage-colour", value: stageColor(o), title: t("map.tree.stageColour.title") });
  pick.onclick = (e) => e.stopPropagation();
  pick.onchange = async () => {
    try {
      await api("set_color", o.label, pick.value);
      await refreshOutline(o);
      drawOverview();
    } catch (e) {
      reportError(e.message);
    }
  };
  return pick;
}

// badges: a flag (start), 1 / 2 (splits), a chequered flag (finish), STOP (pictures: style.css); yellow surface tags (TS = TarmacSmooth, GF = GravelFine, ...)
function abbrev(name) {
  const caps = (name || "?").match(/[A-Z]/g);
  return caps ? caps.join("") : name.slice(0, 2);
}
function splitNumbers(marks) {
  let n = 0;
  return marks.map((m) => (m.timing === "split" ? ++n : null));
}
function badgeSpec(m, n) {
  if (m.timing) return { cls: `timing ${m.timing}`, text: m.timing === "split" ? String(n || "·") : "", size: [24, 24] };
  const text = abbrev(m.surface);
  return { cls: "surface", text, size: [Math.max(22, 10 + 8 * text.length), 18] };
}
// a surface as the lists show it: a road's with what it drives like, the game's stages that have it ("GravelHard · firm
// gravel, as in Wales"); the others by name
function surfaceLabel(name) {
  const like = t(`map.surface.like.${name}`, { defaultValue: "" });
  return like ? `${name} · ${like}` : name;
}
// the looks a stretch of this surface can take (core/surfaces.py looks_for), [] for a surface that is not a road's
function looksOf(surface) {
  const s = state.info && state.info.surfaces.find((x) => x.name === surface);
  return (s && s.looks) || [];
}
// a look's name as shown ("Wales (Hafren): dark, wet gravel"): the language's own where it has one (the dirt roads), else the
// table's (core/surfaces.py ROAD_LOOKS)
function lookName(look, text) {
  return t(`map.look.name.${look}`, { defaultValue: text });
}
// a stretch's look: one of its surface's kind (core/surfaces.py looks_for), or its kind's own;
// none for a surface that is not a road's (Concrete, Rock, ...). Terrain's stretches and Route's surface placemarks
// (prefix: "look: ") use it alike.
function roadLookSelect(surface, value, prefix = "") {
  const info = state.info || {};
  const s = (info.surfaces || []).find((x) => x.name === surface);
  const looks = (s && s.looks) || [];
  const kind = s ? s.category : "";
  const own = (info.road_auto || {})[kind];
  const ownText = own || t("map.look.builders");
  const sel = el("select", {
    title: looks.length ? t("map.look.title", { kind: kind.toLowerCase(), own: ownText }) : t("map.look.notRoad", { surface }),
  });
  // the option shows what the look is like, not only its name ("Alsace dark · the darkest, newer, ..."); Auto the
  // kind's own by name ("Auto (Monte Carlo)")
  const text = (k) => lookName(k, info.road_looks[k][kind][1]);
  const auto = looks.length ? (own ? t("map.look.autoOwn", { own: own.split(",")[0] }) : t("map.look.auto")) : "—";
  sel.append(el("option", { value: "", textContent: prefix + auto, title: own ? t("map.look.kindOwn", { kind, own }) : "" }));
  const option = (k) => el("option", { value: k, textContent: prefix + text(k).replace(": ", " · "), title: text(k) });
  // the dirt roads (core/surfaces.py: dirt, dirt_...) apart from the gravel roads of the game's stages
  const dirt = looks.filter((k) => /^dirt/.test(k));
  const rest = looks.filter((k) => !dirt.includes(k)).map(option);
  if (dirt.length) sel.append(el("optgroup", { label: t("map.look.group.gravel") }, ...rest), el("optgroup", { label: t("map.look.group.dirt") }, ...dirt.map(option)));
  else sel.append(...rest);
  sel.value = looks.includes(value) ? value : "";
  sel.disabled = !looks.length;
  if (looks.length) sel.title = `${sel.value ? text(sel.value) : t("map.look.autoTitle", { kind: kind.toLowerCase(), own: ownText })}

${sel.title}`;
  return sel;
}
function markTitle(m, k) {
  const what = [m.timing, m.surface, m.look].filter(Boolean).join(" + ");
  return `${m.name}${what && what !== m.name ? ` (${what})` : ""}${k != null ? ` · ${km(k)}` : ""}`;
}
function mapBadge(m, n, { osm = false, title = null, opacity = 1, draggable = false } = {}) {
  const b = badgeSpec(m, n);
  return L.marker([m.lat, m.lon], {
    opacity,
    draggable,
    autoPan: draggable,
    zIndexOffset: m.timing ? 1000 : 0,
    icon: L.divIcon({
      className: "",
      html: `<div class="badge ${b.cls}${osm ? " osm" : ""}">${b.text}</div>`,
      iconSize: b.size,
      iconAnchor: [b.size[0] / 2, b.size[1] / 2],
    }),
  }).bindTooltip(title || markTitle(m), { direction: "top", offset: [0, -b.size[1] / 2], className: "mark-label" });
}
function treeBadge(m, n) {
  const b = badgeSpec(m, n);
  return el("span", { className: `tbadge ${b.cls}`, textContent: b.text });
}
