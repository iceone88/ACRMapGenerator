// Props' trees, bushes and patches planted by hand ([planting] in the stage file; core/planting.py): with its tool a click plants one, and
// the button held down and moved plants a row of them, one every few metres; the right button moves the map. One planted is dragged to move it, its card
// changes its kind and height, right-click removes it. The trees found in the LiDAR (terrain.js drawScenery) are not
// changed here. Each change goes into the stage's Terrain draft (set_planting); Ctrl+Z undoes it (terrain.undo).
// terrain.js calls load, draw, startAdd, cancelAdd. The kinds and their pictures: rally_kinds.js TREES.
"use strict";

const planting = {
  label: null, // the stage whose trees `trees` are
  trees: [], // [{at: [lon, lat], kind, height}]
  most: 10000,
  catalog: { tree_models: {}, cover_models: [], shrub_models: [], stone_models: [], gravel_models: [] },
  layer: L.layerGroup(),
  drawn: null, // the bounds drawn: a stage can have thousands
  adding: null, // {kind, stroke: [trees], dots} with the tool on
  hl: null, // the tree picked: its index
  height: {}, // kind -> m, the next ones' (the tool's card); else TREES' size
  gap: {}, // kind -> m between two of a row; else TREES' gap
  queue: Promise.resolve(),
};
const TREE_FAR = 240; // m from the road: the terrain reaches 250
planting.has = (kind) => kind in TREES;
const treeOf = (kind) => TREES[`tree_${kind}`];
const heightFor = (kind) => planting.height[kind] ?? treeOf(kind).size[2];
const gapFor = (kind) => planting.gap[kind] ?? treeOf(kind).gap;
planting.modelsFor = function (kind) {
  const catalog = planting.catalog || {};
  if (kind in (catalog.tree_models || {})) return catalog.tree_models[kind];
  if (kind === "bush") return catalog.shrub_models || [];
  if (kind === "gravel") return catalog.gravel_models || [];
  if (kind === "stones") return catalog.stone_models || [];
  return catalog.cover_models || [];
};
planting.here = () => state.stepNo === STEP.props && terrain.view && terrain.view.built && terrain.show !== "3d";
planting.count = () => (state.stage && planting.label === state.stage.label ? planting.trees.length : 0);

planting.load = async function (o) {
  if (planting.label !== o.label) Object.assign(planting, { label: o.label, trees: [], hl: null });
  const d = await api("planting", o.label).catch(() => null); // no stage file yet: none
  if (planting.label !== o.label || !d) return planting.draw();
  Object.assign(planting, {
    trees: d.trees,
    most: d.most,
    catalog: {
      tree_models: d.tree_models || {},
      cover_models: d.cover_models || [],
      shrub_models: d.shrub_models || [],
      stone_models: d.stone_models || [],
      gravel_models: d.gravel_models || [],
    },
  });
  planting.draw();
  boxes.legend();
};
planting.change = function (fn, what) {
  const o = state.stage;
  const before = planting.trees;
  const trees = structuredClone(before);
  fn(trees);
  if (trees.length > planting.most) return setStatus(t("props.tree.most", { count: planting.most }));
  (terrain.undo[o.label] = terrain.undo[o.label] || []).push({ planting: before });
  planting.put(o, trees, t("props.status.changed", { stage: shown(o), what }));
};
// these into the draft, on the map at once
planting.put = function (o, trees, said) {
  planting.trees = trees;
  planting.draw();
  boxes.legend();
  planting.queue = planting.queue.then(async () => {
    try {
      await api("set_planting", o.label, trees);
      terrain.markUnsaved(o);
      setStatus(said);
    } catch (e) {
      reportError(e.message);
      planting.load(o);
    }
  });
};
planting.undo = function (before) {
  planting.closeCard();
  planting.put(state.stage, before, t("props.status.changedNoUndo", { stage: shown(state.stage), what: t("props.did.undone") }));
};
planting.remove = function (i) {
  const { name } = TREES[`tree_${planting.trees[i].kind}`];
  planting.closeCard();
  planting.change((a) => a.splice(i, 1), t("props.did.removed", { name }));
};

// --- the map: shown with the trees and buildings' box, in every step that has it; changed in Props ---
planting.dot = function ({ at, kind, height }, picked = false) {
  const { color, patch } = treeOf(kind);
  // a patch: its own width on the map; the rest a dot
  return (patch ? L.circle : L.circleMarker)([at[1], at[0]], {
    radius: patch ? height / 2 : picked ? 6 : 4.5, // a little more than those found in the LiDAR
    color: picked ? "#ffd400" : "#fff",
    weight: picked ? 3 : 1,
    fillColor: color,
    fillOpacity: patch ? 0.6 : 0.9,
    interactive: planting.here() && !planting.adding,
    bubblingMouseEvents: false,
  });
};
planting.draw = function () {
  if (!planting.here()) planting.closeCard();
  planting.layer.clearLayers();
  if (!planting.count() || !onBoxStep() || !boxOn("scenery")) return map.removeLayer(planting.layer);
  planting.layer.addTo(map);
  const box = (planting.drawn = map.getBounds().pad(0.3));
  // Props with a variant picked (the list under the stage): those outside its road faded (#530)
  const L_ = state.stepNo === STEP.props && terrain.view && terrain.view.built ? terrain.view.line : null;
  const span = L_ && variants.span(L_);
  planting.trees.forEach((tree, i) => {
    if (!box.contains([tree.at[1], tree.at[0]])) return;
    const mk = planting.dot(tree, planting.hl === i).addTo(planting.layer);
    if (span && !variants.insideAt(L_, tree.at[0], tree.at[1])) mk.setStyle({ opacity: 0.3, fillOpacity: 0.3 });
    if (!mk.options.interactive) return;
    const { name } = TREES[`tree_${tree.kind}`];
    mk.bindTooltip(`${name}${tree.mesh ? ` · ${tree.mesh}` : ""} · ${Math.round(tree.height)} m<br><span class="muted">${t("props.map.tree")}</span>`, { sticky: true });
    mk.on("contextmenu", (e) => {
      L.DomEvent.preventDefault(e.originalEvent);
      planting.remove(i);
    });
    mk.on("mousedown", (e) => e.originalEvent.button === 0 && !terrain.adding && !rally.adding && planting.grab(i, mk, e));
  });
};
// the button down on a tree: let go where it is picks it, moved takes it along
planting.grab = function (i, mk, e) {
  const from = e.containerPoint;
  let moved = false;
  map.dragging.disable();
  const move = (ev) => {
    moved = moved || ev.containerPoint.distanceTo(from) > 3;
    if (moved) mk.setLatLng(ev.latlng);
  };
  map.on("mousemove", move);
  document.addEventListener("mouseup", () => {
    map.off("mousemove", move);
    map.dragging.enable();
    if (!moved) return planting.pick(i);
    const p = mk.getLatLng();
    planting.change((a) => (a[i].at = [p.lng, p.lat]), t("props.did.moved", { name: TREES[`tree_${planting.trees[i].kind}`].name }));
  }, { once: true });
};
map.on("moveend", () => planting.drawn && !planting.drawn.contains(map.getBounds()) && planting.draw());

// --- the card (rally.js RallyCard's box): the tree picked, or with the tool on what it plants ---
planting.pick = function (i) {
  terrain.gap.close();
  rally.closeCard();
  planting.hl = i;
  planting.draw();
  planting.card();
};
planting.unpick = function () {
  if (planting.hl === null) return;
  planting.hl = null;
  planting.draw();
};
// the card of the tree picked, where one is (its index may be another's after a change)
planting.closeCard = () => planting.hl !== null && rally.closeCard();
const treeHeight = (h, kind) => {
  const [least, most] = treeOf(kind).size;
  return Math.min(most, Math.max(least, Math.round(h * 10) / 10));
};
planting.card = function () {
  const tool = planting.adding;
  const tree = tool ? null : planting.trees[planting.hl];
  const kind = tool ? tool.kind : tree.kind;
  const num = (value, min, max, title, set) => {
    const f = el("input", { type: "number", min, max, step: 0.5, value, title });
    f.onchange = () => {
      f.value = Math.min(max, Math.max(min, +f.value || value));
      set(+f.value);
    };
    return f;
  };
  const rows = [];
  const { size, patch } = treeOf(kind);
  const label = patch ? "props.tree.size" : "props.tree.height";
  const high = num(tool ? heightFor(kind) : tree.height, size[0], size[1], t(patch ? "props.tree.size.title" : "props.tree.height.title"), (h) => {
    planting.height[kind] = h;
    if (!tool) planting.change((a) => (a[planting.hl].height = treeHeight(h, kind)), t("props.tree.did.height", { m: h }));
  });
  rows.push(el("label", { className: "row tight" }, t(label), " ", high, " m"));
  const models = planting.modelsFor(kind);
  const modelPick = el("select", {},
    el("option", { value: "", textContent: "Auto / game default" }),
    ...models.map((model) => el("option", { value: model, textContent: model }))
  );
  modelPick.value = (tool ? tool.mesh : tree.mesh) || "";
  modelPick.onchange = () => {
    const mesh = modelPick.value || null;
    if (tool) {
      tool.mesh = mesh;
      return;
    }
    planting.change((a) => mesh ? (a[planting.hl].mesh = mesh) : delete a[planting.hl].mesh,
      t("props.did.model", { name: mesh || treeOf(kind).name }));
  };
  rows.push(el("label", { className: "row tight" }, "Game mesh", " ", modelPick));
  if (tool) {
    rows.push(el("label", { className: "row tight" }, t("props.tree.gap"), " ", num(gapFor(kind), 0.5, 50, t("props.tree.gap.title"), (m) => (planting.gap[kind] = m)), " m"));
    const all = el("button", { textContent: t("props.tree.clear"), disabled: !planting.trees.length });
    all.onclick = () => {
      if (!confirm(t("props.tree.clear.confirm", { count: planting.trees.length }))) return;
      planting.change((a) => a.splice(0), t("props.tree.did.clear"));
      planting.card();
    };
    rows.push(el("div", { className: "row tight" }, all));
  } else {
    const pick = el("select", {}, ...Object.values(TREES).map((d) => el("option", { value: d.kind, textContent: d.name, selected: d.kind === kind })));
    pick.onchange = () => {
      const to = pick.value;
      // A different vegetation kind must not retain a mesh from the previous kind.
      const keep = !treeOf(to).patch === !patch;
      planting.change((a) => {
        a[planting.hl].kind = to;
        a[planting.hl].height = treeHeight(keep ? a[planting.hl].height : treeOf(to).size[2], to);
        delete a[planting.hl].mesh;
      }, t("props.did.model", { name: treeOf(to).name }));
      planting.card();
    };
    const kinds = el("div", { className: "row tight" }, pick);
    const del = el("button", { textContent: t("props.card.remove") });
    del.onclick = () => planting.remove(planting.hl);
    rows.unshift(kinds);
    rows.push(el("div", { className: "row tight" }, del));
  }
  const close = el("button", { className: "close", textContent: "×", title: t("props.card.close") });
  close.onclick = () => (tool ? terrain.cancelAdd() : rally.closeCard());
  const { name, color } = TREES[`tree_${kind}`];
  rally.box.replaceChildren(el("div", { className: "rally-card-head" }, el("i", { style: `background:${color}` }), el("b", { textContent: name }), close), ...rows);
  rally.box.hidden = false;
};

// --- planting: the kind stays picked; Esc ends. The left button plants, so the right one moves the map while the tool is on ---
planting.startAdd = function (kind, mesh = null) {
  if (!terrain.view || !terrain.view.built) return setStatus(t("props.status.fetchFirst"));
  if (planting.adding && planting.adding.kind === TREES[kind].kind && planting.adding.mesh === mesh) return terrain.cancelAdd();
  terrain.cancelAdd(true);
  terrain.gap.close();
  rally.closeCard();
  if (!boxOn("scenery")) {
    view[BOX_KEYS.scenery] = true; // they would not be seen
    saveView();
    boxes.apply("scenery");
  }
  planting.adding = { kind: TREES[kind].kind, mesh, stroke: null, dots: [] };
  terrain.addButtons().forEach((b) => b.classList.toggle("active", b.dataset.add === kind));
  map.getContainer().style.cursor = "crosshair";
  map.getContainer().classList.add("planting"); // nothing else on the map takes the mouse (style.css)
  map.dragging.disable();
  map.on("mousedown", planting.down);
  map.on("mousemove", planting.move);
  document.addEventListener("mouseup", planting.up);
  planting.draw();
  planting.card();
  setStatus(t("props.tree.status", { name: TREES[kind].name }));
};
// one more of the stroke, unless the last is nearer than the gap
planting.drop = function (latlng) {
  const a = planting.adding;
  const last = a.stroke[a.stroke.length - 1];
  if (last && map.distance(latlng, [last.at[1], last.at[0]]) < gapFor(a.kind)) return;
  const L_ = terrain.view.line;
  const { i } = terrain.at(latlng);
  if (map.distance(latlng, [L_.lat[i], L_.lon[i]]) > TREE_FAR) return setStatus(t("props.status.tooFar"));
  // no two the same height
  const vary = treeOf(a.kind).patch ? 1 : 0.85 + Math.random() * 0.3;
  const tree = { at: [latlng.lng, latlng.lat], kind: a.kind, height: treeHeight(heightFor(a.kind) * vary, a.kind), ...(a.mesh ? { mesh: a.mesh } : {}) };
  a.stroke.push(tree);
  a.dots.push(planting.dot(tree).addTo(map));
};
// no menu, and nothing removed, where the right button is let go
map.getContainer().addEventListener("contextmenu", (e) => {
  if (!planting.adding) return;
  e.preventDefault();
  e.stopPropagation();
}, true);
planting.pan = function (e) {
  let [x, y] = [e.clientX, e.clientY];
  const move = (ev) => {
    map.panBy([x - ev.clientX, y - ev.clientY], { animate: false });
    [x, y] = [ev.clientX, ev.clientY];
  };
  document.addEventListener("mousemove", move);
  const up = (ev) => {
    if (ev.button !== 2) return;
    document.removeEventListener("mousemove", move);
    document.removeEventListener("mouseup", up);
  };
  document.addEventListener("mouseup", up);
};
planting.down = function (e) {
  if (e.originalEvent.button === 2) return planting.pan(e.originalEvent);
  if (e.originalEvent.button !== 0) return;
  planting.adding.stroke = [];
  planting.drop(e.latlng);
};
planting.move = (e) => planting.adding.stroke && planting.drop(e.latlng);
planting.up = function (e) {
  const a = planting.adding;
  if (!a || !a.stroke || e.button !== 0) return;
  const { stroke } = a;
  for (const d of a.dots) map.removeLayer(d);
  Object.assign(a, { stroke: null, dots: [] });
  if (!stroke.length) return;
  planting.change((list) => list.push(...stroke), t("props.tree.did.planted", { count: stroke.length }));
  planting.card();
};
planting.cancelAdd = function (quiet) {
  const a = planting.adding;
  if (!a) return;
  for (const d of a.dots) map.removeLayer(d);
  planting.adding = null;
  map.off("mousedown", planting.down);
  map.off("mousemove", planting.move);
  document.removeEventListener("mouseup", planting.up);
  map.dragging.enable();
  map.getContainer().style.cursor = "";
  map.getContainer().classList.remove("planting");
  terrain.addButtons().forEach((b) => b.classList.remove("active"));
  rally.box.hidden = true;
  planting.draw();
  if (!quiet) setStatus(t("props.status.done", { name: TREES[`tree_${a.kind}`].name }));
};
addEventListener("keydown", (e) => {
  if (state.stepNo !== STEP.props || planting.hl === null || (e.target.closest && e.target.closest("input, textarea, select"))) return;
  if (e.key !== "Delete") return;
  planting.remove(planting.hl);
});
onLanguage(() => {
  planting.draw();
  if (!rally.box.hidden && (planting.adding || planting.hl !== null)) planting.card();
});
