// Props' rally day: its kinds (core/rally.py), their names, colours and size on the map, the panel's groups and the
// pictures shown on the mouse over. rally.js has the tools; terrain.js's tables (ROADSIDE, ROADSIDE_PICTURE) take these
// kinds too, for the map's split buttons and their pickers (view.js PROP_SETS). Loaded before all three.
"use strict";

// kind -> name, plural, colour on the map, its size seen from above in metres (across, along where it looks);
// top: what it is drawn as from above (RALLY_TOP; a plain box without); other: the same thing pointing the other way;
// upright: the same bale lying on its side (the kind without _standing) or standing on end. The names here are the English the page has before its language is in;
// name and plural are read in the language chosen (locales/<lang>/props.json: props.kind.<kind>, .plural)
const RALLY = {
  start: { name: "Start sign", plural: "Start signs", color: "#e53935" },
  time_control: { name: "Time control sign", plural: "Time control signs", color: "#fdd835" },
  zone_end: { name: "End of control sign", plural: "End of control signs", color: "#ffb74d" },
  finish_warning: { name: "Finish warning", plural: "Finish warnings", color: "#fdd835" },
  finish: { name: "Flying finish sign", plural: "Flying finish signs", color: "#e53935" },
  stop_3: { name: "STOP ahead, three stripes", plural: "STOP ahead, three stripes", color: "#ef9a9a" },
  stop_2: { name: "STOP ahead, two stripes", plural: "STOP ahead, two stripes", color: "#ef9a9a" },
  stop_1: { name: "STOP ahead, one stripe", plural: "STOP ahead, one stripe", color: "#ef9a9a" },
  stop: { name: "STOP sign", plural: "STOP signs", color: "#e53935" },
  radio_warning: { name: "Radio point warning", plural: "Radio point warnings", color: "#fdd835" },
  radio_point: { name: "Radio point", plural: "Radio points", color: "#42a5f5" },
  medical_warning: { name: "Medical point warning", plural: "Medical point warnings", color: "#fdd835" },
  medical_point: { name: "Medical point", plural: "Medical points", color: "#42a5f5" },
  tape: { name: "Tape", plural: "Tapes", color: "#e53935", casing: "#ffffff" },
  crowd_barrier: { name: "Crowd barrier", plural: "Crowd barriers", color: "#e0e0e0", casing: "#424242" },
  no_public: { name: "No-public sign", plural: "No-public signs", color: "#ba68c8", size: [0.5, 0.1] },
  junction_arrow: { name: "Junction arrow", plural: "Junction arrows", color: "#f4793a", size: [0.53, 0.1] },
  distance_sign: { name: "Distance board", plural: "Distance boards", color: "#f2f2f2", size: [0.48, 0.1] },
  jump_measure: { name: "Jump measure", plural: "Jump measures", color: "#f2f2f2", size: [0.35, 0.1] },
  corner_cut: { name: "Corner cut pole", plural: "Corner cut poles", color: "#d32f2f", size: [0.28, 0.28] },
  canopy_tent: { name: "Canopy tent", plural: "Canopy tents", color: "#f2f2f2", size: [4.2, 4.2] },
  plastic_barrier: { name: "Plastic barrier", plural: "Plastic barriers", color: "#eceff1", size: [1.52, 0.54] },
  hay_bale: { name: "Wrapped bale, lying", plural: "Wrapped bales, lying", color: "#4a4d50", size: [1.5, 1.75], upright: "hay_bale_standing" },
  hay_bale_standing: { name: "Wrapped bale, standing", plural: "Wrapped bales, standing", color: "#4a4d50", size: [1.52, 1.52], upright: "hay_bale" },
  straw_bale: { name: "Straw bale, lying", plural: "Straw bales, lying", color: "#d4a94a", size: [1.6, 1.32], upright: "straw_bale_standing" },
  straw_bale_standing: { name: "Straw bale, standing", plural: "Straw bales, standing", color: "#d4a94a", size: [1.54, 1.54], upright: "straw_bale" },
  ambulance: { name: "Ambulance", plural: "Ambulances", color: "#ffffff", size: [2.5, 6], top: "ambulance" },
  intervention_car: { name: "Intervention car", plural: "Intervention cars", color: "#ef5350", size: [2.4, 5.1], top: "suv" },
  service_car: { name: "Security car", plural: "Security cars", color: "#c62828", size: [2.2, 5.1], top: "service" },
  parked_car: { name: "Parked car", plural: "Parked cars", color: "#f2f2f2", size: [2.05, 4.75], top: "sedan" },
  crew_van: { name: "Crew van", plural: "Crew vans", color: "#f2f2f2", size: [2.5, 6.1], top: "van" },
  recovery_tractor: { name: "Recovery tractor", plural: "Recovery tractors", color: "#1b6b2a", size: [2.7, 5.4], top: "tractor" },
  bale_left: { name: "Chicane bale ◄", plural: "Chicane bales ◄", color: "#e53935", size: [1.6, 1.6], other: "bale_right" },
  bale_right: { name: "Chicane bale ►", plural: "Chicane bales ►", color: "#e53935", size: [1.6, 1.6], other: "bale_left" },
  chevron_left: { name: "Chevron board ◄", plural: "Chevron boards ◄", color: "#e53935", size: [0.9, 0.1], other: "chevron_right" },
  chevron_right: { name: "Chevron board ►", plural: "Chevron boards ►", color: "#e53935", size: [0.9, 0.1], other: "chevron_left" },
  cone: { name: "Cone", plural: "Cones", color: "#ff7043", size: [0.34, 0.34] },
  spectator: { name: "Spectator", plural: "Spectators", color: "#ffd54f", size: [0.5, 0.3] },
  house: { name: "House", plural: "Houses", color: "#bcaaa4", size: [10.7, 9.3] },
  arch: { name: "Rally arch", plural: "Rally arches", color: "#e53935", size: [10, 0.5] },
  boulder: { name: "Boulder", plural: "Boulders", color: "#9e9a8e", size: [2, 1.6] },
  fallen_branch: { name: "Fallen branch", plural: "Fallen branches", color: "#8d6e3f", size: [2, 0.2] },
  spectator_group: { name: "Spectator group", plural: "Spectator groups", color: "#ffd54f" }, // the tool's only: spectators and a tape (rally_groups.js)
};
// a key's text in the language chosen, or the English given while i18next is not ready (terrain.js names the map's
// buttons as it loads)
const rallyText = (key, english) => {
  const s = t(key);
  return s === key ? english : s;
};
for (const [kind, d] of Object.entries(RALLY)) {
  d.size = d.size || [0.76, 0.1];
  d.casing = d.casing || "#212121";
  const { name, plural } = d;
  Object.defineProperties(d, {
    name: { get: () => rallyText(`props.kind.${kind}`, name), enumerable: true },
    plural: { get: () => rallyText(`props.kind.${kind}.plural`, plural), enumerable: true },
  });
}
// what each kind is for: a button each on the map with its picker (view.js PROP_SETS, names props.category.<cat>) and
// the colour it has on the map (a badge's, a dot's, a footprint's edge: rally.icon) and under its button. What a
// kind is for shows by its colour, which one it is by its picture (view.js ICONS); ink: the picture's colour on it
const RALLY_CATEGORIES = {
  control: { color: "#e53935", kinds: ["start", "time_control", "zone_end", "finish_warning", "finish", "stop_3", "stop_2", "stop_1", "stop", "no_public"] },
  safety: { color: "#1e88e5", kinds: ["radio_warning", "radio_point", "medical_warning", "medical_point"] },
  objects: { color: "#607d8b", kinds: ["canopy_tent"] },
  barriers: { color: "#78909c", kinds: ["plastic_barrier"] },
  course: { color: "#8e24aa", kinds: ["junction_arrow", "distance_sign", "jump_measure", "corner_cut"] },
  chicane: { color: "#fb8c00", kinds: ["bale_left", "bale_right", "chevron_left", "chevron_right", "cone"] },
  bales: { color: "#d4a94a", kinds: ["hay_bale", "hay_bale_standing", "straw_bale", "straw_bale_standing"] },
  vehicles: { color: "#546e7a", kinds: ["ambulance", "intervention_car", "service_car", "parked_car", "crew_van", "recovery_tractor"] },
  spectators: { color: "#fbc02d", ink: "#212121", kinds: ["spectator_group", "spectator"] },
  tapes: { color: "#c62828", kinds: ["tape"] },
  crowd_barriers: { color: "#e0e0e0", kinds: ["crowd_barrier"] },
  scenery: { color: "#6d4c41", kinds: ["house", "arch", "boulder"] },
  branches: { color: "#8d6e3f", kinds: ["fallen_branch"] },
  trees: { color: "#2e7d32", kinds: ["tree_broadleaf", "tree_conifer", "tree_olive", "tree_cypress", "tree_blackmaple", "tree_blackpine", "tree_cypress_wild", "tree_larch", "tree_silverbirch", "tree_spruce", "tree_spruce_monte_carlo", "tree_spruce_sweden", "tree_spruce_wales", "tree_aleppo_pine", "tree_fig", "tree_smoketree", "tree_bush", "tree_grass", "tree_dry_grass", "tree_tall_grass", "tree_gravel", "tree_stones"] }, // not the rally day's: planting.js
};
for (const c of Object.values(RALLY_CATEGORIES)) c.ink = c.ink || "#fff";
// the trees, bushes and patches planted by hand (planting.js): kind as the stage file has it; size: [least, most, the
// next ones'] of its `height` (core/planting.py), gap: m between two of a row; patch: its `height` is its width
const TREES = {
  tree_broadleaf: { name: "Broadleaf tree", plural: "Broadleaf trees", kind: "broadleaf", color: "#7cb342", size: [2, 40, 10], gap: 6 },
  tree_conifer: { name: "Conifer", plural: "Conifers", kind: "conifer", color: "#1b5e20", size: [2, 40, 14], gap: 6 },
  tree_olive: { name: "Olive tree", plural: "Olive trees", kind: "olive", color: "#9e9d24", size: [2, 40, 8], gap: 6 },
  tree_cypress: { name: "Cypress", plural: "Cypresses", kind: "cypress", color: "#004d40", size: [2, 40, 7], gap: 4 },
  tree_blackmaple: { name: "Black maple", plural: "Black maples", kind: "blackmaple", color: "#689f38", size: [2, 40, 10], gap: 6 },
  tree_blackpine: { name: "Blackpine", plural: "Blackpines", kind: "blackpine", color: "#1b5e20", size: [2, 40, 14], gap: 6 },
  tree_cypress_wild: { name: "Wild cypress", plural: "Wild cypresses", kind: "cypress_wild", color: "#00695c", size: [2, 40, 7], gap: 4 },
  tree_larch: { name: "Larch", plural: "Larches", kind: "larch", color: "#2e7d32", size: [2, 40, 12], gap: 6 },
  tree_silverbirch: { name: "Silver birch", plural: "Silver birches", kind: "silverbirch", color: "#8bc34a", size: [2, 40, 10], gap: 5 },
  tree_spruce: { name: "Spruce", plural: "Spruces", kind: "spruce", color: "#1b5e20", size: [2, 40, 13], gap: 6 },
  tree_spruce_monte_carlo: { name: "Monte Carlo spruce", plural: "Monte Carlo spruces", kind: "spruce_monte_carlo", color: "#33691e", size: [2, 40, 10], gap: 6 },
  tree_spruce_sweden: { name: "Sweden spruce", plural: "Sweden spruces", kind: "spruce_sweden", color: "#2e7d32", size: [2, 40, 12], gap: 6 },
  tree_spruce_wales: { name: "Wales spruce", plural: "Wales spruces", kind: "spruce_wales", color: "#388e3c", size: [2, 40, 12], gap: 6 },
  tree_aleppo_pine: { name: "Aleppo pine", plural: "Aleppo pines", kind: "aleppo_pine", color: "#558b2f", size: [2, 40, 12], gap: 6 },
  tree_fig: { name: "Fig tree", plural: "Fig trees", kind: "fig", color: "#9e9d24", size: [2, 40, 8], gap: 5 },
  tree_smoketree: { name: "Smoke tree", plural: "Smoke trees", kind: "smoketree", color: "#8bc34a", size: [2, 40, 7], gap: 5 },
  tree_bush: { name: "Bush", plural: "Bushes", kind: "bush", color: "#689f38", size: [0.5, 5, 1.5], gap: 2 },
  tree_grass: { name: "Green grass", plural: "Green grass patches", kind: "grass", color: "#8bc34a", size: [0.5, 8, 3], gap: 2.5, patch: true },
  tree_dry_grass: { name: "Dry grass", plural: "Dry grass patches", kind: "dry_grass", color: "#d4b44a", size: [0.5, 8, 3], gap: 2.5, patch: true },
  tree_tall_grass: { name: "Tall grass", plural: "Tall grass patches", kind: "tall_grass", color: "#afb42b", size: [0.5, 8, 3], gap: 2.5, patch: true },
  tree_gravel: { name: "Gravel", plural: "Gravel patches", kind: "gravel", color: "#bcaaa4", size: [0.5, 8, 2], gap: 1.5, patch: true },
  tree_stones: { name: "Stones", plural: "Stone patches", kind: "stones", color: "#757575", size: [0.5, 8, 3], gap: 2.5, patch: true },
};
for (const [kind, d] of Object.entries(TREES)) {
  const { name, plural } = d;
  Object.defineProperties(d, {
    name: { get: () => rallyText(`props.kind.${kind}`, name), enumerable: true },
    plural: { get: () => rallyText(`props.kind.${kind}.plural`, plural), enumerable: true },
  });
}
// a kind's category (its key), or null for the road's own (guardrails, walls...)
const rallyCategory = (kind) => Object.keys(RALLY_CATEGORIES).find((c) => RALLY_CATEGORIES[c].kinds.includes(kind)) || null;
// a tape's colours on the map (core/rally.py RallyObject.color; "": red and white), chosen on its card
const TAPE_COLORS = { "": "#d50000", red: "#b71c1c", green: "#2e7d32" };
// drawn as a line, point by point (core/rally.py LINES); the others are put at a place
const RALLY_LINES = [...RALLY_CATEGORIES.tapes.kinds, ...RALLY_CATEGORIES.crowd_barriers.kinds];
const RALLY_BY_HAND = ["chicane", "crowd_barriers", "parked", "scenery"]; // the groups no rule places (core/rally.py BY_HAND)
const RALLY_ROUND = ["bale_left", "bale_right", "cone", "spectator", "corner_cut", "hay_bale_standing", "straw_bale_standing"];
const RALLY_CARS = RALLY_CATEGORIES.vehicles.kinds;
// the vehicles from above, in a box of 24 x 60 stretched to their size, the nose up: a car's body, its windows all
// round (cabin) and the roof in them
const RT_CAR = "M12 1C17 1 20 2.2 21 6C21.8 9 22 14 22 20V50C22 55 21 57.5 18.5 58.3C16 59 8 59 5.5 58.3C3 57.5 2 55 2 50V20C2 14 2.2 9 3 6C4 2.2 7 1 12 1Z";
const RT_VAN = "M12 1C17 1 20 2 21 5.5C22 9 22.3 12 22.3 16V56.5Q22.3 59 19.8 59H4.2Q1.7 59 1.7 56.5V16C1.7 12 2 9 3 5.5C4 2 7 1 12 1Z";
const rtMirrors = (y) => `<path class="glass" d="M0 ${y}h2.4v2.6H.8zM24 ${y}h-2.4v2.6h1.6z"/>`;
const rtCar = (cabin, roof, more = "") => `${rtMirrors(cabin[0] + 2)}<path class="body" d="${RT_CAR}"/>` +
  `<path class="glass" d="M4.2 ${cabin[0]}Q12 ${cabin[0] - 4} 19.8 ${cabin[0]}V${cabin[1]}Q12 ${cabin[1] + 3} 4.2 ${cabin[1]}Z"/>` +
  `<path class="roof" d="M6 ${roof[0]}Q12 ${roof[0] - 2} 18 ${roof[0]}V${roof[1]}Q12 ${roof[1] + 1.2} 6 ${roof[1]}Z"/>${more}`;
const rtVan = (more) => `${rtMirrors(11)}<path class="body" d="${RT_VAN}"/><path class="glass" d="M3.6 11.5Q12 7 20.4 11.5L18.8 18Q12 15.6 5.2 18Z"/>${more}`;
const RALLY_TOP = {
  sedan: rtCar([21, 47], [28, 41]),
  hatchback: rtCar([20, 54], [27, 48]),
  suv: rtCar([18, 55], [25, 50]),
  service: rtCar([18, 55], [25, 50], '<path d="M6 25Q12 23 18 25V50Q12 51.2 6 50Z" fill="#f5f5f5"/><path d="M5.5 32h13v4h-13z" fill="#d32f2f"/><path d="M12 32h6.5v4H12z" fill="#1e66ff"/>'),
  van: rtVan('<path class="line" d="M4.5 24H19.5M4.5 54H19.5"/>'),
  motorhome: rtVan('<path class="line" d="M4 22H20M8.5 28h7v6h-7zM8.5 44h7v6h-7z"/>'),
  ambulance: rtVan('<path d="M4.5 21.5h7v3.5h-7zM12.5 21.5h7V25h-7z" fill="#1e66ff"/><path d="M10 33h4v5h5v5h-5v5h-4v-5H5v-5h5z" fill="#d32f2f"/>'),
  tractor:
    '<path d="M1.5 7h4.5v13H1.5zM18 7h4.5v13H18zM0 32h5.5v23H0zM18.5 32H24v23h-5.5z" fill="#212121"/><path class="line" d="M6 13.5h12M5 43.5h14"/>' +
    '<path class="body" d="M9 4Q9 2 12 2T15 4L16 26H8Z"/><path class="glass" d="M6 27Q12 25 18 27V50Q12 51 6 50Z"/><path class="roof" d="M7.5 30Q12 28.5 16.5 30V47Q12 48 7.5 47Z"/>',
};
// the models of the kinds that have several (core/rally.py MODELS: which, and in what colours, comes with the stage's
// rally day): the vehicles' size and shape, named props.model.<model> (a board's number: as it is); and the colours' on the map (props.card.color.<color>)
const RALLY_MODELS = {
  hatchback: { size: [1.97, 4.4], top: "hatchback" },
  sedan: { size: [2.07, 4.75], top: "sedan" },
  estate: { size: [2.07, 4.72], top: "hatchback" },
  mpv: { size: [2.24, 5.0], top: "suv" },
  suv: { size: [2.38, 5.1], top: "suv" },
  motorhome: { size: [2.52, 6.93], top: "motorhome" },
  cargo: { size: [2.48, 6.08], top: "van" },
  passenger: { size: [2.48, 6.08], top: "van" },
  tractor: { size: [2.72, 5.44], top: "tractor" },
  // the scenery's: a house's width and depth; boulders and branches by kind, their sizes being alike
  se_house: { size: [10.7, 9.3] },
  se_house_large: { size: [10.5, 12.8] },
  se_cottage: { size: [6.3, 5.5] },
  se_cabin: { size: [11.4, 6.7] },
  se_barn: { size: [14, 9] },
  se_barn_long: { size: [19.7, 8] },
  se_garage: { size: [7.8, 4.8] },
  se_shed: { size: [3.6, 2.6] },
  fr_house: { size: [11.9, 12.6] },
  fr_cabin: { size: [5.2, 3.5] },
  mc_house: { size: [8.3, 6] },
  mc_farm: { size: [16.2, 7.4] },
  mc_cabin: { size: [6, 4.4] },
  it_cabin: { size: [8.2, 5.7] },
  gr_shed: { size: [6.4, 5] },
  wales_stable: { size: [14.4, 29.1] },
  "boulder:1m": { size: [1, 0.8] },
  "boulder:2m": { size: [2, 1.6] },
  "boulder:3m": { size: [3, 2.4] },
  "fallen_branch:2m": { size: [2, 0.2] },
  "fallen_branch:3m": { size: [3, 0.3] },
};
const RALLY_PAINT = { white: "#f2f2f2", gray: "#757f81", black: "#26282a", blue: "#1f5f99", red: "#a82020", beige: "#b5a78f", brown: "#5d3b17", yellow: "#e8b82b", green: "#1b6b2a", orange: "#f4793a" };
// the junction arrow's ways (core/rally.py MODELS), as a badge shows them
const RALLY_WAYS = { left: '<path d="M2 10L16 3v14z"/>', right: '<path d="M18 10L4 3v14z"/>', straight: '<path d="M10 2l7 14H3z"/>' };
// the panel's rows: the server's groups (core/rally.py GROUPS) -> the icon's kind; the row's name and what Place by
// rules does are props.group.<group> and props.group.<group>.title (drawn after the language is in)
const RALLY_GROUPS = {
  signs: "stop",
  points: "radio_point",
  tape: "tape",
  crowd_barriers: "crowd_barrier",
  no_public: "no_public",
  course: "junction_arrow",
  barriers: "plastic_barrier",
  vehicles: "ambulance",
  parked: "parked_car",
  chicane: "bale_left",
  public: "spectator",
  scenery: "house",
};

// --- the pictures, as terrain.js ROADSIDE_PICTURE: [text, svg], 1 m = 20 px, the road on the left ---
const RP_GROUND = '<path class="g" d="M0 62h160v28H0z"/><path class="r" d="M0 58h72v4H0z"/>';
const rpBoard = (fill, mark, w = 24, h = 23) =>
  `${RP_GROUND}<rect x="${100 - w / 2}" y="${62 - h}" width="${w}" height="${h}" rx="1" fill="${fill}" stroke="#222"/><g transform="translate(100 ${62 - h / 2})">${mark}</g>`;
const RP = {
  flag: '<path d="M-5 8V-8l10 4-10 4" fill="none" stroke="#111" stroke-width="1.6"/>',
  chequer: '<path d="M-6-5h4v4h-4zM2-5h4v4H2zM-2-1h4v4h-4z" fill="#111"/><path d="M-6-5H6V3H-6z" fill="none" stroke="#111"/>',
  clock: '<circle r="7" fill="none" stroke="#111" stroke-width="1.4"/><path d="M0-5V0l3 2" fill="none" stroke="#111" stroke-width="1.4"/>',
  end: '<path d="M-7 5L3-7M-3 6L7-6" stroke="#111" stroke-width="1.6"/>',
  stop: '<text y="3" text-anchor="middle" font-size="7.5" font-weight="700" fill="#fff">STOP</text>',
  radio: '<path d="M2-6l-5 7h3l-2 6 6-8H1z" fill="#111"/>',
  cross: '<path d="M-2-7h4v5h5v4H2v5h-4V2h-5v-4h5z" fill="#111"/>',
  no: '<circle r="7" fill="#fff" stroke="#d32f2f" stroke-width="2"/><path d="M-5 5L5-5" stroke="#d32f2f" stroke-width="2"/>',
};
const rpStripes = (n) =>
  `${RP_GROUND}<rect x="97" y="36" width="7" height="26" fill="#fff" stroke="#222" stroke-width=".7"/>` +
  Array.from({ length: n }, (_, i) => `<path d="M97 ${45 + i * 6}l7-4v3l-7 4z" fill="#d32f2f"/>`).join("");
const rpChevrons = (x, y, w, h, left) =>
  `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="#fff" stroke="#222" stroke-width=".7"/>` +
  Array.from({ length: Math.floor(w / 9) }, (_, i) => {
    const a = x + 2 + i * 9;
    return `<path d="M${left ? a + 5 : a} ${y + 1}l${left ? -4 : 4} ${h / 2 - 1} ${left ? 4 : -4} ${h / 2 - 1}" fill="none" stroke="#d32f2f" stroke-width="2.6"/>`;
  }).join("");
// the vehicles from the side, the nose right, 1 m = 20 px as the others, then drawn smaller to fit (RP_CAR; the person
// beside them too: terrain.js): their ground is y 0
const RP_CAR = 0.72;
const rpWheel = (x, r) =>
  `<path d="M${x - r - 2} ${-r}a${r + 2} ${r + 2} 0 0 1 ${2 * r + 4} 0z" fill="#1c1f21"/><circle cx="${x}" cy="${-r}" r="${r}" fill="#263238"/><circle cx="${x}" cy="${-r}" r="${r * 0.55}" fill="#cfd8dc"/>`;
const rpSide = (art) =>
  `<path class="g" d="M0 62h160v28H0z"/><path class="r" d="M0 58h52v4H0z"/><g transform="translate(62 62) scale(${RP_CAR})" stroke-linejoin="round">${art}</g>`;
// body: its outline and colour; glass: its windows; wheels: where, and their radius
const rpCar = (body, color, glass, wheels, r, [front, lamp], more = "") =>
  rpSide(
    `<path d="${body}" fill="${color}" stroke="#263238" stroke-width="1.2"/><path d="${glass}" fill="#455a64"/>${more}` +
      `<path d="M${front - 7} ${lamp}q5 .5 6.5 4h-5z" fill="#fff3c4"/><path d="M2.6 ${lamp}h3v5h-3z" fill="#b71c1c"/>${wheels.map((x) => rpWheel(x, r)).join("")}`
  );
const RP_VAN_BODY = "M2.5-9V-47Q2.5-53 8.5-53.4L74-54Q84-54 89.5-46.5L101-30 115-25.5Q121-23.5 121-17V-9.5Q121-7 118.5-7H4.5Q2.5-7 2.5-9Z";
const RP_VAN_GLASS = "M79-46.5H83Q86-46.5 88-43.5L96.5-30.5Q97.2-28.5 95-28.5H79Q77.5-28.5 77.5-30V-45Q77.5-46.5 79-46.5Z";
const RP_VAN_TRIM = '<path d="M3.2-14.5H120.5V-11.5H3.2Z" fill="#455a64"/><path d="M75-50V-9M43-50V-9" stroke="#263238" stroke-width=".6" opacity=".6"/>';
const rpVan = (color, more) => rpCar(RP_VAN_BODY, color, RP_VAN_GLASS, [24, 98], 7.2, [120, -23], RP_VAN_TRIM + more);
const RP_SUV_BODY = "M2.5-10V-20Q2.5-25 6-27L12.5-34.5Q15-37.5 20-37.5H49Q55.5-37.5 61-34L73-26 91-23Q101-21 101.5-14V-9Q101.5-6.5 99-6.5H5.5Q2.5-6.5 2.5-10Z";
const RP_SUV_GLASS = "M10.5-26.5L16-33Q17.2-34.5 19.5-34.5H31.5V-26.5ZM34.5-34.5H48.5Q54-34.5 58.5-31.5L66-26.5H34.5Z";
const rpSuv = (color, more = "") =>
  rpCar(RP_SUV_BODY, color, RP_SUV_GLASS, [21, 81], 7.4, [101, -20.5], '<path d="M33-26V-9M67-26V-9" stroke="#263238" stroke-width=".6" opacity=".6"/>' + more);
const RP_SALOON_BODY = "M2.5-8.5V-16.5Q2.5-20 6-20.7L16-22 26-27.5Q29.5-29.5 34.5-29.5H46Q52-29.5 57-26.5L67-20.7 84-18Q93-16.5 94-11V-8Q94-5.5 91.5-5.5H5Q2.5-5.5 2.5-8.5Z";
const RP_SALOON_GLASS = "M20-21L28.5-25.7Q31-27 34.5-27H39V-20.5H21Q19-20.5 20-21ZM42-27H46Q51-27 55-24.5L61.5-20.5H42Z";
const RP_FEET = '<path d="M93 56v6M108 56v6" stroke="#555" stroke-width="1.5"/>';
const RALLY_PICTURE = {
  start: ["Where the stage starts, on both sides of the road", rpBoard("#e53935", RP.flag)],
  time_control: ["The clock before the start: the time control is coming", rpBoard("#fdd835", RP.clock)],
  zone_end: ["The end of the control zone, 25 m after the start", rpBoard("#ffcc80", RP.end)],
  finish_warning: ["The flying finish is coming, 100 m before it", rpBoard("#fdd835", RP.chequer)],
  finish: ["The flying finish: the time is taken here", rpBoard("#e53935", RP.chequer)],
  stop_3: ["The STOP is coming: the first of its three boards", rpStripes(3)],
  stop_2: ["The STOP is coming: the second of its three boards", rpStripes(2)],
  stop_1: ["The STOP is coming: the last of its three boards", rpStripes(1)],
  stop: ["Where the car stops after the finish", rpBoard("#e53935", RP.stop)],
  radio_warning: ["A radio point is coming, 100 m before it", rpBoard("#fdd835", RP.radio, 18, 24)],
  radio_point: ["A radio point", rpBoard("#64b5f6", RP.radio, 18, 24)],
  medical_warning: ["A medical point is coming, 100 m before it", rpBoard("#fdd835", RP.cross, 18, 24)],
  medical_point: ["A medical point, by its ambulance", rpBoard("#64b5f6", RP.cross, 18, 24)],
  tape: [
    "Red and white tape, or all red or green (on its card), 1 m high, on a pole every 4 m at most: stakes in soft ground, plastic poles on their foot on a road. The car breaks it and knocks its poles over",
    RP_GROUND + '<path d="M84 41v21M116 41v21M148 41v21" stroke="#8d6e3f" stroke-width="1.6"/><path d="M84 43q16 2.5 32 0t32 0" fill="none" stroke="#fff" stroke-width="3"/><path d="M84 43q16 2.5 32 0t32 0" fill="none" stroke="#d32f2f" stroke-width="3" stroke-dasharray="4 4"/>',
  ],
  crowd_barrier: [
    "The service park's metal crowd barriers end to end, 1.1 m high, along the line you draw, on the road too. Solid",
    RP_GROUND +
      '<path class="bar" d="' +
      [76, 118].map((x) => `M${x} 61v-19q0-2 2-2h36q2 0 2 2v19M${x} 59h40` + Array.from({ length: 13 }, (_, i) => `M${x + 3 + i * 3} 42v17`).join("") + `M${x - 3} 62h6M${x + 37} 62h6`).join("") +
      '"/>',
  ],
  no_public: ["No spectators here", `${RP_GROUND}<path d="M100 40v22" stroke="#8d6e3f" stroke-width="2"/><g transform="translate(100 34)">${RP.no}</g>`],
  junction_arrow: [
    "An orange or yellow arrow on a pole, 1.1 m high: the way the stage goes at a junction, left, right or straight on (on its card). The car knocks it over",
    RP_GROUND + '<path d="M99 41h2v21h-2z" fill="#6d5f52"/><path d="M91 41.5L101.5 39v5z" fill="#f4793a" stroke="#90a4ae" stroke-width=".8"/>',
  ],
  distance_sign: [
    "A board with 50, 100, 150 or 200 m to go, white or yellow (on its card; 50 is red): on a stake in the ground, on a rubber foot on a road. The car knocks it over",
    RP_GROUND + '<path d="M99.2 55h1.6v7h-1.6z" fill="#8d6e3f"/><path d="M95 48h10v7.2H95z" fill="#fff" stroke="#222" stroke-width=".6"/><text x="100" y="53.4" text-anchor="middle" font-size="4.6" font-weight="700" fill="#222">100</text>',
  ],
  jump_measure: [
    "A small board with the metres flown after a crest, 5 to 60 (on its card). The car knocks it over",
    RP_GROUND + '<path d="M99.4 56h1.2v6h-1.2z" fill="#6d5f52"/><path d="M96.5 50h7v6.5h-7z" fill="#fff" stroke="#222" stroke-width=".6"/><text x="100" y="55" text-anchor="middle" font-size="4.6" font-weight="700" fill="#222">20</text>',
  ],
  corner_cut: [
    "A red pole on its block, 1.9 m high, on the inside of a corner so that nobody cuts it. A prop: no penalty goes with it. The car knocks it over",
    RP_GROUND + '<path d="M99.5 23.5h1v27h-1z" fill="#d32f2f"/><path d="M99.5 25.5h1v2h-1z" fill="#fff"/><path d="M97.2 50h5.6v12h-5.6z" fill="#b71c1c" stroke="#222" stroke-width=".6"/>',
  ],
  canopy_tent: [
    "The white canopy tent of a control, 3.2 m square and 3 m high. The car hits its legs and goes under its roof",
    RP_GROUND + '<path d="M70 62V29M130 62V29" stroke="#b0b7bb" stroke-width="1.6"/><path d="M68 29h64v-5L100 3 68 24z" fill="#f5f5f5" stroke="#555"/><path d="M68 24h64" stroke="#555"/>',
  ],
  plastic_barrier: ["A white plastic barrier, 1.5 m wide: the car knocks it over", RP_GROUND + '<path d="M85 62l3-16h24l3 16z" fill="#f5f5f5" stroke="#555"/>'],
  hay_bale: [
    "A round bale wrapped in dark plastic (silage), 1.5 m, as in Wales, lying on its side. Solid",
    RP_GROUND + '<circle cx="100" cy="47" r="15" fill="#4a4d50" stroke="#222"/><path d="M89.5 36.5q10.5 4 21 0M89.5 57.5q10.5-4 21 0" fill="none" stroke="#6b7074"/>',
  ],
  straw_bale: [
    "A round bale of straw, 1.5 m, as in Alsace's fields, lying on its side. Solid",
    RP_GROUND + '<circle cx="100" cy="47" r="15" fill="#d4a94a" stroke="#7a5a1c"/><circle cx="100" cy="47" r="9" fill="none" stroke="#7a5a1c"/><circle cx="100" cy="47" r="4" fill="none" stroke="#7a5a1c"/>',
  ],
  hay_bale_standing: [
    "A round bale wrapped in dark plastic (silage), as in Wales, standing on end: 1.8 m high. Solid",
    RP_GROUND + '<path d="M85 62V28q0-4 15-4t15 4v34z" fill="#4a4d50" stroke="#222"/><path d="M85 28q15 5 30 0M85 40h30M85 52h30" fill="none" stroke="#6b7074"/>',
  ],
  straw_bale_standing: [
    "A round bale of straw, as in Alsace's fields, standing on end: 1.2 m high, 1.5 m across. Solid",
    RP_GROUND + '<path d="M84.5 62V38q0-4 15.5-4t15.5 4v24z" fill="#d4a94a" stroke="#7a5a1c"/><path d="M84.5 38q15.5 5 31 0M84.5 46h31M84.5 54h31" fill="none" stroke="#b98d35"/>',
  ],
  ambulance: ["The ambulance, in the livery of the stage's country, or another chosen on its card. Solid", rpVan("#fafafa", '<path d="M3.2-27H76V-23H3.2Z" fill="#e53935"/><path d="M48-46.5h24v15H48z" fill="#455a64"/><path d="M21-46h5v5h5v5h-5v5h-5v-5h-5v-5h5z" fill="#d32f2f"/><path d="M64-54.4q1-4 4-4h8q3 0 4 4.4z" fill="#1e66ff"/>')],
  intervention_car: ["The intervention car: an SUV. Solid", rpSuv("#e53935")],
  service_car: ["The security car. Solid", rpSuv("#c62828", '<path d="M3-19.5H101V-15.5H3Z" fill="#ffa726"/><path d="M14-36.5Q16-37.5 20-37.5H49Q54-37.5 58-35.8Z" fill="#fff"/><path d="M34-38q0-3 3-3h10q3 0 3 3z" fill="#1e66ff"/>')],
  parked_car: ["A car parked: hatchback, saloon, estate, MPV, SUV or motorhome, each its own colour (on its card). Solid", rpCar(RP_SALOON_BODY, "#4f86b5", RP_SALOON_GLASS, [18.5, 75], 6.5, [93.5, -16], '<path d="M40.5-20V-8" stroke="#263238" stroke-width=".6" opacity=".6"/>')],
  crew_van: ["A van, for goods or with windows, in five colours (on its card). Solid", rpVan("#90a4ae", "")],
  recovery_tractor: [
    "A farm tractor to pull cars out, green, red or blue (on its card). Solid",
    rpSide(
      '<path d="M63-62h2.6v22H63z" fill="#37474f"/><path d="M26-38L29-65H53L60-38Z" fill="#b0c4ce" stroke="#263238" stroke-width="1.2"/><path d="M43-65V-38" stroke="#263238" stroke-width="1.2"/>' +
        '<path d="M24-69.5H56Q58-69.5 58-67.5V-65H23V-67.5Q23-69.5 24-69.5Z" fill="#2e7d32" stroke="#263238" stroke-width="1.2"/><path d="M28-70q0-3 2.5-3t2.5 3z" fill="#ffa000"/>' +
        '<path d="M44-20V-42H88Q99-41 101-32V-20Z" fill="#2e7d32" stroke="#263238" stroke-width="1.2"/><path d="M62-36H92M62-32H94" stroke="#1b5e20" stroke-width="1.4"/>' +
        '<path d="M6-28Q10-43 28-43T50-24H44Q42-37 28-37T12-28Z" fill="#2e7d32" stroke="#263238" stroke-width="1.2"/>' +
        '<circle cx="28" cy="-19.5" r="19.5" fill="#263238"/><circle cx="28" cy="-19.5" r="10.5" fill="#eceff1"/><circle cx="28" cy="-19.5" r="3.5" fill="#90a4ae"/>' +
        '<circle cx="85" cy="-13.5" r="13.5" fill="#263238"/><circle cx="85" cy="-13.5" r="7" fill="#eceff1"/><circle cx="85" cy="-13.5" r="2.5" fill="#90a4ae"/>'
    ),
  ],
  bale_left: ["The chicane's round bale with red and white chevrons pointing left, 1.6 m wide. Solid", RP_GROUND + rpChevrons(84, 37, 32, 25, true)],
  bale_right: ["The chicane's round bale with red and white chevrons pointing right, 1.6 m wide. Solid", RP_GROUND + rpChevrons(84, 37, 32, 25, false)],
  chevron_left: ["A board with chevrons pointing left, 0.9 m wide", RP_GROUND + rpChevrons(91, 42, 19, 14, true) + RP_FEET],
  chevron_right: ["A board with chevrons pointing right, 0.9 m wide", RP_GROUND + rpChevrons(91, 42, 19, 14, false) + RP_FEET],
  cone: ["An orange and white cone, 0.7 m high: the car knocks it over", RP_GROUND + '<path d="M96 61l3-13h2l3 13z" fill="#ff7043"/><path d="M97.7 55h4.6l.7 3h-6z" fill="#fff"/><path d="M93 61h14v1.5H93z" fill="#333"/>'],
  tree_broadleaf: [
    "A tree of the stage's country, planted by hand: a click for one, hold the button down and move for a row",
    RP_GROUND + '<path d="M106 62V34" stroke="#6d4c41" stroke-width="4"/><circle cx="106" cy="22" r="16" fill="#7cb342"/><circle cx="95" cy="30" r="10" fill="#689f38"/><circle cx="118" cy="29" r="10" fill="#689f38"/>',
  ],
  tree_conifer: [
    "A conifer of the stage's country, planted by hand: a click for one, hold the button down and move for a row",
    RP_GROUND + '<path d="M106 62V50" stroke="#6d4c41" stroke-width="4"/><path d="M106 4l10 18h-5l9 16h-6l9 15H83l9-15h-6l9-16h-5z" fill="#1b5e20"/>',
  ],
  tree_olive: [
    "An olive tree, planted by hand: a click for one, hold the button down and move for a row. Solid",
    RP_GROUND + '<path d="M106 62V36M106 46l-7-8" stroke="#6d4c41" stroke-width="4"/><ellipse cx="106" cy="28" rx="22" ry="15" fill="#9e9d24"/><ellipse cx="94" cy="33" rx="11" ry="8" fill="#827717"/>',
  ],
  tree_cypress: [
    "A cypress, planted by hand: a click for one, hold the button down and move for a row. Solid",
    RP_GROUND + '<path d="M106 62V54" stroke="#6d4c41" stroke-width="3"/><ellipse cx="106" cy="31" rx="8" ry="27" fill="#004d40"/>',
  ],
  tree_bush: [
    "A bush, planted by hand: the car drives through it",
    RP_GROUND + '<circle cx="98" cy="54" r="9" fill="#689f38"/><circle cx="108" cy="50" r="12" fill="#7cb342"/><circle cx="119" cy="55" r="8" fill="#558b2f"/>',
  ],
  tree_grass: [
    "A patch of green grass: a click for one, hold the button down and move to paint. Not on the road",
    RP_GROUND + '<path d="M84 62l3-14 3 14 4-18 3 18 5-13 3 13 4-20 3 20 4-12 3 12 4-16 3 16" fill="none" stroke="#7cb342" stroke-width="2"/>',
  ],
  tree_dry_grass: [
    "A patch of dry grass: a click for one, hold the button down and move to paint. Not on the road",
    RP_GROUND + '<path d="M84 62l1-12 5 12 2-15 4 15 6-11 2 11 6-17 2 17 5-10 2 10 6-14 2 14" fill="none" stroke="#d4b44a" stroke-width="2"/>',
  ],
  tree_tall_grass: [
    "A patch of tall grass, about 1.5 m: a click for one, hold the button down and move to paint. Not on the road",
    RP_GROUND + '<path d="M86 62l2-30 3 30 5-38 3 38 6-28 2 28 6-34 3 34 5-24 3 24" fill="none" stroke="#afb42b" stroke-width="2"/>',
  ],
  tree_gravel: [
    "A patch of gravel, flat on the ground: it may lie on the road's edge too",
    RP_GROUND + '<g fill="#bcaaa4" stroke="#8d6e63"><circle cx="90" cy="60" r="2.5"/><circle cx="97" cy="59" r="3"/><circle cx="104" cy="60.5" r="2"/><circle cx="110" cy="59" r="3"/><circle cx="118" cy="60" r="2.5"/><circle cx="125" cy="60.5" r="2"/></g>',
  ],
  tree_stones: [
    "A patch of loose stones, up to 0.6 m: a click for one, hold the button down and move for more. Not on the road, nothing to hit",
    RP_GROUND + '<g fill="#9e9e9e" stroke="#616161"><path d="M86 62l4-8 8 1 4 7zM104 62l6-11 9 2 3 9zM124 62l3-6 7 1 2 5z"/></g>',
  ],
  spectator_group: [
    "Spectators with the tape in front of them, in one click: how many on their card, moved and turned together",
    RP_GROUND +
      [84, 98, 112, 126].map((x, i) => `<g transform="translate(${x - 100} 0)" fill="${["#5c6bc0", "#8d6e63", "#26a69a", "#ef5350"][i]}"><circle cx="100" cy="30.5" r="3.4"/><rect x="95.5" y="35" width="9" height="13" rx="3"/><rect x="96" y="47" width="3.5" height="15" rx="1"/><rect x="100.5" y="47" width="3.5" height="15" rx="1"/></g>`).join("") +
      '<path d="M74 40v22M136 40v22" stroke="#8d6e3f" stroke-width="2"/><path d="M74 43h62" stroke="#fff" stroke-width="3"/><path d="M74 43h62" stroke="#d50000" stroke-width="3" stroke-dasharray="5 5"/>',
  ],
  spectator: [
    "A spectator: one of the game's, dressed for the stage (winter clothes on snow)",
    RP_GROUND + '<g fill="#5c6bc0"><circle cx="100" cy="30.5" r="3.4"/><rect x="95.5" y="35" width="9" height="13" rx="3"/><rect x="96" y="47" width="3.5" height="15" rx="1"/><rect x="100.5" y="47" width="3.5" height="15" rx="1"/></g>',
  ],
  house: [
    "One of the game's houses, barns or sheds (choose it on its card). Solid; its foundation reaches down to the ground",
    RP_GROUND + '<path d="M82 62V38h44v24z" fill="#a1553f" stroke="#222"/><path d="M78 39l26-19 26 19z" fill="#5d4037" stroke="#222"/><path d="M100 62V48h9v14z" fill="#3e2723"/><path d="M87 43h8v8h-8zM114 43h8v8h-8z" fill="#cfd8dc" stroke="#222" stroke-width=".7"/>',
  ],
  arch: [
    "The game's arch over the road, as at the start: click on the road. Its width follows the road's; its look is on its card. The legs are solid",
    RP_GROUND + '<path d="M70 62V8h8v54zM142 62V8h8v54z" fill="#b0bec5" stroke="#222"/><path d="M70 8h80v12H70z" fill="#d32f2f" stroke="#222"/>',
  ],
  boulder: [
    "A boulder, 1, 2 or 3 m across (on its card). Solid",
    RP_GROUND + '<path d="M82 62l5-17 14-9 16 6 7 20z" fill="#9e9a8e" stroke="#5f5c54"/>',
  ],
  fallen_branch: [
    "A branch lying on the ground, 2 or 3 m long: the car drives over it",
    RP_GROUND + '<path d="M78 60l62-4M100 59l10-9M122 57l8-6" stroke="#8d6e3f" stroke-width="4" fill="none" stroke-linecap="round"/>',
  ],
};
for (const k of RALLY_CARS) RALLY_PICTURE[k][2] = RP_CAR; // the person's size beside it
// a picture's text in the language chosen (props.picture.<kind>), read where terrain.js shows it
for (const [kind, p] of Object.entries(RALLY_PICTURE)) {
  const english = p[0];
  Object.defineProperty(p, 0, { get: () => rallyText(`props.picture.${kind}`, english), enumerable: true });
}
