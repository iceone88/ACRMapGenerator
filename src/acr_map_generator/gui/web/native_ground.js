// Terrain: Ground look ([native_ground] in the stage file; native_terrain_texturing.py). The ground drawn in the game's
// own tiling textures instead of the aerial imagery: grass by default, dirt on banks, rock on the steepest faces, gravel
// on the verge. In view: the aerial imagery, or a regional style, the four textures together, and with those a tick box,
// the land cover map's fields, meadows and forest floor in their own textures. In Advanced settings: each texture, their
// size, the slopes, how big the patches mixing a class's textures are and the seed that places them, with a preview of
// what the slopes and the patches do (the bar, and the drawing behind ⓘ). Each change goes into the stage's Terrain draft
// (the stage file on Save); Install (8) uses it (the
// stage needs no new build). terrain.render calls nativeGround.render. Uses the globals of app.js and the files loaded after it (api, el, $, state, ...).
"use strict";

const nativeGround = {
  label: null, data: null, explain: false, paintKind: "meadow",
  coverLayer: L.layerGroup(), coverPainting: null, coverQueue: Promise.resolve(),
};

// the classes, and each one's [name, what it covers] in the language chosen (terrain.ground.<class>, .title)
const NG_CLASSES = ["grass", "dirt", "rock", "verge"];
const ngClass = (cls) => [t(`terrain.ground.${cls}`), t(`terrain.ground.${cls}.title`)];

nativeGround.render = function (o) {
  if (!o) return;
  if (nativeGround.label !== o.label) {
    nativeGround.cancelCoverPaint(true);
    map.removeLayer(nativeGround.coverLayer);
    nativeGround.coverLayer.clearLayers();
    nativeGround.label = o.label;
    nativeGround.data = null;
    nativeGround.load(o);
  }
  nativeGround.draw();
};

nativeGround.load = async function (o) {
  try {
    const d = await api("native_ground", o.label);
    if (nativeGround.label !== o.label) return;
    nativeGround.data = d;
  } catch (e) {
    if (nativeGround.label === o.label) $("terrain-ground").replaceChildren(el("div", { className: "warning small", textContent: e.message }));
    return;
  }
  nativeGround.draw();
};

nativeGround.set = async function (change, o = state.stage) {
  if (!o) return;
  try {
    const d = await api("set_native_ground", o.label, change);
    terrain.markUnsaved(o);
    if (nativeGround.label === o.label) nativeGround.data = d;
    setStatus(t("terrain.ground.status", { stage: shown(o) }));
  } catch (e) {
    reportError(e.message);
  }
  nativeGround.draw();
};

// a range with its value shown beside it; live(v) while it is dragged (the preview follows it)
function ngRange(key, label, title, min, max, step, value, unit, live) {
  const out = el("output", { textContent: `${value}${unit}` });
  const i = el("input", { type: "range", min, max, step, value, title });
  i.oninput = () => {
    out.textContent = `${i.value}${unit}`;
    if (live) live(Number(i.value));
  };
  i.onchange = () => nativeGround.set({ [key]: Number(i.value) });
  return el("div", { className: "row tight", title }, el("span", { className: "adv-label", textContent: label }), i, out);
}

// --- the preview: what the slopes and the patches do, drawn with the values now (not the game's textures) ---

const NG_COLOURS = { grass: "#4e7a2e", dirt: "#7a5a3a", rock: "#8a857c" };
const SVG_NS = "http://www.w3.org/2000/svg";
function svgEl(tag, attrs) {
  const e = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  return e;
}
const ngClassOf = (deg, v) => (deg >= v.rock ? "rock" : deg >= v.dirt ? "dirt" : "grass");

// 0-90° as a bar: grass, then banks from dirt_slope_deg, then steep faces from rock_slope_deg
function ngStrip(v) {
  const s = svgEl("svg", { class: "ng-strip", viewBox: "0 0 90 6", preserveAspectRatio: "none" });
  const cuts = [[0, v.dirt, "grass"], [v.dirt, v.rock, "dirt"], [v.rock, 90, "rock"]];
  for (const [a, b, k] of cuts) if (b > a) s.append(svgEl("rect", { x: a, y: 0, width: b - a, height: 6, fill: NG_COLOURS[k] }));
  return s;
}

// a cut through a hillside beside the road, each piece coloured by its slope; drawn at its true angles (pieces of one
// length along the ground, the same scale across and up)
const NG_PROFILE = [0, 6, 18, 30, 42, 55, 70, 40, 8, 3]; // degrees, one piece each (the first: the road)
function ngSection(v) {
  const piece = 30, pad = 14;
  const pts = [[0, 0]];
  for (const deg of NG_PROFILE) {
    const [x, y] = pts[pts.length - 1], a = (deg * Math.PI) / 180;
    pts.push([x + piece * Math.cos(a), y + piece * Math.sin(a)]);
  }
  const w = pts[pts.length - 1][0], h = pts[pts.length - 1][1] + pad + 12;
  const Y = (y) => h - 12 - y; // 12: the ground under the road, deep enough for its name
  const s = svgEl("svg", { class: "ng-section", viewBox: `0 0 ${w.toFixed(1)} ${h.toFixed(1)}` });
  NG_PROFILE.forEach((deg, i) => {
    const [x0, y0] = pts[i], [x1, y1] = pts[i + 1];
    const fill = i === 0 ? "#4b4f55" : NG_COLOURS[ngClassOf(deg, v)];
    s.append(svgEl("polygon", { points: `${x0},${Y(y0)} ${x1},${Y(y1)} ${x1},${h} ${x0},${h}`, fill }));
    if (i > 0 && deg >= 15) {
      const t = svgEl("text", { x: (x0 + x1) / 2 - 4, y: (Y(y0) + Y(y1)) / 2 - 3, "text-anchor": "end", class: "ng-deg" });
      t.textContent = `${deg}°`;
      s.append(t);
    }
  });
  const road = svgEl("text", { x: piece / 2, y: h - 3, "text-anchor": "middle", class: "ng-road" });
  road.textContent = t("terrain.ground.road");
  s.append(road);
  return s;
}

// The builder's patches (NativeGround.Variant in builder/tools/acr-ref): value noise on a patch_m grid, smoothed, from an
// integer hash salted by the seed and the class's name. Kept the same so that the preview shows the game's pattern for
// this seed; tests/test_native_ground_preview.py checks the hash against the C#.
function ngHash(x, y, salt) {
  let h = (Math.imul(x, 374761393) + Math.imul(y, 668265263) + Math.imul(salt, 1442695041)) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  h ^= h >>> 16;
  return (h & 0xffffff) / 0x1000000;
}
function ngSalt(seed, name) {
  let s = 17;
  for (const ch of name) s = (Math.imul(s, 31) + ch.charCodeAt(0)) | 0;
  return (Math.imul(seed, 7919) + s) | 0;
}
// 0..n-1: which of a class's n textures lies at (x, y) metres
function ngVariant(x, y, patch, salt, n) {
  const ease = (t) => t * t * (3 - 2 * t), lerp = (a, b, t) => a + (b - a) * t;
  const gx = x / patch, gy = y / patch, ix = Math.floor(gx), iy = Math.floor(gy), fx = ease(gx - ix), fy = ease(gy - iy);
  const v = lerp(lerp(ngHash(ix, iy, salt), ngHash(ix + 1, iy, salt), fx), lerp(ngHash(ix, iy + 1, salt), ngHash(ix + 1, iy + 1, salt), fx), fy);
  return Math.min(Math.max(Math.floor(v * n), 0), n - 1);
}

// two grasses mixed in patches about patch_m across, placed by the seed as the builder places them (200 m of ground)
function ngPatches(canvas, patch, seed) {
  const g = canvas.getContext("2d"), img = g.createImageData(canvas.width, canvas.height), m = 200 / canvas.width;
  const salt = ngSalt(seed, "grass");
  for (let py = 0; py < canvas.height; py++)
    for (let px = 0; px < canvas.width; px++) {
      const [r, gg, bb] = ngVariant(px * m, py * m, patch, salt, 2) ? [96, 116, 48] : [58, 92, 40];
      img.data.set([r, gg, bb, 255], (py * canvas.width + px) * 4);
    }
  g.putImageData(img, 0, 0);
}

// in Advanced settings: what a regional style does not say, and its four textures one by one
const NG_NUMBERS = ["tile_scale", "dirt_slope_deg", "rock_slope_deg", "patch_m", "seed", "mixed"];
function ngAdvanced(d, c) {
  const rows = [];
  for (const cls of NG_CLASSES) {
    const [name, title] = ngClass(cls);
    const sel = el("select", { title });
    for (const [value, text] of Object.entries(d.choices[cls])) sel.append(el("option", { value, textContent: text }));
    sel.value = c[cls];
    sel.onchange = () => nativeGround.set({ [cls]: sel.value });
    rows.push(el("label", { className: "field", title }, name, sel));
  }
  const size = el("select", { title: t("terrain.ground.size.title") });
  for (const s of d.tile_scales) size.append(el("option", { value: s, textContent: s === 1 ? t("terrain.ground.size.one") : `× ${s}` }));
  if (!d.tile_scales.includes(c.tile_scale)) size.append(el("option", { value: c.tile_scale, textContent: `× ${c.tile_scale}` }));
  size.value = c.tile_scale;
  size.onchange = () => nativeGround.set({ tile_scale: Number(size.value) });
  rows.push(el("label", { className: "field" }, t("terrain.ground.size"), size));
  // rock must be steeper than dirt (the stage file refuses it otherwise): each stops a degree short of the other
  const [dLo, dHi] = d.ranges.dirt_slope_deg, [rLo, rHi] = d.ranges.rock_slope_deg;
  // the preview follows the sliders while they are dragged: the bar always, the drawing when it is open
  const v = { dirt: c.dirt_slope_deg, rock: c.rock_slope_deg, patch: c.patch_m };
  const strip = el("div", { className: "ng-strip-box" });
  const section = el("div", { className: "ng-section-box" });
  const canvas = el("canvas", { className: "ng-patches", width: 270, height: 54 });
  const redraw = () => {
    strip.replaceChildren(ngStrip(v));
    if (nativeGround.explain) {
      section.replaceChildren(ngSection(v));
      ngPatches(canvas, v.patch, c.seed);
    }
  };
  rows.push(ngRange("dirt_slope_deg", t("terrain.ground.dirtFrom"), t("terrain.ground.dirtFrom.title"), dLo, Math.min(dHi, c.rock_slope_deg - 1), 1, c.dirt_slope_deg, "°", (x) => ((v.dirt = x), redraw())));
  rows.push(ngRange("rock_slope_deg", t("terrain.ground.rockFrom"), t("terrain.ground.rockFrom.title"), Math.max(rLo, c.dirt_slope_deg + 1), rHi, 1, c.rock_slope_deg, "°", (x) => ((v.rock = x), redraw())));
  const info = el("button", { type: "button", className: "ng-info", textContent: "ⓘ", title: t("terrain.ground.info.title") });
  info.onclick = () => {
    nativeGround.explain = !nativeGround.explain;
    nativeGround.draw();
  };
  rows.push(
    el("div", { className: "row tight ng-strip-row", title: t("terrain.ground.strip.title") },
      el("span", { className: "adv-label" }), strip, info)
  );
  if (nativeGround.explain)
    rows.push(
      el("div", { className: "ng-explain" },
        el("p", { className: "muted small", textContent: t("terrain.ground.explain.section") }),
        section,
        el("div", { className: "ng-key small" },
          ...["grass", "dirt", "rock"].map((k) =>
            el("span", {}, el("i", { style: `background:${NG_COLOURS[k]}` }), ngClass(k)[0]))),
        el("p", { className: "muted small", textContent: t("terrain.ground.explain.patches") }),
        canvas
      )
    );
  rows.push(ngRange("patch_m", t("terrain.ground.patch"), t("terrain.ground.patch.title"), ...d.ranges.patch_m, 5, c.patch_m, " m", (x) => ((v.patch = x), redraw())));
  redraw();
  const seed = el("input", { type: "number", min: 0, max: 999999, step: 1, value: c.seed, title: t("terrain.ground.seed.title") });
  seed.onchange = () => seed.checkValidity() && nativeGround.set({ seed: Number(seed.value) });
  const shuffle = el("button", { type: "button", textContent: t("terrain.ground.shuffle"), title: t("terrain.ground.shuffle.title") });
  shuffle.onclick = () => nativeGround.set({ seed: Math.floor(Math.random() * 1000000) });
  rows.push(el("div", { className: "row tight" }, el("span", { className: "adv-label", textContent: t("terrain.ground.seed") }), seed, shuffle));
  const mixed = el("input", { type: "checkbox", id: "ground-mixed", checked: c.mixed });
  mixed.onchange = () => nativeGround.set({ mixed: mixed.checked });
  rows.push(el("label", { className: "row tight", title: t("terrain.ground.mixed.title") }, mixed, el("span", { textContent: t("terrain.ground.mixed") })));
  const defaults = el("button", { type: "button", textContent: t("terrain.adv.defaults"), title: t("terrain.ground.defaults.title") });
  defaults.onclick = () => nativeGround.set(nativeGround.defaults());
  rows.push(el("div", { className: "row tight" }, defaults));
  return rows;
}

// the numbers back to their defaults, the textures to the style's (the country's when they are a mix of one's own): the
// change for nativeGround.set, null while the ground is off
nativeGround.defaults = function () {
  const d = nativeGround.data;
  if (!d || !d.config.enabled) return null;
  return { ...Object.fromEntries(NG_NUMBERS.map((k) => [k, null])), style: d.style === "custom" ? d.style_here : d.style };
};

// the land cover map (fields, forest floor, ...): off and struck through, the reason in its tooltip, where no source serves the stage
function ngPaint(d, c) {
  const patches = c.cover_patches || [];
  const active = !!nativeGround.coverPainting;
  const kind = el("select", { title: t("terrain.ground.paint.type") });
  for (const value of ["meadow", "wetland"])
    kind.append(el("option", { value, textContent: t(`terrain.ground.paint.${value}`) }));
  kind.value = nativeGround.paintKind;
  kind.onchange = () => { nativeGround.paintKind = kind.value; };
  const start = el("button", {
    type: "button",
    textContent: t(active ? "terrain.ground.paint.stop" : "terrain.ground.paint.start"),
    disabled: terrain.show === "3d",
  });
  start.classList.toggle("active", active);
  start.onclick = () => active ? nativeGround.cancelCoverPaint() : nativeGround.startCoverPaint();
  const clear = el("button", { type: "button", textContent: t("terrain.ground.paint.clear"), disabled: !patches.length });
  clear.onclick = () => nativeGround.clearCoverPatches();
  const rows = [
    el("label", { className: "field", title: t("terrain.ground.paint.type") }, t("terrain.ground.paint.type"), kind),
    el("div", { className: "row tight" }, start, clear),
    el("p", { className: "muted small", textContent: t("terrain.ground.paint.help") }),
  ];
  if (patches.length)
    rows.push(el("p", { className: "muted small", textContent: t("terrain.ground.paint.count", { count: patches.length }) }));
  return rows;
}

function ngCover(d, c) {
  const none = d.land_cover_map === "none";
  const title = t(none ? "terrain.ground.cover.none" : "terrain.ground.cover.title");
  const box = el("input", { type: "checkbox", id: "ground-cover", checked: c.land_cover && !none, disabled: none });
  box.onchange = () => nativeGround.set({ land_cover: box.checked });
  const rows = [el("label", { className: none ? "row tight muted unavailable" : "row tight", title }, box, el("span", { textContent: t("terrain.ground.cover") }))];
  if (!none && c.land_cover && d.land_cover_map === "build") rows.push(el("p", { className: "muted small", textContent: t("terrain.ground.cover.build") }));
  return rows;
}

nativeGround.drawCoverPatches = function () {
  const layer = nativeGround.coverLayer;
  layer.clearLayers();
  const d = nativeGround.data;
  const patches = d && d.config && d.config.cover_patches ? d.config.cover_patches : [];
  for (const patch of patches) {
    const coords = patch.polygon.map(([lon, lat]) => [lat, lon]);
    const color = patch.kind === "wetland" ? "#38764b" : "#79b95a";
    L.polygon(coords, {
      color, weight: 1.5, dashArray: "5 4", fillColor: color, fillOpacity: 0.28, interactive: false,
    }).addTo(layer);
  }
  if (nativeGround.coverPainting && nativeGround.coverPainting.rect)
    nativeGround.coverPainting.rect.addTo(layer);
};

nativeGround.applyCoverPatches = function () {
  const here = state.stage && nativeGround.label === state.stage.label && terrain.part() === "terrain" && terrain.show !== "3d";
  if (!here && nativeGround.coverPainting) {
    nativeGround.cancelCoverPaint(true);
    return;
  }
  const patches = nativeGround.data && nativeGround.data.config && nativeGround.data.config.cover_patches;
  if (here && ((patches && patches.length) || nativeGround.coverPainting))
    nativeGround.coverLayer.addTo(map);
  else map.removeLayer(nativeGround.coverLayer);
};

nativeGround.startCoverPaint = function () {
  const o = state.stage;
  if (!o || !nativeGround.data || !nativeGround.data.config.enabled)
    return setStatus(t("terrain.ground.paint.enableFirst"));
  terrain.cancelAdd(true);
  nativeGround.coverPainting = { stage: o.label, start: null, move: null, up: null, rect: null };
  map.dragging.disable();
  map.getContainer().classList.add("ground-cover-painting");
  map.on("mousedown", nativeGround.coverDown);
  nativeGround.drawCoverPatches();
  nativeGround.applyCoverPatches();
  nativeGround.draw();
  setStatus(t("terrain.ground.paint.none"));
};

nativeGround.cancelCoverPaint = function (quiet = false) {
  const paint = nativeGround.coverPainting;
  if (!paint) return;
  map.off("mousedown", nativeGround.coverDown);
  if (paint.move) map.off("mousemove", paint.move);
  if (paint.up) document.removeEventListener("mouseup", paint.up);
  map.dragging.enable();
  map.getContainer().classList.remove("ground-cover-painting");
  nativeGround.coverPainting = null;
  nativeGround.drawCoverPatches();
  nativeGround.applyCoverPatches();
  if (nativeGround.data) nativeGround.draw();
  if (!quiet) setStatus(t("terrain.ground.paint.stop"));
};

nativeGround.coverDown = function (e) {
  const paint = nativeGround.coverPainting;
  if (!paint || e.originalEvent.button !== 0) return;
  if (e.originalEvent.target.closest && e.originalEvent.target.closest(".leaflet-interactive")) return;
  paint.start = e.latlng;
  paint.rect = L.rectangle([e.latlng, e.latlng], {
    color: "#f4df65", weight: 2, dashArray: "5 4", fillColor: "#f4df65", fillOpacity: 0.2, interactive: false,
  });
  nativeGround.drawCoverPatches();
  paint.move = (move) => {
    if (paint.rect) {
      paint.rect.setBounds(L.latLngBounds(paint.start, move.latlng));
      nativeGround.drawCoverPatches();
    }
  };
  paint.up = (up) => {
    map.off("mousemove", paint.move);
    const end = map.mouseEventToLatLng(up);
    const bounds = L.latLngBounds(paint.start, end);
    const kind = nativeGround.paintKind;
    paint.start = null;
    paint.move = paint.up = null;
    paint.rect = null;
    nativeGround.drawCoverPatches();
    if (map.distance(bounds.getSouthWest(), bounds.getNorthEast()) >= 3) {
      const polygon = [
        [bounds.getWest(), bounds.getSouth()],
        [bounds.getEast(), bounds.getSouth()],
        [bounds.getEast(), bounds.getNorth()],
        [bounds.getWest(), bounds.getNorth()],
      ];
      nativeGround.addCoverPatch({ kind, polygon });
    }
  };
  map.on("mousemove", paint.move);
  document.addEventListener("mouseup", paint.up, { once: true });
};

nativeGround.addCoverPatch = function (patch) {
  const o = state.stage;
  nativeGround.coverQueue = nativeGround.coverQueue.catch(() => {}).then(async () => {
    if (!o || state.stage !== o) return;
    const current = (nativeGround.data && nativeGround.data.config && nativeGround.data.config.cover_patches) || [];
    if (current.length >= 500) return reportError(t("terrain.ground.paint.limit"));
    await nativeGround.set({ enabled: true, land_cover: true, cover_patches: [...current, patch] }, o);
    const saved = (nativeGround.data && nativeGround.data.config && nativeGround.data.config.cover_patches) || [];
    if (saved.length !== current.length + 1) return;
    (terrain.undo[o.label] = terrain.undo[o.label] || []).push({ groundPatches: structuredClone(current) });
    setStatus(t("terrain.ground.paint.saved"));
  });
  return nativeGround.coverQueue;
};

nativeGround.clearCoverPatches = function () {
  const o = state.stage;
  const current = (nativeGround.data && nativeGround.data.config && nativeGround.data.config.cover_patches) || [];
  if (!o || !current.length) return;
  if (!confirm(t("terrain.ground.paint.clearConfirm", { count: current.length }))) return;
  nativeGround.coverQueue = nativeGround.coverQueue.catch(() => {}).then(async () => {
    if (state.stage !== o) return;
    const latest = (nativeGround.data && nativeGround.data.config && nativeGround.data.config.cover_patches) || [];
    if (!latest.length) return;
    await nativeGround.set({ cover_patches: [] }, o);
    const saved = (nativeGround.data && nativeGround.data.config && nativeGround.data.config.cover_patches) || [];
    if (saved.length) return;
    (terrain.undo[o.label] = terrain.undo[o.label] || []).push({ groundPatches: structuredClone(latest) });
  });
};

addEventListener("keydown", (e) => {
  if (e.key === "Escape" && nativeGround.coverPainting) nativeGround.cancelCoverPaint();
});

nativeGround.draw = function () {
  const box = $("terrain-ground");
  const d = nativeGround.data;
  $("ground-advanced").hidden = !(d && d.config.enabled);
  if (!d) {
    box.replaceChildren(el("div", { className: "muted small", textContent: t("terrain.reading") }));
    return;
  }
  const c = d.config;
  // one list: the aerial photo (off), or the game's textures in a regional style (on)
  const styleName = (s) => t(`terrain.ground.style.${s}`);
  const look = el("select", { title: t("terrain.ground.style.title"), disabled: !d.file });
  const styles = el("optgroup", { label: t("terrain.ground.styles") });
  for (const s of d.styles) styles.append(el("option", { value: s, textContent: s === d.style_here ? t("terrain.ground.style.here", { style: styleName(s) }) : styleName(s) }));
  if (d.style === "custom") styles.append(el("option", { value: "custom", textContent: styleName("custom") }));
  look.append(el("option", { value: "aerial", textContent: t("terrain.ground.aerial") }), styles);
  look.value = c.enabled ? d.style : "aerial";
  look.onchange = () => {
    const v = look.value;
    // one's own textures are in the stage file still: only turned on
    nativeGround.set(v === "aerial" ? { enabled: false } : v === "custom" ? { enabled: true } : { enabled: true, style: v });
  };
  const rows = [el("label", { className: "field", title: t("terrain.ground.style.title") }, t("terrain.ground.style"), look)];
  if (!d.file) rows.push(el("p", { className: "muted small", textContent: t("terrain.ground.noFile") }));
  if (c.enabled && d.file) rows.push(...ngCover(d, c));
  if (c.enabled && d.file) rows.push(...ngPaint(d, c));
  if (c.enabled) $("ground-advanced-rows").replaceChildren(...ngAdvanced(d, c));
  if (d.file) rows.push(el("p", { className: "muted small", textContent: t("terrain.ground.install") }));
  box.replaceChildren(...rows);
  nativeGround.drawCoverPatches();
  nativeGround.applyCoverPatches();
};
