// Cameras: the replay's TV cameras, as the next build places them where they see the car (export/replay_cameras.py), on the
// map and in a strip along the road. A camera dragged, put on the other side or at another height stays where it was put;
// one turned off leaves its road to those before and after it. The others are placed again round them at each change,
// which goes into the stage's Terrain draft ([replay]) until the project's Save (Build saves first); the panel says
// whether the changes are saved and in the last build. The camera shown is always the one in use
// where the car is, so choosing a camera moves the car to it. From the camera: the 3D view through its lens (viewer3d.js tv).
// A variant picked in the list under the stage (#530): its own cameras along its own road ([[variants]] replay, #537).
"use strict";

const replay = {
  layer: L.layerGroup(),
  view: null, // replay_view() of the selected stage
  label: null, // its stage
  m: null, // where the car is along the road
  mode: "map", // or "tv": from the camera
  off: null, // the place turned off that is shown in the panel: its index
  undo: {}, // stage label -> [{hand: the cameras set by hand before a change, drive: whose}] (Ctrl+Z)
  shownDrive: null, // the variant whose cameras are shown (null: the full stage's)
  queue: Promise.resolve(), // the changes, one after the other
  play: { on: false, last: 0, v: 0, speeds: null },
  shot: null, // what moves with the car: {car, sight} on the map
  cells: [], // the strip's cameras
};
const REPLAY_FAR_ZOOM = 14; // further out the cameras are dots
const REPLAY_LOW = 0.9; // sees less of its road than this: shown in the warning colour
const replayBuilt = () => !!(replay.view && replay.view.built && replay.view.cameras && replay.view.cameras.length);
// the variant picked in the list under the stage (null: the full stage)
Object.defineProperty(replay, "drive", { get: () => variants.name() || null });
variants.onChange(({ picked }) => {
  if (state.stepNo !== STEP.replay || !state.stage || !picked) return;
  replay.select(state.stage, true);
});
// Ctrl+Z of one removed (1 · Route): its changes here forgotten, as a new one may take its name
replay.forget = function (o, names) {
  const list = replay.undo[o.label];
  if (list) replay.undo[o.label] = list.filter((e) => !e.drive || names.includes(e.drive));
};

// --- the step ---
replay.enter = function () {
  hideRoute();
  replay.layer.addTo(map);
  $("replay-box").hidden = false;
  $("replay-switch").hidden = false;
  map.invalidateSize();
  if (state.stage) replay.select(state.stage, true);
  else replay.none();
};
replay.leave = function () {
  replay.setMode("map");
  replay.playToggle(false);
  if (measure.on) measure.finish();
  measure.clear();
  map.removeLayer(replay.layer);
  for (const id of ["replay-box", "replay-switch", "replay-strip"]) $(id).hidden = true;
  replay.view = null;
  showRoute();
};
// no stage chosen (the location): every stage's line, each one a click away
replay.none = function (keepView = true) {
  replay.setMode("map");
  replay.view = null;
  replay.draw();
  $("replay-title").textContent = t("cameras.heading");
  replay.say(t("cameras.pickStage"));
  stageLines(replay.layer, replay.select, keepView);
};
replay.select = async function (o, keepView = false) {
  const was = state.stage;
  state.stage = o;
  markSelected(); // (the list under it: another stage's picked one is not this one's)
  const drive = replay.drive;
  const other = was !== o || !replay.view || replay.shownDrive !== drive;
  if (other) {
    replay.setMode("map");
    Object.assign(replay, { view: null, off: null });
    // the same one opened again (a save): the car stays; another road (a variant): from its start
    if (replay.label !== o.label || replay.shownDrive !== drive) Object.assign(replay, { label: o.label, m: null });
    replay.shownDrive = drive;
    replay.draw();
  }
  $("replay-title").textContent = shown(o);
  if (other) replay.say(t("cameras.placing"));
  // whether the stage changed since its build: said once known (it can wait for a download), the cameras do not wait for it
  refreshStates().then(() => state.stage === o && state.stepNo === STEP.replay && replayBuilt() && replay.panel());
  let v;
  try {
    v = await api("replay_view", o.label, drive);
  } catch (e) {
    if (drive && /no variant/.test(e.message) && state.stage === o && replay.drive === drive) return variants.pick(null); // removed meanwhile
    reportError(e.message);
    if (state.stage === o && state.stepNo === STEP.replay) replay.say(e.message, "error");
    return;
  }
  if (state.stage !== o || state.stepNo !== STEP.replay || replay.drive !== drive) return; // asked again since
  if (v.drive_built === false) {
    // a variant the last build did not make: its road is not there yet
    replay.view = null;
    replay.draw();
    replay.say(t("cameras.variant.notBuilt", { name: (variants.chosen() || { title: drive }).title }), "warning");
    boxes.load(o);
    return;
  }
  replay.show(v);
  boxes.load(o);
  if (!v.built && !keepView && o.trace.length) map.fitBounds(L.latLngBounds(o.trace.map(ll)).pad(0.08));
  else if (v.built && !keepView) map.fitBounds(L.latLngBounds(v.line.lonlat.map(ll)).pad(0.08));
};
// a view as the app gives it, drawn; the car stays where it is
replay.show = function (v) {
  const was = replay.view;
  replay.view = v;
  replay.off = null;
  if (v.built) {
    replay.m = Math.min(v.length_m, replay.m ?? v.start_m);
    if (!was || was.line !== v.line) replay.play.speeds = null; // the road's speeds: from its line
  }
  replay.draw();
};
// one line in the panel instead of the cameras
replay.say = (text, className = "muted") => $("replay-meta").replaceChildren(el("div", { className, textContent: text }));

// --- where things are ---
// the line's point at m: [i, part of the way to the next]
replay.on = function (m) {
  const { m: ms } = replay.view.line;
  const f = (Math.max(0, Math.min(1, m / replay.view.length_m)) * (ms.length - 1)) || 0;
  const i = Math.min(ms.length - 2, Math.floor(f));
  return [i, f - i];
};
replay.lerp = function (list, m) {
  const [i, k] = replay.on(m);
  return list[i].map((a, c) => a + (list[i + 1][c] - a) * k);
};
replay.latlng = (m) => ll(replay.lerp(replay.view.line.lonlat, m));
replay.stretch = function (a, b) {
  const { m: ms, lonlat } = replay.view.line;
  return [replay.latlng(a), ...lonlat.filter((_, i) => ms[i] > a && ms[i] < b).map(ll), replay.latlng(b)];
};
// the camera in use at m: its index
replay.at = function (m) {
  const c = replay.view.cameras;
  let i = c.length - 1;
  while (i > 0 && c[i].from_m > m) i--;
  return i;
};
replay.hidden = (m) => replay.view.gaps.some(([a, b]) => m >= a && m < b);
// the point of the road nearest a place, in m
replay.nearest = function (latlng) {
  const { m: ms, lonlat } = replay.view.line;
  let best = 0,
    bd = Infinity;
  lonlat.forEach((p, i) => {
    const d = map.distance(latlng, ll(p));
    if (d < bd) [bd, best] = [d, i];
  });
  return ms[best];
};

// --- drawing: the map, the panel and the strip ---
replay.draw = function () {
  replay.layer.clearLayers();
  replay.shot = null;
  const v = replay.view;
  for (const id of ["replay-card", "replay-off", "replay-along", "replay-auto"]) $(id).hidden = !replayBuilt();
  $("replay-strip").hidden = !replayBuilt();
  $("legend").hidden = !replayBuilt() || replay.mode === "tv";
  if (!replayBuilt() && state.stage && state.stage.trace.length) L.polyline(state.stage.trace.map(ll), { color: stageColor(state.stage), weight: 4, opacity: 0.9 }).addTo(replay.layer);
  if (!v) return;
  if (!replayBuilt()) return replay.noCameras();
  map.invalidateSize();
  replay.legend();
  const road = v.line.lonlat.map(ll);
  L.polyline(road, { color: "#1d2228", weight: 8, opacity: 0.75, interactive: false }).addTo(replay.layer);
  L.polyline(road, { color: "#f5f5f5", weight: 4.5 })
    .on("click", (e) => replay.go(replay.nearest(e.latlng)))
    .addTo(replay.layer);
  replay.used = L.polyline([], { color: "#4c8dff", weight: 5, interactive: false }).addTo(replay.layer);
  for (const [a, b] of v.gaps)
    L.polyline(replay.stretch(a, b), { color: "#e53935", weight: 7, lineCap: "butt" })
      .bindTooltip(t("cameras.map.hidden", { metres: Math.round(b - a) }), { sticky: true })
      .on("click", (e) => replay.go(replay.nearest(e.latlng)))
      .addTo(replay.layer);
  replay.markers = v.cameras.map(replay.marker);
  v.by_hand.off.forEach((p, i) =>
    L.marker(ll(p), { icon: replay.icon("×", "off"), keyboard: false })
      .bindTooltip(t("cameras.map.off"), { direction: "top", offset: [0, -10] })
      .on("click", () => replay.pickOff(i))
      .addTo(replay.layer),
  );
  replay.panel();
  replay.strip();
  replay.move();
};
replay.icon = (text, cls) => L.divIcon({ className: "", html: `<div class="tvcam ${cls}">${text}</div>`, iconSize: [22, 22], iconAnchor: [11, 11] });
replay.look = (c, i) => [i === replay.at(replay.m) && "on", c.fixed !== undefined && "hand", c.seen < REPLAY_LOW && "low"].filter(Boolean).join(" ");
replay.marker = function (c, i) {
  const mk = L.marker(ll(c.at), { icon: replay.icon(i + 1, replay.look(c, i)), draggable: true, keyboard: false });
  mk.bindTooltip(`${t("cameras.map.camera", { n: i + 1, seen: Math.round(c.seen * 100) })}<br><span class="muted">${t("cameras.map.how")}</span>`, { direction: "top", offset: [0, -10] });
  mk.on("click", () => replay.pick(i));
  mk.on("contextmenu", (e) => {
    L.DomEvent.preventDefault(e.originalEvent);
    replay.turnOff(c);
  });
  mk.on("dragstart", () => replay.pick(i));
  mk.on("drag", () => replay.shot && replay.shot.sight.setLatLngs([mk.getLatLng(), replay.latlng(replay.m)]).setStyle({ color: "#90a4ae", dashArray: "5 5" }));
  mk.on("dragend", () => {
    const p = mk.getLatLng();
    replay.put(c, { at: [p.lng, p.lat] });
  });
  return mk.addTo(replay.layer);
};
// what changes as the car moves: the car, the line from the camera in use to it, that camera and its road
replay.move = function () {
  const v = replay.view;
  if (!replayBuilt()) return;
  const i = replay.at(replay.m),
    c = v.cameras[i],
    at = replay.latlng(replay.m),
    hidden = replay.hidden(replay.m);
  if (!replay.shot) {
    replay.shot = {
      sight: L.polyline([], { weight: 2, interactive: false }).addTo(replay.layer),
      car: L.circleMarker(at, { pane: "car", radius: 7, color: "#fff", weight: 3, fillColor: "#ff3b3b", fillOpacity: 1, interactive: false }).addTo(replay.layer),
    };
  }
  replay.shot.car.setLatLng(at);
  replay.shot.sight.setLatLngs([ll(c.at), at]).setStyle({ color: hidden ? "#e53935" : "#2e9d47", dashArray: null });
  if (replay.shot.i !== i) {
    const was = replay.shot.i;
    replay.shot.i = i;
    replay.used.setLatLngs(replay.stretch(c.from_m, c.to_m));
    for (const k of [was, i]) {
      // the class alone: another icon would end a drag under way
      const d = k !== undefined && replay.markers[k].getElement();
      if (d) d.firstChild.className = `tvcam ${replay.look(v.cameras[k], k)}`;
      if (k !== undefined && replay.cells[k]) replay.cells[k].classList.toggle("on", k === i);
    }
    replay.card();
  }
  replay.stripCar();
  $("rp-km").textContent = along.text(v, replay.m);
  if (replay.mode === "tv") replay.film();
};
// the car to m: by hand, so it stops
replay.go = function (m) {
  replay.playToggle(false);
  const back = replay.off !== null; // from a place turned off: the camera's panel again, though it be the same one
  replay.off = null;
  replay.m = Math.max(0, Math.min(replay.view.length_m, m));
  replay.move();
  if (back) replay.card();
};
// a camera chosen: the car to it, unless it is on its road already
replay.pick = function (i, seen = false) {
  const c = replay.view.cameras[i];
  if (!c) return;
  replay.go(replay.at(replay.m) === i ? replay.m : c.at_m);
  if (seen && !map.getBounds().pad(-0.1).contains(ll(c.at))) map.panTo(ll(c.at));
};
replay.pickOff = function (i) {
  replay.playToggle(false);
  replay.off = i;
  replay.card();
  const p = ll(replay.view.by_hand.off[i]);
  if (!map.getBounds().contains(p)) map.panTo(p);
};
// nothing to show: no Stage IR for this stage, or none of its cameras left
replay.noCameras = function () {
  if (replay.view.built) {
    replay.say(t("cameras.noneLeft"));
    $("replay-auto").hidden = false;
    return;
  }
  replay.say(t("cameras.noIr"));
  $("replay-meta").append(replay.buildButton());
};
replay.buildButton = function () {
  const b = el("button", { className: "primary", textContent: t("cameras.build"), title: t("cameras.build.title") });
  const again = () => state.stepNo === STEP.replay && replay.select(state.stage, true);
  b.onclick = async () => (await ensureStageIr(state.stage, "cameras", again)) && again();
  return el("div", { className: "row tight" }, b);
};
// the Stage IR as it is, its cameras placed again with the changes saved (pipeline step replay_cameras, as Build does)
replay.buildCamsButton = function () {
  const o = state.stage;
  const b = el("button", { className: "primary", textContent: t("cameras.buildCams"), title: t("cameras.buildCams.title") });
  b.onclick = async () => {
    if (build.job && build.job.running) return setStatus(t("cameras.buildCams.busy"));
    await startBuild([o.label], ["replay_cameras"], false);
    if (!(build.job && build.job.running)) return; // not started (an error)
    build.whenDone = (j) => j.state === "done" && state.stage === o && state.stepNo === STEP.replay && replay.select(o, true);
    setStatus(t("cameras.buildCams.running", { stage: shown(o) }));
  };
  return el("div", { className: "row tight" }, b);
};

replay.panel = function () {
  const v = replay.view,
    { cameras, off } = v.by_hand;
  const parts = [t("cameras.count", { count: v.cameras.length }), t("cameras.seen", { percent: Math.round(v.coverage * 100) })];
  $("replay-meta").replaceChildren(el("div", { textContent: parts.join(" · ") }));
  const add = (text, cls) => $("replay-meta").append(el("div", { className: cls, textContent: text }));
  if (cameras.length) add(t("cameras.byHand", { count: cameras.length }), "muted");
  if (v.left_out.length) add(t("cameras.leftOut", { count: v.left_out.length }), "warning small");
  // where the changes made here are on their way to the game: not saved yet (the Terrain draft), saved but not in the
  // last build, or in it
  const where = !v.saved ? "notSaved" : !v.in_build ? "notBuilt" : cameras.length || off.length ? "inBuild" : null;
  if (where) add(t(`cameras.where.${where}`), where === "inBuild" ? "muted small" : "warning small");
  const label = state.stage.label;
  if (build.states[label] && ir3dNeed(label)) {
    add(t("cameras.older"), "warning small");
    $("replay-meta").append(replay.buildButton());
  } else if (build.states[label] && where === "notBuilt") $("replay-meta").append(replay.buildCamsButton());
  $("replay-auto").disabled = !cameras.length && !off.length;
  // the places turned off, then the cameras in the order of the road
  $("replay-off").hidden = !off.length;
  $("replay-off-list").replaceChildren(
    ...off.map((p, i) => {
      const on = el("button", { textContent: t("cameras.on"), title: t("cameras.on.title") });
      on.onclick = (e) => {
        e.stopPropagation();
        replay.turnOn(i);
      };
      const li = el("li", {}, el("span", { className: "km", textContent: along.text(v, replay.nearest(ll(p))) }), el("span", { className: "grow", textContent: t("cameras.off.one") }), on);
      li.onclick = () => replay.pickOff(i);
      return li;
    }),
  );
  $("replay-list").replaceChildren(
    ...v.cameras.map((c, i) => {
      const li = el(
        "li",
        {},
        el("span", { className: "tvcam-no", textContent: i + 1 }),
        el("span", { className: "km", textContent: along.text(v, c.at_m) }),
        el("span", { className: `grow${c.seen < REPLAY_LOW ? " warn" : ""}`, textContent: t("cameras.list.seen", { percent: Math.round(c.seen * 100) }) }),
        c.fixed === undefined ? null : el("span", { className: "muted small", textContent: t("cameras.list.hand") }),
      );
      li.onclick = () => replay.pick(i, true);
      return li;
    }),
  );
};
// the camera in use where the car is, or the place turned off that was picked, with what can be changed
replay.card = function () {
  const v = replay.view;
  const i = replay.at(replay.m),
    c = v.cameras[i];
  for (const [k, li] of [...$("replay-list").children].entries()) li.classList.toggle("on", k === i);
  const list = $("replay-list"),
    now = list.children[i];
  if (now) list.scrollTop = now.offsetTop - list.offsetTop - (list.clientHeight - now.offsetHeight) / 2;
  const row = (label, ...value) => el("div", { className: "cam-row" }, el("span", { className: "muted", textContent: label }), el("span", {}, ...value));
  if (replay.off !== null) {
    const on = el("button", { textContent: t("cameras.on"), title: t("cameras.on.title") });
    on.onclick = () => replay.turnOn(replay.off);
    $("replay-card").replaceChildren(el("b", { textContent: t("cameras.off.one") }), el("p", { className: "muted small", textContent: t("cameras.off.help") }), on);
    return;
  }
  const step = (d, text, title) => {
    const b = el("button", { textContent: text, title, disabled: !v.cameras[i + d] });
    b.onclick = () => replay.pick(i + d, true);
    return b;
  };
  const side = (name) => {
    const b = el("button", { className: c.side === name ? "on" : "", textContent: t(`cameras.side.${name}`), title: t("cameras.side.title") });
    b.onclick = () => c.side !== name && replay.otherSide(c);
    return b;
  };
  const high = el("input", { type: "range", min: 0.5, max: Math.max(12, Math.ceil(c.over_road)), step: 0.5, value: c.over_road, title: t("cameras.height.title") });
  const said = el("span", { textContent: `${c.over_road.toFixed(1)} m` });
  high.oninput = () => (said.textContent = `${(+high.value).toFixed(1)} m`);
  high.onchange = () => replay.put(c, { over_road: +high.value });
  const frameWidth = Number(c.frame_width_m ?? 8);
  const zoomOut = el("input", { type: "range", min: 8, max: 20, step: 1, value: frameWidth, title: t("cameras.zoomOut.title") });
  const zoomSaid = el("span", { textContent: frameWidth.toFixed(1) + " m" });
  zoomOut.oninput = () => (zoomSaid.textContent = (+zoomOut.value).toFixed(1) + " m");
  zoomOut.onchange = () => replay.put(c, { frame_width_m: +zoomOut.value });
  const hand = el("input", { type: "checkbox", checked: c.fixed !== undefined });
  hand.onchange = () => (hand.checked ? replay.put(c, {}) : replay.release(c));
  const off = el("button", { textContent: t("cameras.turnOff"), title: t("cameras.turnOff.title") });
  off.onclick = () => replay.turnOff(c);
  $("replay-card").replaceChildren(
    el("div", { className: "cam-head" }, step(-1, "‹", t("cameras.previous")), el("b", { textContent: t("cameras.camera", { n: i + 1 }) }), step(1, "›", t("cameras.next"))),
    row(t("cameras.films"), t("cameras.films.metres", { metres: Math.round(c.to_m - c.from_m) })),
    row(t("cameras.sees"), el("span", { className: c.seen < REPLAY_LOW ? "warn" : "", textContent: `${Math.round(c.seen * 100)} %` })),
    row(t("cameras.side"), side("left"), side("right")),
    row(t("cameras.height"), said),
    high,
    row(t("cameras.zoomOut"), zoomSaid),
    zoomOut,
    el("label", { className: "row tight", title: t("cameras.fixed.title") }, hand, " ", t("cameras.fixed")),
    el("p", { className: "muted small", textContent: t(c.fixed === undefined ? "cameras.fixed.off" : "cameras.fixed.on") }),
    el("div", { className: "row tight" }, off),
  );
};
replay.legend = function () {
  if (state.stepNo !== STEP.replay || !replayBuilt()) return;
  const more = boxes.rows();
  $("legend").replaceChildren(
    el("div", { className: "legend-head", textContent: t("cameras.heading") }),
    legendRow("#e53935", t("cameras.legend.hidden")),
    legendRow("#4c8dff", t("cameras.legend.used")),
    ...(more.length ? [el("div", { className: "legend-sep" }), ...more] : []),
  );
};

// --- the strip under the map: each camera's stretch of the road, the metres it does not see under it, the car ---
replay.strip = function () {
  const v = replay.view,
    box = $("replay-road");
  if (!replayBuilt()) return;
  const W = Math.max(200, box.clientWidth),
    H = box.clientHeight || 65,
    pad = 12;
  const x = (m) => pad + ((W - 2 * pad) * m) / v.length_m;
  const ns = "http://www.w3.org/2000/svg";
  const add = (to, tag, attrs, text) => {
    const n = document.createElementNS(ns, tag);
    for (const [k, val] of Object.entries(attrs)) n.setAttribute(k, val);
    if (text != null) n.textContent = text;
    to.append(n);
    return n;
  };
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("width", W);
  svg.setAttribute("height", H);
  replay.cells = v.cameras.map((c, i) => {
    const a = x(c.from_m),
      w = Math.max(1, x(c.to_m) - a - 1);
    const g = add(svg, "g", { class: replay.look(c, i) });
    add(g, "rect", { x: a, y: 8, width: w, height: 22, rx: 2 });
    if (w > 14) add(g, "text", { x: a + w / 2, y: 23, "text-anchor": "middle" }, i + 1);
    add(g, "title", {}, `${t("cameras.map.camera", { n: i + 1, seen: Math.round(c.seen * 100) })}`);
    return g;
  });
  for (const [a, b] of v.gaps) add(svg, "rect", { x: x(a), y: 33, width: Math.max(2, x(b) - x(a)), height: 7, class: "t-hidden" });
  const kms = Math.floor((v.length_m - v.start_m) / 1000);
  const every = Math.max(1, Math.ceil(kms / ((W - 2 * pad) / 50)));
  for (let k = 0; k <= kms; k += every) add(svg, "text", { x: x(v.start_m + k * 1000), y: H - 8, class: "t-axis", "text-anchor": "middle" }, `${k} km`);
  for (const [m, color] of [[v.start_m, TIMING_COLORS.start], [v.finish_m, TIMING_COLORS.finish]]) add(svg, "line", { x1: x(m), x2: x(m), y1: 3, y2: 44, stroke: color, "stroke-width": 2 });
  const car = add(svg, "line", { y1: 2, y2: 46, class: "t-car" });
  replay.stripCar = () => {
    car.setAttribute("x1", x(replay.m));
    car.setAttribute("x2", x(replay.m));
  };
  const to = (e) => replay.go(((e.clientX - svg.getBoundingClientRect().left - pad) / (W - 2 * pad)) * v.length_m);
  svg.onpointerdown = (e) => {
    if (e.button !== 0) return;
    svg.setPointerCapture(e.pointerId);
    to(e);
  };
  svg.onpointermove = (e) => svg.hasPointerCapture(e.pointerId) && to(e);
  svg.onpointerup = () => {
    const at = replay.latlng(replay.m);
    if (replay.mode === "map" && !map.getBounds().contains(at)) map.panTo(at);
  };
  box.replaceChildren(svg);
};
replay.stripCar = () => {};

// --- changes: the cameras set by hand, as they are to be; the app places the others round them ---
replay.change = function (fn, what) {
  const o = state.stage,
    drive = replay.drive;
  setStatus(t("cameras.status.placing"));
  replay.queue = replay.queue.then(async () => {
    if (state.stage !== o || replay.drive !== drive || !replay.view || !replay.view.built) return;
    const before = replay.view.by_hand,
      hand = structuredClone(before);
    fn(hand);
    if (await replay.put_(o, hand, t("cameras.status.changed", { stage: shown(o), what }), drive)) (replay.undo[o.label] = replay.undo[o.label] || []).push({ hand: before, drive });
  });
  return replay.queue;
};
// drive: whose cameras (a variant's, null: the full stage's)
replay.put_ = async function (o, hand, said, drive = null) {
  let v = null;
  try {
    v = await api("set_replay", o.label, hand, drive);
    // the list under the stage keeps a variant's as they are now: Route's Ctrl+Z of its removal brings them back
    const mine = drive && variants.list.find((x) => x.name === drive);
    if (mine) mine.replay = v.by_hand;
    // built again since: its line too
    if (v.built && (v.ir !== (replay.view && replay.view.ir) || replay.shownDrive !== drive)) v = await api("replay_view", o.label, drive);
    else if (v.built) v.line = replay.view.line;
    terrain.markUnsaved(o);
    setStatus(said);
  } catch (e) {
    setStatus("");
    reportError(e.message);
  }
  if (state.stage !== o || state.stepNo !== STEP.replay || replay.drive !== drive) return !!v;
  if (v) replay.show(v);
  else replay.draw(); // a marker dragged goes back
  return !!v;
};
const samePlace = (a, b) => a[0] === b[0] && a[1] === b[1];
// the entry of a camera set by hand in `hand` (its index), by its place: the list may have changed since it was drawn
replay.entry = function (c, v = replay.view) {
  const mine = c.fixed === undefined ? null : v.by_hand.cameras[c.fixed];
  return (hand) => (mine ? hand.cameras.findIndex((k) => samePlace(k.at, mine.at)) : -1);
};
// a camera set by hand: `to` its new place (at) or height (over_road), the rest as it is. It stays the one shown
replay.put = async function (c, to) {
  const n = replay.view.cameras.indexOf(c) + 1,
    entry = replay.entry(c);
  const camera = { at: c.at, over_road: Math.max(0.5, Math.min(30, c.over_road)), frame_width_m: Number(c.frame_width_m ?? 8), ...to };
  const what = t(to.frame_width_m !== undefined ? "cameras.did.zoomOut" : to.at ? "cameras.did.moved" : to.over_road ? "cameras.did.height" : "cameras.did.fixed", { n, metres: to.frame_width_m !== undefined ? camera.frame_width_m.toFixed(1) : camera.over_road.toFixed(1) });
  let mine;
  await replay.change((hand) => {
    const i = entry(hand);
    mine = i < 0 ? hand.cameras.length : i;
    hand.cameras[mine] = camera;
  }, what);
  if (!replayBuilt()) return;
  const now = replay.view.cameras.findIndex((k) => k.fixed === mine);
  if (now >= 0 && now !== replay.at(replay.m)) replay.go(replay.view.cameras[now].at_m);
};
replay.release = function (c) {
  const entry = replay.entry(c);
  return replay.change((hand) => hand.cameras.splice(entry(hand), 1), t("cameras.did.released", { n: replay.view.cameras.indexOf(c) + 1 }));
};
// across the road, as far from its middle
replay.otherSide = function (c) {
  const [lon, lat] = replay.lerp(replay.view.line.lonlat, c.at_m);
  return replay.put(c, { at: [2 * lon - c.at[0], 2 * lat - c.at[1]] });
};
replay.turnOff = function (c) {
  const entry = replay.entry(c);
  return replay.change((hand) => {
    const i = entry(hand);
    if (i >= 0) hand.cameras.splice(i, 1);
    hand.off.push(c.at);
  }, t("cameras.did.off", { n: replay.view.cameras.indexOf(c) + 1 }));
};
replay.turnOn = function (i) {
  const p = replay.view.by_hand.off[i];
  return replay.change((hand) => (hand.off = hand.off.filter((q) => !samePlace(p, q))), t("cameras.did.on"));
};
replay.allAutomatic = function () {
  const { cameras, off } = replay.view.by_hand;
  if (!confirm(t("cameras.auto.confirm", { count: cameras.length + off.length }))) return;
  return replay.change((hand) => Object.assign(hand, { cameras: [], off: [] }), t("cameras.did.auto"));
};
replay.undoLast = function () {
  const o = state.stage;
  replay.queue = replay.queue.then(async () => {
    const list = (o && replay.undo[o.label]) || [];
    if (!list.length || state.stage !== o) return setStatus(t("cameras.status.noUndo"));
    const e = list[list.length - 1];
    if (await replay.put_(o, e.hand, t("cameras.status.undone", { stage: shown(o) }), e.drive)) list.pop();
    if (replay.drive !== e.drive) variants.pick(e.drive); // its cameras shown (onChange reads them)
  });
  return replay.queue;
};

// --- playing: the car goes along the road at the speed its bends allow, from camera to camera ---
replay.playToggle = function (on = !replay.play.on) {
  const P = replay.play,
    v = replay.view;
  if (on && !replayBuilt()) return;
  if (P.on === on) return;
  P.on = on;
  $("rp-play").innerHTML = NP_ICONS[on ? "pause" : "play"];
  if (!on) return;
  replay.off = null;
  if (replay.m >= v.length_m - 1) replay.m = v.start_m;
  P.speeds = P.speeds || npProfile(v.line.lonlat);
  P.v = 0;
  P.last = performance.now();
  requestAnimationFrame(replay.tick);
};
replay.tick = function (now) {
  const P = replay.play,
    v = replay.view;
  if (!P.on || !v) return;
  const dt = Math.max(0, Math.min(0.1, (now - P.last) / 1000));
  P.last = now;
  P.speeds = P.speeds || npProfile(v.line.lonlat); // the cameras were placed again
  const want = P.speeds[replay.on(replay.m)[0]];
  P.v += Math.max(-8 * dt, Math.min(5 * dt, want - P.v));
  replay.m = Math.min(v.length_m, replay.m + Math.max(0.5, P.v) * dt);
  replay.move();
  const at = replay.latlng(replay.m);
  if (replay.mode === "map" && !map.getBounds().pad(-0.15).contains(at)) map.panTo(at);
  if (replay.m >= v.length_m) return replay.playToggle(false);
  requestAnimationFrame(replay.tick);
};

// --- from the camera: the last build in 3D through the lens of the camera in use ---
replay.setMode = async function (mode) {
  const o = state.stage;
  if (mode === "tv" && (!replayBuilt() || !window.viewer3d)) mode = "map";
  if (mode === replay.mode) return;
  replay.mode = mode;
  const tv = mode === "tv";
  for (const b of document.querySelectorAll("#replay-switch button")) b.classList.toggle("on", b.dataset.rshow === mode);
  document.body.classList.toggle("replay-tv", tv);
  $("map").style.visibility = tv ? "hidden" : "";
  if (tv) {
    map.closePopup();
    $("legend").hidden = true;
    replay.film();
    await window.viewer3d.show(o.label, replay.shownDrive); // a variant: its road on the full stage's level
    return;
  }
  if (window.viewer3d) {
    window.viewer3d.tv(null);
    window.viewer3d.hide();
  }
  $("legend").hidden = !replayBuilt();
  map.invalidateSize();
  if (replayBuilt()) map.setView(replay.latlng(replay.m), map.getZoom());
};
replay.film = function () {
  const { xyz } = replay.view.line;
  const ahead = Math.min(replay.view.length_m, replay.m + 4);
  window.viewer3d.tv({ camera: replay.view.cameras[replay.at(replay.m)].position, car: replay.lerp(xyz, replay.m), ahead: replay.lerp(xyz, ahead) });
};

// --- keys (view.js): Space plays, ← → the camera before and after, Delete turns it off; B (background), D (measure) as in Route ---
replay.key = function (e, k) {
  if (k === "escape" && (measure.on || measure.points.length)) return measure.escape();
  if (k === "backspace" && measure.on) {
    e.preventDefault();
    return measure.undo();
  }
  if (!e.repeat && k === "b") return nextBase();
  if (!e.repeat && k === "d" && replay.mode === "map") return measure.toggle();
  if (!replayBuilt()) return;
  const i = replay.at(replay.m);
  if (k === " ") {
    e.preventDefault();
    if (!e.repeat) replay.playToggle();
  } else if (k === "arrowleft" || k === "arrowright") {
    e.preventDefault();
    replay.pick(i + (k === "arrowleft" ? -1 : 1), true);
  } else if (k === "delete" && !e.repeat && replay.off === null) replay.turnOff(replay.view.cameras[i]);
};
const replayDots = () => map.getContainer().classList.toggle("tvcam-dots", map.getZoom() < REPLAY_FAR_ZOOM);
map.on("zoomend", replayDots);
replayDots();
new ResizeObserver(() => {
  if (state.stepNo !== STEP.replay || !replayBuilt()) return;
  replay.strip();
  replay.stripCar();
}).observe($("replay-road"));
onLanguage(() => {
  if (state.stepNo !== STEP.replay) return;
  if (!state.stage) return replay.none();
  replay.draw();
});
window.addEventListener("pywebviewready", () => {
  $("rp-play").innerHTML = NP_ICONS.play;
  $("rp-play").onclick = () => replay.playToggle();
  $("replay-auto").onclick = () => replay.allAutomatic();
  for (const b of document.querySelectorAll("#replay-switch button[data-rshow]")) b.onclick = () => replay.setMode(b.dataset.rshow);
});
