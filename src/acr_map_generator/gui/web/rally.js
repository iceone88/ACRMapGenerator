// Props' rally day ([rally] in the stage file; export/rally.py, export/rally_view.py): the control, radio and medical
// signs, tape on its poles, no-public signs, barriers, vehicles, spectators; and by hand only the chicane's
// bales with chevrons, its boards and cones (rally_kinds.js). The rules place them (the build does, until something is
// changed here); from the first change on, what is on the map is what is built, like the roadside's runs.
// Everything is free on the map, on the road too: a click with its tool (view.js PROP_SETS) puts one there, dragging
// moves it, the handle of the one picked turns it, its card changes which way its chevrons point. A tape or crowd barriers are drawn point
// by point (the last one again, or Enter, finishes) and changed by its points.
// Each change goes into the stage's Terrain draft (set_rally; the stage file on Save); Ctrl+Z undoes it (terrain.undo).
// With variants, the one picked in the list under the stage (variants.js) is the drive shown: a variant's own signs,
// points, vehicles and course marking are shown and changed (its [[variants]] rally), with its road and its start,
// finish and stop; what every drive shares is seen, changed with the full stage picked; the full stage's and the other
// variants' own, and what is outside its road, are faded (#530).
// terrain.js calls load, render, draw, startAdd, cancelAdd.
"use strict";

const rally = {
  label: null, // the stage whose rally day `data` is
  data: null, // rally_view(): {config, groups, placed, objects, notes, drives, drive_groups, drive, shared, others}
  layer: L.layerGroup(), // in terrain.layer: redrawn with it
  adding: null, // {kind, turn, model, color, next, at} (startAdd) or, a line (RALLY_LINES), {kind, color, pts, rubber}
  ghost: L.layerGroup(), // what the next click puts, under the cursor
  hl: null, // the object picked: its index
  handle: null, // what turns it
  marks: {}, // index -> what draws it: its marker, or a line's polylines (rally_groups.js moves them together)
  busy: 0,
  queue: Promise.resolve(), // the changes on their way to the draft, in the order made
};
rally.has = (kind) => kind in RALLY;
rally.here = () => state.stepNo === STEP.props && terrain.view && terrain.view.built && terrain.show !== "3d";
rally.on = () => !!(rally.data && rally.data.config && rally.data.config.enabled);
// the kinds each drive has of its own (core.rally.DRIVE_KINDS); the others stand once, for every drive
rally.ownKinds = () => (rally.data && rally.data.drive_groups ? rally.data.drive_groups.flatMap((g) => rally.data.groups[g]) : []);
// a variant's own shown: what every drive shares is not changed then (only with the full stage chosen)
rally.shared = (kind) => !!rally.drive && !rally.ownKinds().includes(kind);
// the variant whose own items are shown ("": the full stage): the one picked in the list under the stage
Object.defineProperty(rally, "drive", { get: () => variants.name() || "" });
// the variant shown, as Route has it (its line and points), or null
rally.driveShown = () => (rally.drive && rally.label === (state.stage || {}).label ? variants.chosen() : null);

rally.load = async function (o) {
  if (rally.label !== o.label) Object.assign(rally, { label: o.label, data: null, hl: null });
  rally.busy++;
  const drive = rally.drive;
  let d;
  try {
    d = await api("rally_view", o.label, drive || null);
  } catch (e) {
    d = { error: e.message, objects: [] };
  }
  rally.busy--;
  if (rally.label !== o.label || rally.drive !== drive) return;
  if (d.error && drive) return variants.pick(null); // the variant is gone (removed in Route): the full stage's (onChange)
  rally.data = d;
  rally.show(o);
};
// another picked in the list under the stage (or the list read again: its road may have moved there)
variants.onChange(({ picked }) => {
  const o = state.stage;
  if (!o || rally.label !== o.label || !onTerrainStep()) return;
  if (picked && !rally.quiet) {
    terrain.cancelAdd(true);
    rally.closeCard();
    rally.hl = null;
    return rally.load(o);
  }
  if (rally.here()) rally.redrawAll();
});
rally.show = function (o) {
  if (state.stage !== o || !onTerrainStep()) return;
  rally.render();
  const moved = (rally.timingOf || "") !== rally.drive; // another drive's start, finish and stop: the map again
  if (moved) rally.redrawAll(); // (which draws the rally items)
  else rally.draw();
  terrain.legend(); // its rally items box, with how many
};
// the map in Props for the drive picked: its road, the runs and trees faded outside it, its start, finish and stop
rally.redrawAll = function () {
  rally.timingOf = rally.drive;
  terrain.draw();
  planting.draw();
};

// --- changes: into the Terrain draft; what was there before is kept for Ctrl+Z (terrain.undo: {rally, drive}) ---
// a variant's: its own list only (the settings are the full stage's)
rally.kept = () => (rally.drive ? { objects: rally.data.placed ? rally.data.objects : null } : { ...rally.data.config, objects: rally.data.placed ? rally.data.objects : null });
rally.remember = (o, before, drive) => (terrain.undo[o.label] = terrain.undo[o.label] || []).push({ rally: before, drive });
// the stage's variants now (1 · Route, variants.commit): a removed one's undos go with it. They know it by its name
// only, which a new one may take: Ctrl+Z would put the old one's items on the new one's road.
rally.forget = function (o, names) {
  const stack = terrain.undo[o.label];
  if (stack) terrain.undo[o.label] = stack.filter((e) => !e.drive || names.includes(e.drive));
};
// the map shows it at once (fn changes a copy of the list), the draft gets it in its turn
rally.change = function (fn, what) {
  rally.settle();
  const o = state.stage;
  if (rally.busy) {
    setStatus(t("props.status.wait"));
    return rally.draw(); // a dragged one back where it was
  }
  const before = rally.kept();
  const drive = rally.drive;
  const objects = structuredClone(rally.data.objects);
  fn(objects);
  rally.data = { ...rally.data, objects, placed: true, notes: [] };
  rally.remember(o, before, drive);
  rally.show(o);
  rally.queue = rally.queue.then(async () => {
    try {
      await api("set_rally", o.label, { objects }, drive || null);
      terrain.markUnsaved(o);
      setStatus(t("props.status.changed", { stage: shown(o), what }));
    } catch (e) {
      reportError(e.message);
      rally.load(o);
    }
  });
};
// what the server works out: some kinds by the rules, the settings, an undo
// drive: the one whose own list is changed (Ctrl+Z: the one the change was on), the drive shown when not given
rally.ask = function (call, args, what, undo = true, drive = rally.drive) {
  rally.settle();
  const o = state.stage;
  rally.hl = null;
  rally.closeCard();
  rally.busy++;
  rally.render();
  rally.queue = rally.queue.then(async () => {
    const before = rally.label === o.label && rally.data && rally.drive === drive ? rally.kept() : null;
    try {
      const d = await api(call, o.label, ...args, drive || null);
      terrain.markUnsaved(o);
      if (undo && before) rally.remember(o, before, drive);
      if (rally.label === o.label && rally.drive === drive) rally.data = d;
      setStatus(t(undo ? "props.status.changed" : "props.status.changedNoUndo", { stage: shown(o), what }));
    } catch (e) {
      reportError(e.message);
      if (drive && rally.label === o.label && rally.drive === drive) rally.load(o); // gone: the full stage's (load)
    }
    rally.busy--;
    rally.show(o);
  });
  return rally.queue;
};
rally.set = (change, what) => rally.ask("set_rally", [change], what);
rally.place = (kinds, what, change = null) => rally.ask("place_rally", [kinds, change], what);
// back as it was, on the drive it was changed on: that drive is picked again (the list under the stage), its items
// coming back with the undo (not read again meanwhile)
rally.undo = async function (before, drive = "") {
  const o = state.stage;
  if ((drive || "") !== rally.drive) {
    terrain.cancelAdd(true);
    rally.closeCard();
    rally.hl = null;
    if (!variants.mine()) await variants.load(o); // (2 · Terrain does not read the list: the stage before's may be there)
    if (state.stage !== o) return;
    rally.quiet = true;
    variants.pick(drive || null);
    rally.quiet = false;
  }
  return rally.ask("set_rally", [before], t("props.did.undone"), false, drive || "");
};
rally.remove = function (i) {
  const all = rally.data.objects;
  const d = RALLY[all[i].group ? GROUP_KIND : all[i].kind];
  const gone = rally.members(i).map((k) => all[k]);
  rally.hl = null;
  rally.closeCard();
  rally.takeOut(gone, t("props.did.removed", { name: d.name }));
};
// the tapes in front of these spectators, as the rules put them (export/rally_view.py _public_tapes): within 4 m of
// one; not one with a no-public sign or a barrier at it, which closes a side road or a bend
const TAPE_NEAR = 4,
  TAPE_SIGN = 1.5; // m
rally.publicTapes = function (objects, people) {
  if (!people.length) return [];
  const [kx, ky] = [111320 * Math.cos((people[0].at[1] * Math.PI) / 180), 111320];
  const near = (pts, o, m) => pts.some((p) => Math.hypot((p[0] - o.at[0]) * kx, (p[1] - o.at[1]) * ky) < m);
  const signs = objects.filter((o) => o.kind === "no_public" || o.kind === "plastic_barrier");
  return objects.filter((o) => {
    if (o.kind !== "tape") return false;
    const mid = [0, 1].map((k) => o.line.reduce((a, p) => a + p[k], 0) / o.line.length);
    return people.some((p) => near([...o.line, mid], p, TAPE_NEAR)) && !signs.some((s) => near(o.line, s, TAPE_SIGN));
  });
};
// these off the map; with the last spectators behind a tape, the tape too
rally.takeOut = function (gone, what) {
  const all = rally.data.objects;
  const people = (list) => list.filter((o) => o.kind === "spectator");
  const left = people(all.filter((o) => !gone.includes(o)));
  const stay = new Set(rally.publicTapes(all, left));
  // a group's tape: with its own people, whoever else is near
  const theirs = all.filter((o) => o.line && o.group && !left.some((p) => p.group === o.group));
  const out = new Set([...gone, ...theirs, ...rally.publicTapes(all, people(gone)).filter((o) => !o.group && !stay.has(o))]);
  const keep = all.map((o) => !out.has(o));
  rally.change((a) => a.splice(0, a.length, ...a.filter((_, i) => keep[i])), what);
};

// --- the panel ---
rally.render = function () {
  const d = rally.data;
  const built = terrain.view && terrain.view.built;
  const on = rally.on();
  const variant = !!rally.drive;
  $("rally-on").disabled = !built || !d || !d.config || variant; // the stage's, not a drive's
  $("rally-on").checked = on;
  $("rally-controls").hidden = !on || !built;
  // the map's tools of the kinds every drive shares greyed while a variant is shown
  for (const b of terrain.addButtons()) b.classList.toggle("rally-shared", rally.has(b.dataset.add) && rally.shared(b.dataset.add));
  const meta = [];
  if (d && d.error) meta.push(el("div", { className: "warning small", textContent: d.error }));
  else if (built && rally.busy) meta.push(el("div", { className: "muted small", textContent: t("props.placing") }));
  else if (on && built) {
    const said = d.objects.length ? t("props.placed.some") : t(variant ? "props.placed.noneDrive" : "props.placed.none");
    meta.push(el("div", { className: "muted small", textContent: said }));
    if (d.waits) meta.push(el("div", { className: "warning small", textContent: t("props.waits") }));
    if (variant) meta.push(el("div", { className: "muted small", textContent: t("props.sharedOnFull") }));
    // all the kinds with a rule at once (a variant: its own); the course marking only by its own button, as not every
    // stage has it
    const kinds = Object.entries(d.groups).flatMap(([g, ks]) => (RALLY_BY_HAND.includes(g) || g === "course" || (variant && !d.drive_groups.includes(g)) ? [] : ks));
    const all = el("button", { textContent: t("props.all"), title: t("props.all.title"), disabled: rally.busy > 0 || d.waits });
    all.onclick = () => {
      if (d.objects.some((o) => kinds.includes(o.kind)) && !confirm(t("props.all.confirm"))) return;
      rally.place(kinds, t("props.did.all"));
    };
    meta.push(el("div", { className: "row tight" }, all));
    for (const n of d.notes || []) meta.push(el("div", { className: "warning small", textContent: n[0].toUpperCase() + n.slice(1) }));
  }
  $("rally-meta").replaceChildren(...meta);
  if (!on || !built) return;
  const count = {};
  for (const o of [...d.objects, ...(d.shared || [])]) count[o.kind] = (count[o.kind] || 0) + 1;
  $("rally-rows").replaceChildren(
    ...Object.entries(d.groups).map(([g, kinds]) => {
      const [name, what, icon] = [t(`props.group.${g}`), t(`props.group.${g}.title`), RALLY_GROUPS[g]];
      const n = kinds.reduce((a, k) => a + (count[k] || 0), 0);
      const shared = variant && !d.drive_groups.includes(g); // every drive's: seen here, changed on the full stage
      const pic = el("span", { className: "roadside-icon" });
      pic.innerHTML = toolIcon(icon);
      pic.onmouseenter = () => terrain.showRowCard(icon, pic);
      pic.onmouseleave = () => (terrain.rowCard.hidden = true);
      // a variant's chicanes: no rule, the full stage's copied to it (turned round for a reversed one)
      const copy = variant && g === "chicane";
      const place = el("button", {
        textContent: t(copy ? "props.row.copy" : "props.row.place"),
        title: copy ? t("props.row.copy.title") : t("props.row.place.title", { what }),
        hidden: (RALLY_BY_HAND.includes(g) && !copy) || shared,
        disabled: rally.busy > 0 || d.waits,
      });
      place.onclick = () => {
        if (copy && n && !confirm(t("props.row.copy.confirm", { count: n }))) return;
        rally.place(kinds, copy ? t("props.did.copied") : t("props.did.byRules", { name: name.toLowerCase() }));
      };
      const clear = el("button", { textContent: t("props.row.clear"), title: t("props.row.clear.title", { name }), hidden: !n || shared });
      clear.onclick = () => {
        if (n > 5 && !confirm(t("props.row.clear.confirm", { count: n, name: name.toLowerCase() }))) return;
        rally.hl = null;
        rally.takeOut(d.objects.filter((x) => kinds.includes(x.kind)), t("props.did.cleared", { name }));
      };
      const each = kinds.filter((k) => count[k]).map((k) => `${RALLY[k].plural}: ${count[k]}`).join("\n");
      const row = el(
        "div",
        { className: "roadside-row" },
        pic,
        el("span", { className: "roadside-name", title: [what, each, shared ? t("props.sharedOnFull") : ""].filter(Boolean).join("\n") }, el("b", { textContent: name }), el("span", { className: "muted small", textContent: n ? `${n}` : RALLY_BY_HAND.includes(g) && !shared ? t("props.row.byHand") : t("props.none") })),
        el("span", { className: "roadside-acts" }, place, clear)
      );
      if (shared) row.classList.add("shared");
      return row;
    })
  );
  const r = $("rally-public");
  if (document.activeElement !== r) r.value = Math.min(d.config.max_spectators, +r.max);
  r.disabled = variant; // the stage's settings: with the full stage chosen
  $("rally-public-v").textContent = d.config.max_spectators || t("props.none");
  $("rally-shuffle").disabled = d.waits || !count.spectator || variant;
  $("rally-crowd").checked = d.config.living_crowd !== false;
  $("rally-crowd").disabled = variant;
  $("rally-marshals").checked = !!d.config.marshals;
  $("rally-marshals").disabled = variant;
};
// put in by the builder at the install, not in the Stage IR: a change shows in 8 · Install as to install again
$("rally-crowd").onchange = (e) =>
  rally.set({ living_crowd: e.target.checked }, t(e.target.checked ? "props.did.crowd" : "props.did.stillCrowd"));
$("rally-marshals").onchange = (e) =>
  rally.set({ marshals: e.target.checked }, t(e.target.checked ? "props.did.marshals" : "props.did.noMarshals"));
$("rally-on").onchange = (e) => rally.set({ enabled: e.target.checked }, t(e.target.checked ? "props.did.on" : "props.did.off"));
$("rally-public").oninput = (e) => ($("rally-public-v").textContent = +e.target.value || t("props.none"));
// the spectators' number and places: those on the map are placed again; none there, it is for the next By rules
rally.public = (change, what) =>
  !rally.data.waits && rally.data.objects.some((o) => o.kind === "spectator") ? rally.place(["spectator"], what, change) : rally.set(change, what);
$("rally-public").onchange = (e) => {
  e.target.blur();
  rally.public({ max_spectators: +e.target.value }, +e.target.value ? t("props.did.spectators", { count: +e.target.value }) : t("props.did.noSpectators"));
};
$("rally-shuffle").onclick = () => rally.public({ seed: (rally.data.config.seed + 1) % 1000000 }, t("props.did.shuffled"));

// --- the map ---
const metresPerPixel = () => (156543.034 * Math.cos((map.getCenter().lat * Math.PI) / 180)) / 2 ** map.getZoom();
const RALLY_FAR = 16; // below this zoom they are dots
const RALLY_REACH = 190; // m from the road: the build leaves out what is more than 200 m away
const RALLY_BADGE = 20; // px: a badge's size; one bigger than this on the map is drawn at its size instead
// a kind's picture for its badge: a board's without the board (view.js SIGN_ART), the others' as on the tools
// the number one reads, or the way an arrow points, shows as such (rally_kinds.js RALLY_WAYS)
const rallyGlyph = (kind, model) =>
  RALLY_CARS.includes(kind) || RALLY_CATEGORIES.scenery.kinds.includes(kind) || !model
    ? rallyPicture(kind)
    : RALLY_WAYS[model]
      ? `<svg viewBox="0 0 20 20" fill="currentColor">${RALLY_WAYS[model]}</svg>`
      : `<svg viewBox="0 0 20 20"><text x="10" y="${model.length > 2 ? 14 : 15.5}" text-anchor="middle" font-size="${model.length > 2 ? 11.5 : 15}" font-weight="800" fill="currentColor">${model}</text></svg>`;
const rallyPicture = (kind) =>
  SIGN_ART[kind]
    ? `<svg viewBox="2 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${SIGN_ART[kind]}</svg>`
    : `<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${ICONS[kind]}</svg>`;
rally.last = {}; // kind -> {model, color} chosen last on a card
rally.modelName = (model) => {
  if (/^\d/.test(model)) return model; // a board's number is its name
  const key = `props.model.${model}`;
  const label = t(key);
  return label && label !== key ? label : model; // untranslated game assets keep their exact mesh name
};
// an object's size, shape and colour from above: its model's and its paint's where its kind has several
rally.looks = function (o) {
  const d = RALLY[o.kind];
  const models = rally.data && rally.data.models && rally.data.models[o.kind];
  if (!models) return d;
  const model = o.model || (o.kind === "ambulance" ? rally.data.livery.model : Object.keys(models)[0]);
  const paint = o.color || models[model][0]; // none: an ambulance's livery is all there is
  return {
    ...d,
    ...(RALLY_MODELS[`${o.kind}:${model}`] || RALLY_MODELS[model]),
    ...(o.kind === "house" && rally.data.house_sizes?.[model] ? { size: rally.data.house_sizes[model] } : {}),
    model,
    paint,
    color: RALLY_PAINT[paint] || d.color,
  };
};
// far away: a dot in its category's colour (rally_kinds.js RALLY_CATEGORIES); nearer: a badge of that colour with
// its picture, its nose where it looks; where it is bigger than the badge: seen from above at its size, edged in that
// colour, a vehicle in its shape
rally.icon = function (o, picked) {
  const d = RALLY[o.kind];
  const cat = RALLY_CATEGORIES[rallyCategory(o.kind)] || { color: d.color, ink: "#fff" };
  const sel = picked ? " sel" : "";
  const nose = ["cone", "hay_bale", "hay_bale_standing", "straw_bale", "straw_bale_standing", "corner_cut", "canopy_tent", "boulder", "fallen_branch"].includes(o.kind) ? "" : "<i></i>";
  const turn = `rotate(${o.heading || 0}deg)`;
  if (map.getZoom() < RALLY_FAR) return L.divIcon({ className: `rally-mk rk-dot${sel}`, iconSize: [20, 20], html: `<b style="background:${cat.color}"></b>` });
  const px = 1 / metresPerPixel();
  const look = rally.looks(o);
  const [w, l] = look.size.map((m) => m * px);
  if (Math.max(w, l) < RALLY_BADGE)
    return L.divIcon({
      className: `rally-mk rk-badge${sel}`,
      iconSize: [20, 20],
      html: `<s style="transform:${turn}">${nose}</s><b style="background:${cat.color};color:${cat.ink}">${rallyGlyph(o.kind, look.model)}</b>`,
    });
  const shape = look.top && `<svg viewBox="0 0 24 60" preserveAspectRatio="none" style="color:${look.color};stroke:${cat.color}">${RALLY_TOP[look.top]}</svg>`;
  const arrow = d.other ? `<u>${o.kind.endsWith("left") ? "◄" : "►"}</u>` : "";
  return L.divIcon({
    className: `rally-mk rk-foot${shape ? " rk-top" : ""}${RALLY_ROUND.includes(o.kind) ? " round" : ""}${sel}`,
    iconSize: [20, 20],
    html: `<b style="transform:translate(-50%,-50%) ${turn};width:${Math.max(w, 3).toFixed(1)}px;height:${Math.max(l, 3).toFixed(1)}px;${shape ? "" : `background:${d.color};`}border-color:${cat.color}">${shape || ""}${nose}</b>${arrow}`,
  });
};
rally.draw = function () {
  rally.layer.clearLayers();
  rally.marks = {};
  rally.handle = null;
  if (!rally.on() || !rally.here() || rally.label !== (state.stage || {}).label || !boxOn("rally")) {
    if (planting.hl === null && !rally.toolHasCard()) rally.box.hidden = true; // its card goes with them
    return; // hidden: the legend's box
  }
  rally.layer.addTo(terrain.layer);
  const box = map.getBounds().pad(0.3); // what the map shows: a long stage has hundreds
  rally.drawn = box;
  // with a variant shown: what every drive shares, seen and left as it is (changed with the full stage picked), faded
  // outside its road (terrain.draw fades the road); the full stage's and the other variants' own, faded (#530)
  const seen = (o, opacity) => {
    if (o.line) {
      const pts = o.line.map((p) => [p[1], p[0]]);
      if (pts.some((p) => box.contains(p))) for (const l of rally.lineLook(o, pts, { opacity, interactive: false })) l.addTo(rally.layer);
    } else if (box.contains([o.at[1], o.at[0]])) {
      L.marker([o.at[1], o.at[0]], { icon: rally.icon(o, false), opacity, interactive: false, keyboard: false }).addTo(rally.layer);
    }
  };
  if (rally.drive) {
    for (const o of rally.data.others || []) seen(o, 0.3);
    const there = (o) => (o.line ? o.line.some((p) => box.contains([p[1], p[0]])) : box.contains([o.at[1], o.at[0]]));
    for (const o of rally.data.shared || []) if (there(o)) seen(o, rally.onRoad(o) ? 0.85 : 0.3);
  }
  const picked = rally.hl === null ? [] : rally.members(rally.hl); // a group is picked together
  rally.picked = (i) => picked.includes(i);
  rally.data.objects.forEach((o, i) => {
    if (o.line) {
      if (o.line.some((p) => box.contains([p[1], p[0]]))) rally.drawLine(o, i);
    } else if (box.contains([o.at[1], o.at[0]])) rally.drawPoint(o, i);
  });
  if (rally.hl !== null && (rally.data.objects[rally.hl] || {}).group) rally.drawGroupHandle();
};
rally.drawPoint = function (o, i) {
  const d = RALLY[o.kind];
  const mk = L.marker([o.at[1], o.at[0]], { draggable: true, icon: rally.icon(o, rally.picked(i)), zIndexOffset: rally.picked(i) ? 800 : 0, keyboard: false })
    .bindTooltip(`${o.group ? RALLY[GROUP_KIND].name : d.name}${o.model ? ` · ${rally.modelName(o.model)}` : ""}<br><span class="muted">${t(d.other ? "props.map.pointArrows" : "props.map.point")}</span>`, { sticky: true })
    .addTo(rally.layer);
  mk.on("dragstart", () => rally.handle && rally.layer.removeLayer(rally.handle));
  rally.marks[i] = [mk];
  // one of a group takes the others along
  const along = () => {
    const p = mk.getLatLng();
    const members = rally.members(i);
    return [members, rally.movedGroup(members.map((k) => rally.data.objects[k]), p.lng - o.at[0], p.lat - o.at[1])];
  };
  if (o.group) mk.on("drag", () => rally.groupShown(...along(), i));
  mk.on("dragend", () => {
    if (o.group) return rally.changeGroup(...along(), "props.did.moved");
    const p = mk.getLatLng();
    rally.change((a) => (a[i].at = [p.lng, p.lat]), t("props.did.moved", { name: d.name }));
  });
  mk.on("click", (e) => {
    if (terrain.adding || planting.adding || (rally.adding && rally.adding.pts)) return;
    rally.cancelAdd(true); // a click on one picks it with a tool on too: the one just put there, say
    L.DomEvent.stop(e);
    rally.pick(i);
  });
  mk.on("contextmenu", (e) => {
    L.DomEvent.preventDefault(e.originalEvent);
    rally.remove(i);
  });
  if (rally.hl === i && !o.group) rally.drawHandle(o, i, mk);
};
const rallyDot = (at, cls, title) =>
  L.marker(at, { draggable: true, zIndexOffset: 900, title, icon: L.divIcon({ className: `rally-turn ${cls}`, html: "<span></span>", iconSize: [14, 14] }) });
// the handle that turns the one picked, in front of it
rally.drawHandle = function (o, i, mk) {
  const at = map.latLngToLayerPoint([o.at[1], o.at[0]]);
  const h0 = ((o.heading || 0) * Math.PI) / 180;
  const reach = 26 + RALLY[o.kind].size[1] / 2 / metresPerPixel();
  const tip = map.layerPointToLatLng(at.add([Math.sin(h0) * reach, -Math.cos(h0) * reach]));
  const stem = L.polyline([[o.at[1], o.at[0]], tip], { color: "#ffd400", weight: 2, interactive: false });
  const knob = rallyDot(tip, "", t("props.map.turn"));
  const heading = () => {
    const b = map.latLngToLayerPoint(knob.getLatLng());
    return (Math.round((Math.atan2(b.x - at.x, at.y - b.y) * 180) / Math.PI) + 360) % 360;
  };
  knob.on("drag", () => {
    stem.setLatLngs([[o.at[1], o.at[0]], knob.getLatLng()]);
    rally.turnShown(mk, heading());
  });
  knob.on("dragend", () => {
    const h = heading();
    rally.change((a) => (a[i].heading = h), t("props.did.turned", { name: RALLY[o.kind].name }));
    rally.card(i);
  });
  rally.handle = L.layerGroup([stem, knob]).addTo(rally.layer);
};
rally.metres = (pts) => pts.slice(1).reduce((a, p, i) => a + map.distance(pts[i], p), 0);
// a line as it looks on the map, without what takes the mouse: the tape in its colours (a plain one edged in
// white), the crowd barriers as those beside the road, ticked where they meet (boxes.js too)
rally.lineLook = ({ kind, color }, pts, opts = {}) => {
  const o = { interactive: false, lineCap: "butt", ...opts };
  return kind === "tape"
    ? [L.polyline(pts, { ...o, color: "#fff", weight: 5 }), L.polyline(pts, { ...o, color: TAPE_COLORS[color || ""], ...(color ? { weight: 3 } : { weight: 5, dashArray: "7 7" }) })]
    : [L.polyline(pts, { ...o, color: RALLY[kind].casing, weight: 6 }), L.polyline(pts, { ...o, color: RALLY[kind].color, weight: 3, dashArray: "9 2" })];
};
rally.drawLine = function (o, i) {
  const { name } = RALLY[o.group ? GROUP_KIND : o.kind];
  const picked = rally.picked(i);
  const pts = o.line.map((p) => [p[1], p[0]]);
  const shows = rally.lineLook(o, pts);
  if (picked) shows.unshift(L.polyline(pts, { color: "#ffd400", weight: 14, opacity: 0.6, interactive: false }));
  for (const l of shows) l.addTo(rally.layer);
  const pl = L.polyline(pts, { color: "#000", weight: 16, opacity: 0 }) // not seen: what takes the mouse
    .bindTooltip(`${name} · ${Math.round(rally.metres(pts))} m<br><span class="muted">${t(o.group ? "props.map.group" : "props.map.line")}</span>`, { sticky: true })
    .addTo(rally.layer);
  rally.marks[i] = [...shows, pl];
  pl.on("click", (e) => {
    if (rally.adding || terrain.adding || planting.adding) return;
    L.DomEvent.stop(e);
    rally.pick(i);
  });
  pl.on("contextmenu", (e) => {
    L.DomEvent.preventDefault(e.originalEvent);
    rally.remove(i);
  });
  if (!picked || o.group) return; // a group's tape goes with its people
  pts.forEach((p, k) => {
    const mk = rallyDot(p, "", t(pts.length > 2 ? "props.map.linePoint" : "props.map.lineEnd")).addTo(rally.layer);
    mk.on("dragend", () => {
      const q = mk.getLatLng();
      rally.change((a) => (a[i].line[k] = [q.lng, q.lat]), t("props.did.moved", { name }));
    });
    mk.on("contextmenu", (e) => {
      L.DomEvent.preventDefault(e.originalEvent);
      if (pts.length > 2) rally.change((a) => a[i].line.splice(k, 1), t("props.did.linePointRemoved", { name }));
    });
    if (!k) return;
    const mid = rallyDot([(p[0] + pts[k - 1][0]) / 2, (p[1] + pts[k - 1][1]) / 2], "faint", t("props.map.lineBend")).addTo(rally.layer);
    mid.on("dragend", () => {
      const q = mid.getLatLng();
      rally.change((a) => a[i].line.splice(k, 0, [q.lng, q.lat]), t("props.did.lineBent", { name }));
    });
  });
};

// a marker shown turned before the change is made: a badge turns its nose, a footprint itself
rally.turnShown = function (mk, h) {
  const e = mk && mk.getElement();
  if (!e) return;
  const s = e.querySelector("s");
  if (s) s.style.transform = `rotate(${h}deg)`;
  else e.querySelector("b").style.transform = `translate(-50%,-50%) rotate(${h}deg)`;
};
// the one picked: its card, with its arrows, the way it looks, one more like it. On the map's right under + / −, the
// same place for each, never over the one picked or its handle; × or Esc closes it, and a click beside everything
const RallyCard = L.Control.extend({
  options: { position: "topright" },
  onAdd() {
    rally.box = el("div", { className: "rally-card", hidden: true });
    L.DomEvent.disableClickPropagation(rally.box);
    // a button its own click redraws is gone when Leaflet looks where the click was: the tool would put one there
    rally.box.addEventListener("click", (e) => e.stopPropagation());
    L.DomEvent.disableScrollPropagation(rally.box);
    return rally.box;
  },
});
new RallyCard().addTo(map);
rally.closeCard = function () {
  if (!rally.toolHasCard()) rally.box.hidden = true; // a tool's stays with it (an undo)
  rally.unpick();
  planting.unpick(); // a tree's card is in the same box
};
rally.pick = function (i) {
  rally.settle();
  rally.hl = i;
  rally.draw();
  rally.card(i);
};
// the tool that puts one at a click (not a line's), while it is on: its rally.adding
rally.placing = () => (rally.adding && !rally.adding.pts ? rally.adding : null);
rally.toolHasCard = () => !!(rally.placing() || planting.adding);
// a card in the box: its × ends the tool it is of, or closes the one picked's
rally.showCard = function (name, color, rows) {
  const close = el("button", { className: "close", textContent: "×", title: t("props.card.close") });
  close.onclick = () => (rally.toolHasCard() ? terrain.cancelAdd() : rally.closeCard());
  rally.box.replaceChildren(el("div", { className: "rally-card-head" }, el("i", { style: `background:${color}` }), el("b", { textContent: name }), close), ...rows);
  rally.box.hidden = false;
};
const cardColor = (kind) => (RALLY_CATEGORIES[rallyCategory(kind)] || RALLY[kind]).color;
// a card's models and colours, the one on marked; set: what a click on another does
rally.modelGrid = function (names, on, set) {
  const grid = el("div", { className: "rally-models", style: `grid-template-columns:repeat(${names.length % 3 ? Math.min(names.length, 4) : 3},1fr)` });
  for (const model of names) {
    const b = el("button", { textContent: rally.modelName(model), className: model === on ? "on" : "" });
    b.onclick = () => set(model);
    grid.append(b);
  }
  return grid;
};
rally.paintRow = function (paints, on, set) {
  const row = el("div", { className: "row tight" }, t("props.card.color"), " ");
  for (const color of paints) {
    const name = t(`props.card.color.${color}`);
    const b = el("button", { className: `paint${color === on ? " on" : ""}`, title: name, ariaLabel: name, style: `background:${RALLY_PAINT[color]}` });
    b.onclick = () => set(color);
    row.append(b);
  }
  return row;
};
rally.card = function (i) {
  terrain.gap.close(); // one card at a time
  planting.unpick();
  const o = rally.data.objects[i];
  if (o.group) return rally.groupCard(i);
  const d = RALLY[o.kind];
  const turn = (h, what) => {
    rally.change((a) => (a[i].heading = h), what);
    rally.card(i);
  };
  const rows = [];
  if (o.line) {
    setStatus(t("props.status.linePicked", { name: d.name }));
    if (o.kind === "tape") {
      const colours = el("div", { className: "row tight" }, t("props.card.color"), " ");
      for (const c of Object.keys(TAPE_COLORS)) {
        const b = el("button", { textContent: t(`props.card.color.${c || "red_white"}`), disabled: c === (o.color || "") });
        b.onclick = () => {
          rally.change((a) => (c ? (a[i].color = c) : delete a[i].color), t("props.did.coloured", { name: d.name }));
          rally.card(i);
        };
        colours.append(b);
      }
      rows.push(colours);
    }
  } else {
    const deg = el("input", { type: "number", min: 0, max: 359, step: 5, value: Math.round(o.heading || 0), title: t("props.card.heading.title") });
    deg.onchange = () => turn(((+deg.value % 360) + 360) % 360, t("props.did.turned", { name: d.name }));
    const cars = el("button", { textContent: t("props.card.faceStage"), title: t("props.card.faceStage.title") });
    cars.onclick = () => turn(rally.facing("", L.latLng(o.at[1], o.at[0])), t("props.did.facing", { name: d.name }));
    rows.push(el("div", { className: "row tight" }, t("props.card.looks"), " ", deg, "° ", cars));
  }
  const look = rally.looks(o);
  if (look.model) {
    const models = rally.data.models[o.kind];
    const change = (what, did) => {
      rally.last[o.kind] = what;
      rally.change((a) => Object.assign(a[i], what), t(did, { name: d.name }));
      rally.card(i);
    };
    const names = Object.keys(models);
    if (models[look.model].length > 1) rows.unshift(rally.paintRow(models[look.model], look.paint, (color) => change({ model: look.model, color }, "props.did.coloured")));
    if (o.kind === "ambulance") {
      const own = rally.data.livery.own ? rally.data.livery.model : null; // the stage's country's
      const pick = el("select");
      for (const model of names) {
        const name = rally.modelName(model);
        pick.append(el("option", { value: model, textContent: model === own ? t("props.card.livery.own", { name }) : name }));
      }
      pick.value = look.model;
      pick.onchange = () => {
        // the country's own livery is the one without a model in the stage file
        change({ model: pick.value === own ? undefined : pick.value }, "props.did.model");
        rally.box.querySelector("select").focus(); // the card is drawn again: the arrow keys go on
      };
      rows.unshift(el("label", { className: "row tight" }, t("props.card.livery"), " ", pick));
      if (!own) rows.splice(1, 0, el("div", { className: "muted small", textContent: t("props.card.livery.none") }));
    } else if (o.kind === "house" || o.kind === "arch") {
      const pick = el("select");
      if (o.kind === "house") {
        const regions = [
          { label: "Sweden", prefixes: ["SweVar"] },
          { label: "France / Alsace", prefixes: ["FraSav"] },
          { label: "Greece", prefixes: ["GreLou", "GreTar"] },
          { label: "Monte Carlo", prefixes: ["MonBol", "MonCol", "MonSis"] },
          { label: "Italy / Livigno", prefixes: ["ItaLiv"] },
          { label: "Wales", prefixes: ["WalCom"] },
        ];
        const used = new Set();
        for (const region of regions) {
          const found = names.filter((name) => region.prefixes.some((prefix) => name.startsWith(prefix)));
          if (!found.length) continue;
          const group = el("optgroup", { label: region.label });
          for (const model of found) {
            used.add(model);
            group.append(el("option", { value: model, textContent: rally.modelName(model) }));
          }
          pick.append(group);
        }
        const legacy = names.filter((name) => !used.has(name));
        if (legacy.length) {
          const group = el("optgroup", { label: "Existing presets" });
          for (const model of legacy) group.append(el("option", { value: model, textContent: rally.modelName(model) }));
          pick.append(group);
        }
      } else {
        for (const model of names) pick.append(el("option", { value: model, textContent: rally.modelName(model) }));
      }
      pick.value = look.model;
      pick.onchange = () => {
        change({ model: pick.value }, "props.did.model");
        rally.box.querySelector("select").focus();
      };
      rows.unshift(el("label", { className: "row tight" }, t("props.card.model"), " ", pick));
    } else if (names.length > 1) {
      const kinds = el("div", { className: "rally-models", style: `grid-template-columns:repeat(${names.length % 3 ? Math.min(names.length, 4) : 3},1fr)` });
      for (const model of names) {
        const b = el("button", { textContent: rally.modelName(model), className: model === look.model ? "on" : "" });
        // another model keeps the colour where it has it
        b.onclick = () => change({ model, color: models[model].includes(look.paint) ? look.paint : models[model][0] }, "props.did.model");
        kinds.append(b);
      }
      rows.unshift(kinds);
    }
  }
  if (d.upright) {
    // a bale lying on its side or standing on end: the same bale, the other kind
    const lies = !o.kind.endsWith("_standing");
    const ways = el("div", { className: "row tight" }, t("props.card.bale"), " ");
    for (const [key, kind] of [["lying", lies ? o.kind : d.upright], ["standing", lies ? d.upright : o.kind]]) {
      const b = el("button", { textContent: t(`props.card.${key}`), disabled: kind === o.kind, title: t(`props.card.${key}.title`) });
      b.onclick = () => {
        rally.change((a) => (a[i].kind = kind), RALLY[kind].name);
        rally.card(i);
      };
      ways.append(b);
    }
    rows.unshift(ways);
  }
  if (d.other) {
    const arrows = el("div", { className: "row tight" }, t("props.card.arrows"), " ");
    for (const side of ["left", "right"]) {
      const kind = o.kind.replace(/left|right/, side);
      const b = el("button", { textContent: t(`props.card.${side}`), disabled: kind === o.kind, title: t(`props.card.${side}.title`) });
      b.onclick = () => {
        rally.change((a) => (a[i].kind = kind), RALLY[kind].name);
        rally.card(i);
      };
      arrows.append(b);
    }
    rows.unshift(arrows);
  }
  const more = el("button", { textContent: t("props.card.more"), title: t("props.card.more.title") });
  more.onclick = () => rally.oneMore(i);
  const del = el("button", { textContent: t("props.card.remove") });
  del.onclick = () => rally.remove(i);
  rows.push(el("div", { className: "row tight" }, more, del));
  rally.showCard(d.name, cardColor(o.kind), rows);
};
rally.unpick = function () {
  if (rally.hl === null) return;
  rally.settle();
  rally.hl = null;
  if (rally.here()) rally.draw();
};
map.on("click", () => !rally.adding && !planting.adding && rally.closeCard()); // beside everything: nothing picked
map.on("zoomend", () => rally.here() && rally.draw());
map.on("moveend", () => rally.here() && rally.drawn && !rally.drawn.contains(map.getBounds()) && rally.draw());

// whether an item stands by the road of the variant shown (the full stage: every one does): its place, a line's middle
rally.onRoad = function (o) {
  const L_ = terrain.view && terrain.view.built && terrain.view.line;
  if (!L_ || !rally.driveShown()) return true;
  const [lon, lat] = o.line ? o.line[o.line.length >> 1] : o.at;
  return variants.insideAt(L_, lon, lat);
};

// the way one looks when put at a place: signs and the chicane at the cars, vehicles along the road, people at the
// road, a no-public sign away from it. There: the road at that place, where it is known already
rally.facing = function (kind, at, there = terrain.at(at)) {
  const { i, side } = there;
  const L_ = terrain.view.line;
  const a = Math.max(i - 1, 0),
    b = Math.min(i + 1, L_.m.length - 1);
  let go = (Math.atan2((L_.lon[b] - L_.lon[a]) * Math.cos((at.lat * Math.PI) / 180), L_.lat[b] - L_.lat[a]) * 180) / Math.PI;
  const back = !!(rally.driveShown() || {}).reverse; // a variant driven the other way: its drivers come from the end
  if (back) go += 180;
  const out = go + ((side === "left") !== back ? -90 : 90); // away from the road, either way
  const h = RALLY_CARS.includes(kind) ? go : kind === "spectator" || kind === "house" ? out + 180 : kind === "no_public" ? out : go + 180;
  return (Math.round(h) + 720) % 360;
};

// --- adding: the kind stays picked, each click one more; Esc ends ---
// like: one whose model and colour each has; without, a vehicle's are picked by chance (they stay as put: its card)
rally.startAdd = function (kind, heading = null, { model, color } = {}) {
  if (!rally.data || !rally.data.config || !terrain.view || !terrain.view.built) return setStatus(t("props.status.fetchFirst"));
  if (!rally.on()) return setStatus(t("props.status.turnOn"));
  if (rally.shared(kind)) return setStatus(t("props.status.sharedOnFull", { name: RALLY[kind].plural }));
  if (rally.adding && rally.adding.kind === kind && rally.adding.model === model && heading === null) return terrain.cancelAdd();
  terrain.cancelAdd(true);
  terrain.gap.close();
  rally.closeCard();
  rally.adding = RALLY_LINES.includes(kind) ? { kind, color, pts: [], rubber: null } : { kind, heading, model, color };
  terrain.addButtons().forEach((b) => b.classList.toggle("active", b.dataset.add === kind));
  map.getContainer().style.cursor = "crosshair";
  map.on("click", rally.addClick);
  map.on("mousemove", rally.addMove);
  setStatus(rally.adding.pts ? t("props.status.addLine", { name: RALLY[kind].name }) : t("props.status.add", { name: RALLY[kind].name }));
};
rally.addClick = function (e) {
  const a = rally.adding;
  if (!a) return;
  const at = [e.latlng.lng, e.latlng.lat];
  const L_ = terrain.view.line;
  const { i } = terrain.at(e.latlng);
  if (map.distance(e.latlng, [L_.lat[i], L_.lon[i]]) > 190) return setStatus(t("props.status.tooFar"));
  if (a.kind === GROUP_KIND) return rally.addGroup(e.latlng);
  if (!a.pts) {
    const o = { kind: a.kind, at, heading: a.heading === null ? rally.facing(a.kind, e.latlng) : a.heading };
    const models = rally.data.models && rally.data.models[a.kind];
    if (a.kind === "arch") o.at = [L_.lon[i], L_.lat[i]]; // across the middle of the road, as it is built
    if (a.kind === "ambulance") {
      if (a.model) o.model = a.model; // else the stage's country's
    } else if (models) {
      const any = (list) => list[Math.floor(Math.random() * list.length)];
      // a vehicle by chance; the others as the last one was made
      const like = a.model ? a : RALLY_CARS.includes(a.kind) ? {} : rally.last[a.kind] || { model: Object.keys(models)[0] };
      o.model = like.model || any(Object.keys(models));
      o.color = like.color || (like.model ? models[o.model][0] : any(models[o.model]));
    }
    return rally.change((list) => list.push(o), t("props.did.added", { name: RALLY[a.kind].name }));
  }
  const last = a.pts[a.pts.length - 1];
  if (last && map.latLngToContainerPoint([last[1], last[0]]).distanceTo(map.latLngToContainerPoint(e.latlng)) < 10) return rally.finishLine();
  a.pts.push(at);
  rally.addMove(e);
  setStatus(a.pts.length < 2 ? t("props.status.lineNext", { name: RALLY[a.kind].name }) : t("props.status.lineLength", { name: RALLY[a.kind].name, metres: Math.round(rally.metres(a.pts.map((p) => [p[1], p[0]]))) }));
};
rally.addMove = function (e) {
  const a = rally.adding;
  if (!a) return;
  if (!a.pts) {
    // none over the map's buttons and cards, nor over an item: a click there picks that one
    if (e.originalEvent.target.closest(".leaflet-control, .rally-mk")) return rally.ghostOff();
    a.at = e.latlng;
    return rally.ghostDraw();
  }
  if (!a.pts.length) return;
  const pts = [...a.pts.map((p) => [p[1], p[0]]), e.latlng];
  if (!a.rubber) a.rubber = L.polyline(pts, { color: a.kind === "tape" ? TAPE_COLORS[a.color || ""] : RALLY[a.kind].casing, weight: 4, dashArray: "7 7", interactive: false }).addTo(map);
  else a.rubber.setLatLngs(pts);
};
rally.finishLine = function () {
  const a = rally.adding;
  if (!a || !a.pts || a.pts.length < 2) return;
  if (a.rubber) map.removeLayer(a.rubber);
  const line = a.pts;
  Object.assign(a, { pts: [], rubber: null });
  rally.change((list) => list.push({ kind: a.kind, line, ...(a.color ? { color: a.color } : {}) }), t("props.did.lineAdded", { name: RALLY[a.kind].name }));
};
rally.cancelAdd = function (quiet) {
  const a = rally.adding;
  if (!a) return;
  if (a.rubber) map.removeLayer(a.rubber);
  rally.adding = null;
  if (!a.pts) {
    rally.ghost.clearLayers().remove();
    map.off("mouseout", rally.ghostOff);
    map.off("zoomend", rally.ghostDraw);
    rally.box.hidden = true; // the tool's card
  }
  map.off("click", rally.addClick);
  map.off("mousemove", rally.addMove);
  map.getContainer().style.cursor = "";
  terrain.addButtons().forEach((b) => b.classList.remove("active"));
  if (!quiet) setStatus(t("props.status.done", { name: RALLY[a.kind].name }));
};
// a kind's models and their colours, to choose from or by chance; an ambulance's is its country's
rally.choices = (kind) => kind !== "ambulance" && rally.data.models && rally.data.models[kind];
// the look of the next one, as the ghost shows it and the click puts it: the tool's, by chance what it has none of;
// a group's people stand another way each time
rally.nextLook = function () {
  const a = rally.adding;
  const models = rally.choices(a.kind);
  const any = (list) => list[Math.floor(Math.random() * list.length)];
  a.next = a.model ? { model: a.model } : {};
  if (a.kind === GROUP_KIND) a.seed = rally.newSeed();
  if (models) {
    const model = a.model || any(Object.keys(models));
    a.next = { model, color: a.color || any(models[model]) };
  }
};
// what a click there puts: one object, or a group's; there: terrain.at of it
rally.nextAt = function (latlng, there) {
  const a = rally.adding;
  const at = [latlng.lng, latlng.lat];
  const group = a.kind === GROUP_KIND;
  const heading = groupTurn(rally.facing(group ? "spectator" : a.kind, latlng, there) + a.turn);
  if (!group) return [{ kind: a.kind, at, heading, ...a.next }];
  const number = 1 + rally.data.objects.reduce((m, o) => Math.max(m, o.group || 0), 0);
  return rally.makeGroup(at, heading, rally.groupSize, number, a.seed);
};
rally.ghostOff = function () {
  if (rally.adding) rally.adding.at = null;
  rally.ghost.clearLayers();
};
const turnText = (turn) => `${turn > 180 ? Math.round((turn - 360) * 10) / 10 : turn}°`; // -15 for 345
let ghostAsked = false; // once a frame: the mouse sends more
rally.ghostDraw = function () {
  if (ghostAsked) return;
  ghostAsked = true;
  requestAnimationFrame(() => {
    ghostAsked = false;
    const a = rally.placing();
    rally.ghost.clearLayers();
    if (!a || !a.at || !rally.here()) return;
    const there = terrain.at(a.at);
    if (there.away > RALLY_REACH) return; // a click puts none there
    const look = { interactive: false, keyboard: false, opacity: 0.7, zIndexOffset: 1000 };
    for (const o of rally.nextAt(a.at, there)) {
      if (o.line) for (const l of rally.lineLook(o, o.line.map((p) => [p[1], p[0]]), { opacity: 0.7 })) l.addTo(rally.ghost);
      else L.marker([o.at[1], o.at[0]], { ...look, icon: rally.icon(o, false) }).addTo(rally.ghost);
    }
    if (a.turn) L.marker(a.at, { ...look, opacity: 1, zIndexOffset: 2000, icon: L.divIcon({ className: "rally-ghost-turn", iconSize: [0, 0], html: `<span>${turnText(a.turn)}</span>` }) }).addTo(rally.ghost);
  });
};
// the next ones turned, by the keys, the wheel or the tool's card
rally.turnNext = function (by) {
  const a = rally.adding;
  a.turn = by === null ? 0 : groupTurn(a.turn + by);
  rally.toolCard();
  rally.ghostDraw();
};
// the tool's card: what the next ones are, and how far they are turned from the way they look by themselves
rally.toolCard = function () {
  const a = rally.adding;
  const rows = [];
  const again = () => {
    rally.nextLook();
    rally.toolCard();
    rally.ghostDraw();
  };
  const models = rally.choices(a.kind);
  if (a.kind === GROUP_KIND) rows.push(rally.countRow(rally.groupSize, again));
  else if (models) {
    const car = RALLY_CARS.includes(a.kind); // its model and colour can be left to chance
    const set = (model, color) => {
      Object.assign(a, { model, color });
      if (!car) rally.last[a.kind] = { model, color };
      again();
    };
    const any = (on, model) => {
      const b = el("button", { textContent: t("props.card.any"), title: t("props.card.any.title"), className: on ? "on" : "" });
      b.onclick = () => set(model, undefined);
      return b;
    };
    const names = Object.keys(models);
    if (names.length > 1) {
      // another model keeps the colour where it has it
      const grid = rally.modelGrid(names, a.model, (m) => set(m, models[m].includes(a.color) ? a.color : car ? undefined : models[m][0]));
      if (car) grid.prepend(any(!a.model, undefined));
      rows.push(grid);
    }
    const of = a.model || (names.length === 1 && names[0]);
    if (of && models[of].length > 1) {
      const colours = rally.paintRow(models[of], a.color, (color) => set(of, color));
      if (car) colours.append(any(!a.color, a.model));
      rows.push(colours);
    }
  }
  const turn = el("div", { className: "row tight rally-turns", title: t("props.card.turn.title") }, t("props.card.turn"), " ", el("output", { textContent: turnText(a.turn) }));
  for (const by of [-WHEEL_TURN, WHEEL_TURN]) {
    const b = el("button", { textContent: `${by < 0 ? "−" : "+"}${WHEEL_TURN}°` });
    b.onclick = () => rally.turnNext(by);
    turn.append(b);
  }
  const none = el("button", { textContent: t("props.card.turn.reset"), title: t("props.card.turn.reset.title"), disabled: !a.turn });
  none.onclick = () => rally.turnNext(null);
  turn.append(none);
  rows.push(turn);
  rally.showCard(RALLY[a.kind].name, cardColor(a.kind), rows);
};
// one more like this one (a group: as many people), turned from the road as it is
rally.oneMore = function (i) {
  rally.settle();
  const o = rally.data.objects[i];
  if (o.line && !o.group) return rally.startAdd(o.kind, { color: o.color });
  const kind = o.group ? GROUP_KIND : o.kind;
  const frame = o.group ? rally.groupFrame(rally.members(i).map((k) => rally.data.objects[k])) : { at: o.at, heading: o.heading || 0 };
  if (o.group) rally.groupSize = groupCount(frame.n);
  const look = rally.looks(o);
  const own = rally.facing(o.group ? "spectator" : kind, L.latLng(frame.at[1], frame.at[0]));
  rally.startAdd(kind, { turn: groupTurn(frame.heading - own), model: kind === "ambulance" ? o.model : look.model, color: look.paint });
};
// Ctrl+D: another like the one picked (a tree: its kind planted). Not the last tool again: its button keeps the kind
// last picked, one click
rally.duplicate = function () {
  if (!rally.here() || rally.adding || planting.adding || terrain.adding || measure.on || state.lineEdit || isOn(() => edgeEdit.on)) return;
  if (rally.hl !== null) return rally.oneMore(rally.hl);
  if (planting.hl !== null) return terrain.startAdd(`tree_${planting.trees[planting.hl].kind}`);
  setStatus(t("props.status.noPicked"));
};
// Shift and the wheel: what the tool puts next, or the one picked, 15° a step, with Ctrl too 5° (Q and E 1°, with Shift 15°: no wheel needed). Not Ctrl
// alone: a touchpad's pinch comes as Ctrl and the wheel, and zooms. Chromium sends Shift's as a sideways one; a trackpad
// sends many small ones, which add up to a step
const WHEEL_TURN = 15; // degrees
const WHEEL_FINE = 5; // degrees, with Ctrl
const WHEEL_STEP = 50; // px
let wheeled = { sum: 0, at: 0 };
map.getContainer().addEventListener(
  "wheel",
  (e) => {
    if (!e.shiftKey || e.altKey || e.metaKey || state.stepNo !== STEP.props || !rally.here()) return;
    if (e.target.closest(".leaflet-control")) return;
    const next = rally.placing();
    if (!next && rally.hl === null) return;
    e.preventDefault();
    e.stopImmediatePropagation(); // no zoom
    const by = (e.deltaY || e.deltaX) * (e.deltaMode ? 33 : 1);
    if (e.timeStamp - wheeled.at > 300 || by * wheeled.sum < 0) wheeled.sum = 0;
    wheeled = { sum: wheeled.sum + by, at: e.timeStamp };
    if (Math.abs(wheeled.sum) < WHEEL_STEP) return;
    const turn = (e.ctrlKey ? WHEEL_FINE : WHEEL_TURN) * Math.sign(wheeled.sum);
    wheeled.sum = 0;
    if (next) rally.turnNext(turn);
    else rally.nudge(turn);
  },
  { capture: true, passive: false } // before Leaflet's zoom
);
addEventListener("keydown", (e) => {
  if (state.stepNo !== STEP.props) return;
  const field = e.target.closest && e.target.closest("input, textarea, select");
  // in the card's own fields Q, E, Ctrl+D and Esc work on (no letters go there)
  if (field && !(rally.box.contains(field) && ["KeyQ", "KeyE", "KeyD", "Escape"].includes(e.code))) return;
  if (e.key === "Enter" && rally.adding) rally.finishLine();
  if (e.key === "Delete" && rally.hl !== null) rally.remove(rally.hl);
  if (e.key === "Escape" && !rally.adding && !rally.box.hidden) rally.closeCard();
  if (e.code === "KeyD" && (e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey) {
    e.preventDefault(); // not the browser's bookmark, with the page in one
    if (!e.repeat) rally.duplicate();
    return;
  }
  if (e.ctrlKey || e.altKey || e.metaKey) return;
  const next = rally.placing();
  if ((e.code === "KeyQ" || e.code === "KeyE") && (next || rally.hl !== null)) {
    e.preventDefault();
    const by = (e.code === "KeyQ" ? -1 : 1) * (e.shiftKey ? WHEEL_TURN : 1);
    if (next) rally.turnNext(by);
    else rally.nudge(by);
  }
});
// Q and E turn the one picked 1° left and right (with Shift 15°; held, on), Shift and the wheel 15°, with Ctrl 5°: shown at once, made
// one change (one undo) once they rest, or before anything else is done (rally.settle)
rally.nudge = function (by) {
  const i = rally.hl;
  const o = rally.data.objects[i];
  if (!o || (o.line && !o.group)) return;
  const members = rally.members(i);
  const objects = members.map((k) => rally.data.objects[k]);
  const frame = o.group && rally.groupFrame(objects);
  const n = rally.nudging || (rally.nudging = { i, drive: rally.drive, h: (frame || o).heading || 0 });
  n.h = groupTurn(n.h + by);
  const turned = frame && rally.turnedGroup(objects, frame.at, n.h - frame.heading);
  if (frame) rally.groupShown(members, turned);
  else rally.turnShown((rally.marks[i] || [])[0], n.h);
  const deg = rally.box.querySelector('input[type="number"][max="359"]');
  if (deg) deg.value = Math.round(n.h);
  n.make = () => {
    if (frame) rally.changeGroup(members, turned, "props.did.turned");
    else rally.change((a) => (a[i].heading = n.h), t("props.did.turned", { name: RALLY[o.kind].name }));
  };
  clearTimeout(n.timer);
  n.timer = setTimeout(() => {
    rally.settle();
    if (rally.hl === i) rally.card(i);
  }, 500);
};
// a turn still shown only made a change now
rally.settle = function () {
  const n = rally.nudging;
  if (!n) return;
  clearTimeout(n.timer);
  rally.nudging = null;
  // else it went, or another stage or variant is there (its list is not the one turned: variants.pick settles before)
  if (rally.hl === n.i && state.stage && state.stage.label === rally.label && rally.drive === n.drive) n.make();
};
// the language changed (Settings): the panel, the map's tooltips and the card of the one picked drawn again in it
onLanguage(() => {
  const o = state.stage;
  if (!o || !rally.data || rally.label !== o.label) return;
  rally.show(o);
  const picked = rally.hl !== null && rally.data.objects[rally.hl];
  if (picked && !rally.box.hidden) rally.card(rally.hl);
  if (rally.placing()) rally.toolCard();
});
