"use strict";
// --- Fetch (Route): each stage's data, fetched around its line; where its line has none yet ---
state.fetch = {}; // stage label -> fetch_states() row: {state: none / update / current, missing: [[lon, lat], ...]...}
const fetchLayer = L.layerGroup().addTo(map);
let fetchTimer = null;
function refreshFetchSoon() {
  clearTimeout(fetchTimer);
  fetchTimer = setTimeout(refreshFetch, 500);
}
async function refreshFetch(tries = 3) {
  if (!state.file) return;
  try {
    state.fetch = (await api("fetch_states")).stages || {};
  } catch (e) {
    // e.g. while the project opens and its stages are matched to the roads: tried again, then said
    if (tries > 1) setTimeout(() => refreshFetch(tries - 1), 1500);
    else reportError(t("route.fetch.statesFailed", { error: e.message }));
    return;
  }
  updateFetchButtons();
  drawFetch();
  markFetch();
  renderFetchSteps();
  if (onTerrainStep()) terrain.markViews(); // its view switch waited for them (after a Save, an Open)
}
// the selected stage's data steps (Route), live while a fetch runs
// Route's views: each once the stage has what it is made from (Fetch; the road surface and the Stage IR: Build)
const VIEW_NEEDS = { terrain: "corridor", canopy: "canopy", cover: "ground_classes", pointcloud: "pointcloud", surface: "surface", ir: "stage_ir", "3d": "stage_ir" };
const VIEW_BUILT = ["surface", "ir", "3d"];
// why a view is not there yet, put after its button's title: in any of the app's languages (to take it off again)
const VIEW_WHY = ["route.views.noData", "route.views.buildFirst", "route.views.fetchFirst"];
function updateRouteViews() {
  const o = state.stage;
  const f = o && state.fetch[o.label];
  for (const b of document.querySelectorAll("#route-views button")) {
    const k = b.dataset.lidar;
    if (!k) continue;
    const ok = !!(f && (f.have || []).includes(VIEW_NEEDS[k]));
    const none = !ok && !!(f && (f.none || []).includes(VIEW_NEEDS[k]));
    b.disabled = !ok;
    // its title drawn whole each time (map.rv.*: the view; route.views.*: why it is off), so a language change redraws it
    b.title = t(`map.rv.${k}.title`) + (ok ? "" : ` (${t(none ? VIEW_WHY[0] : VIEW_BUILT.includes(k) ? VIEW_WHY[1] : VIEW_WHY[2])})`);
    if (!ok && (k === "3d" ? state.route3d : map.hasLayer(lidarLayers[k]))) setRouteView("");
  }
}
function renderFetchSteps() {
  updateRouteViews();
  const o = state.stage;
  if (!o) $("fetch-checks").replaceChildren();
  const f = o && state.fetch[o.label];
  if (f && f.error) return $("fetch-steps").replaceChildren(el("li", { className: "error", textContent: f.error }));
  if (!f || !f.steps) return $("fetch-steps").replaceChildren(el("li", { className: "muted", textContent: o ? "…" : "" }));
  renderSteps(f.steps, $("fetch-steps"), o.stage_id);
}
// the selected stage's checks (Route): the LiDAR suggestion and the stretches to look at, from its last Fetch
const fetchCursor = L.layerGroup().addTo(map); // the elevation graph's place on the map (Route)
function hideProfile() {
  if ($("profile").hidden) return;
  $("profile").hidden = true;
  fetchCursor.clearLayers();
  build.cursor = null;
  map.invalidateSize();
}
// the mouse over the stage's road on the map: its place on the graph under the map (the line and the distance, as when
// the mouse is on the graph). Route, Terrain, Build: the elevation graph; Pacenotes: its timeline
const graphHover = { shown: false, raf: 0, at: null };
function graphLine() {
  if (document.body.classList.contains("no-profile")) return null;
  if (state.stepNo === STEP.notes) {
    const v = notes.view;
    if (notes.drive || $("notes-timeline").hidden || !v || !v.line || !notes.timelineHover) return null;
    return { n: v.line.length, at: (i) => [v.line[i][1], v.line[i][0]], show: (i) => notes.timelineHover(i == null ? null : i * 4) };
  }
  const pr = build.profile;
  if ($("profile").hidden || !pr || !pr.v.built || !build.profileAt) return null;
  const L_ = pr.v.line;
  return { n: L_.m.length, at: (i) => [L_.lat[i], L_.lon[i]], show: (i) => build.profileAt(i) };
}
function graphHoverAt(pt) {
  const g = graphLine();
  if (!g) return;
  let best = -1,
    bd = 14 * 14; // px: near enough to the road
  for (let i = 0; i < g.n; i++) {
    const q = map.latLngToContainerPoint(g.at(i));
    const d = (q.x - pt.x) ** 2 + (q.y - pt.y) ** 2;
    if (d < bd) [bd, best] = [d, i];
  }
  if (best >= 0) {
    g.show(best);
    graphHover.shown = true;
  } else if (graphHover.shown) {
    g.show(null);
    graphHover.shown = false;
  }
}
map.on("mousemove", (e) => {
  graphHover.at = e.containerPoint;
  if (!graphHover.raf)
    graphHover.raf = requestAnimationFrame(() => {
      graphHover.raf = 0;
      graphHoverAt(graphHover.at);
    });
});
map.on("mouseout", () => {
  if (!graphHover.shown) return;
  const g = graphLine();
  if (g) g.show(null);
  graphHover.shown = false;
});
// the selected stage's elevation graph in Terrain, as in Route (once fetched); Pacenotes has its timeline
async function stageProfile(o) {
  const here = () => onTerrainStep();
  if (!o) return hideProfile();
  try {
    const v = await api("built_view", o.label, state.opts);
    if (state.stage !== o || !here()) return;
    if (!v.built) return hideProfile();
    fetchCursor.clearLayers();
    build.cursor = null;
    drawProfile(v, fetchCursor);
  } catch (e) {
    hideProfile();
  }
}
// the checks last read (loadFetchChecks), drawn again in another language without reading them again
const fetchChecks = { o: null, v: null };
async function loadFetchChecks() {
  const o = state.stage;
  const box = $("fetch-checks");
  build.hl.clearLayers();
  loadSiteFiles();
  if (!o) {
    hideProfile();
    return box.replaceChildren();
  }
  fetchChecks.o = o;
  fetchChecks.v = null;
  try {
    const v = await api("built_view", o.label, state.opts);
    if (state.stage !== o || state.stepNo !== STEP.route) return;
    fetchChecks.v = v;
    if (!v.built) {
      hideProfile();
      return showFetchChecks(o, v);
    }
    fetchCursor.clearLayers();
    build.cursor = null;
    drawProfile(v, fetchCursor); // the elevation along it, under the map
    showFetchChecks(o, v);
  } catch (e) {
    box.replaceChildren(el("div", { className: "error", textContent: e.message }));
  }
}
function showFetchChecks(o, v) {
  const box = $("fetch-checks");
  if (!v.built) return box.replaceChildren(el("div", { className: "muted", textContent: t("route.checks.none") }));
  const kids = checkItems(v, false);
  if (lineNow(v)) kids.unshift(el("div", { className: "muted", textContent: t("route.checks.oldLine") }));
  kids.unshift(...[imageryNote(o.label), landuseNote(o.label)].filter(Boolean));
  box.replaceChildren(...kids);
}
// stages whose imagery came from Sentinel-2 because their country's server failed at Fetch: whether that server
// answers now (asked in the background when the project opens, when a stage is selected and when a Fetch ends; each
// server at most every 10 minutes, and after a Fetch). Where it does, Fetch has the sharper imagery to get: the buttons
// turn orange. The same for a stage whose land cover is missing because its server failed
async function checkServers(labels) {
  if (!labels.length) return;
  await checkServer(labels, "imagery_check", "imagery_fallback", "route.imagery");
  await checkServer(labels, "landuse_check", "landuse_failed", "route.landuse");
}
// one of them: the question (api), what fetch_states says of it (field), its words (text)
async function checkServer(labels, ask, field, text) {
  let r;
  try {
    r = await api(ask, labels);
  } catch (e) {
    return; // a check only: nothing said
  }
  const back = Object.entries(r).filter(([, v]) => v.answers);
  const was = (label) => (state.fetch[label] && state.fetch[label][field]) || {};
  if (!Object.keys(r).length || Object.entries(r).every(([k, v]) => was(k).answers === v.answers)) return;
  await refreshFetch();
  if (state.stepNo === STEP.route) loadFetchChecks();
  if (back.length) {
    const o = state.outlines.find((x) => x.label === back[0][0]);
    const f = was(back[0][0]);
    const what = f.title || back[0][1].failed;
    setStatus(o ? t(`${text}.backFor`, { server: what, stage: shown(o) }) : t(`${text}.back`, { server: what }));
  }
}
// the selected stage's note on its imagery when it came from Sentinel-2 instead of its country's
function imageryNote(label) {
  const fb = state.fetch[label] && state.fetch[label].imagery_fallback;
  if (!fb) return null;
  const was = t("route.imagery.fallback", { server: fb.title });
  if (fb.answers) return el("div", { className: "notice", textContent: `${was} ${t("route.imagery.answers", { res: Math.round(fb.res * 100) })}` });
  return el("div", { className: "muted", textContent: `${was} ${fb.answers === false ? t("route.imagery.stillDown") : t("route.imagery.asking")}` });
}
// and on its land cover when that server failed: the stage goes without (or without a part) meanwhile
function landuseNote(label) {
  const f = state.fetch[label] && state.fetch[label].landuse_failed;
  if (!f) return null;
  const was = t("route.landuse.failed", { server: f.title });
  if (f.again) return el("div", { className: "muted", textContent: `${was} ${t("route.landuse.again")}` });
  if (f.answers) return el("div", { className: "notice", textContent: `${was} ${t("route.landuse.answers")}` });
  return el("div", { className: "muted", textContent: `${was} ${f.answers === false ? t("route.imagery.stillDown") : t("route.imagery.asking")}` });
}
// CNIG's manually downloaded Spain files: show precise missing sheets/tiles and keep checking the project cache.
const siteFiles = { o: null, v: null, open: false };
async function loadSiteFiles() {
  const o = state.stage;
  if (siteFiles.o !== o) {
    Object.assign(siteFiles, { o, v: null });
    drawSiteFiles();
  }
  if (!o) return;
  let v;
  try {
    v = await api("site_files", o.label);
  } catch (e) {
    return reportError(e.message);
  }
  if (state.stage !== o) return;
  v = v.terrain ? v : null;
  if (JSON.stringify(v) === JSON.stringify(siteFiles.v)) return false;
  siteFiles.v = v;
  drawSiteFiles();
  return true;
}
async function showSiteFiles() {
  const d = $("site-files-dialog");
  if (d.open) return;
  d.showModal();
  while (d.open) {
    if (await loadSiteFiles()) refreshFetch();
    await new Promise((resolve) => setTimeout(resolve, 2000));
  }
}
function drawSiteFiles() {
  const v = siteFiles.v;
  const there = (x) => (x.files ? x.files.join("/") : `${Math.floor(x.share * 100)}%`);
  if (!v) return $("site-files").replaceChildren();
  const all = v.terrain.share === 1 && v.points.share === 1;
  const note = el("div", {
    className: v.must ? "error" : v.coarse ? "notice" : all ? "muted" : "notice",
    textContent: t(all ? "route.site.all" : v.must ? "route.site.must" : v.coarse ? "route.site.coarse" : "route.site.note",
      { terrain: there(v.terrain), points: there(v.points) }),
  });
  const more = el("button", { type: "button", textContent: t("route.site.show") });
  more.onclick = showSiteFiles;
  $("site-files").replaceChildren(note, more);
  $("sf-none").hidden = !v.must;
  $("sf-fetch").hidden = v.must;
  $("sf-close").classList.toggle("primary", v.must);
  $("sf-what").replaceChildren(
    ...["terrain", "points"].map((kind) => {
      const item = v[kind];
      const kids = [el("p", {}, `${t(`route.site.${kind}`)} `, el("b", { textContent: `${there(item)}${item.share === 1 ? " ✓" : ""}` }))];
      kids.push(el("p", { className: "muted small", textContent: t(item.share === 1 ? "route.site.complete" : `route.site.${kind}Name`) }));
      if (item.missing && item.missing.length) kids.push(missingFiles(item.missing));
      for (let i = 0; i < item.links.length; i++) {
        const button = el("button", { type: "button", textContent: item.links.length > 1 ? t("route.site.searchPart", { n: i + 1, total: item.links.length }) : t("route.site.search") });
        button.onclick = () => window.pywebview.api.open_url(item.links[i]);
        kids.push(button, " ");
      }
      const open = el("button", { type: "button", textContent: t("route.site.openFolder") });
      open.onclick = () => api("open_site_files", kind).catch((e) => reportError(e.message));
      kids.push(open, el("p", { className: "small" }, el("code", { textContent: item.folder })));
      return el("div", {}, ...kids);
    })
  );
}
function missingFiles(files) {
  const name = (m) => `${m.name} (${m.road ? t("route.site.onRoad", { share: `${Math.max(1, Math.round(m.road * 100))}%` }) : t("route.site.beside")})`;
  const first = name(files[0]), more = files.length - 1;
  const list = el("details", { className: "small", open: siteFiles.open },
    el("summary", { textContent: more ? t("route.site.missingMore", { first, more }) : t("route.site.missing", { first }) }),
    el("ul", {}, ...files.map((m) => el("li", { textContent: name(m) }))));
  list.firstChild.onclick = () => (siteFiles.open = !list.open);
  return list;
}
$("sf-coarse").onclick = () => {
  const o = siteFiles.o;
  if (!o || !confirm(t("route.site.coarseAsk"))) return;
  $("site-files-dialog").close();
  startFetch([o.label], true);
};
$("sf-fetch").onclick = () => {
  $("site-files-dialog").close();
  if (siteFiles.o) startFetch([siteFiles.o.label]);
};
// another language (Settings): the Fetch buttons, the stage's data steps and checks, the tree's marks and the map's
// stretches with no data, in it (from what was read last: nothing is asked again)
onLanguage(() => {
  updateFetchButtons();
  if (!state.file) return;
  renderFetchSteps();
  markFetch();
  drawFetch();
  const o = state.stage;
  if (o && state.stepNo === STEP.route && fetchChecks.o === o && fetchChecks.v) showFetchChecks(o, fetchChecks.v);
  drawSiteFiles();
});
function fetchNeed(label) {
  const f = state.fetch[label];
  return f ? f.state : null; // null: not known yet
}
function updateFetchButtons() {
  if (!$("fetch-stage")) return;
  const running = !!(build.job && build.job.running);
  const busy = anyJob();
  const o = state.stage;
  const code = o ? codeOf(o) || t("route.fetch.theStage") : "";
  const need = o ? fetchNeed(o.label) : null;
  $("fetch-stage").textContent = !o ? t("route.fetch") : need === "current" ? t("route.fetch.done", { stage: code }) : t("route.fetch.stage", { stage: code });
  $("fetch-stage").disabled = busy || !o || need === "current";
  const any = state.outlines.some((x) => fetchNeed(x.label) !== "current");
  $("fetch-all").textContent = any ? t("route.fetch.all") : t("route.fetch.allDone");
  $("fetch-all").disabled = busy || !state.outlines.length || !any;
  if (running && build.job.fetch) $(build.job.stages.length > 1 ? "fetch-all" : "fetch-stage").textContent = t("route.fetch.running", { stage: jobStage() });
  $("sf-fetch").textContent = $("fetch-stage").textContent;
  $("sf-fetch").disabled = $("fetch-stage").disabled;
  $("sf-coarse").disabled = busy;
  // something to fetch: the buttons stand out (orange, as the tree's ◐ and the map's red dashes say)
  $("fetch-stage").classList.toggle("todo", !$("fetch-stage").disabled);
  $("fetch-all").classList.toggle("todo", !$("fetch-all").disabled);
  $("fetch-cancel").hidden = !running;
}
// the stretches of the lines with no data yet: red dashes (the rest of each line has its data)
function drawFetch() {
  fetchLayer.clearLayers();
  if (state.stepNo !== STEP.route || !state.file) return;
  for (const o of state.outlines) {
    if (!state.visible.has(o.label)) continue;
    const f = state.fetch[o.label];
    for (const seg of (f && f.missing) || []) {
      if (seg.length < 2) continue;
      L.polyline(seg.map(ll), { color: "#1d2228", weight: 9, opacity: 0.45, interactive: false }).addTo(fetchLayer);
      L.polyline(seg.map(ll), { color: "#ff5252", weight: 5, opacity: 1, dashArray: "3 7" })
        .bindTooltip(t("route.fetch.missing", { stage: shown(o) }), { sticky: true })
        .addTo(fetchLayer);
    }
  }
}
function markFetch() {
  if (state.stepNo !== STEP.route) return;
  for (const li of $("tree").querySelectorAll("li[data-label]")) {
    const span = li.querySelector(".bstate");
    const s = fetchNeed(li.dataset.label);
    if (!span) continue;
    span.textContent = s === "none" ? "○" : s === "update" ? "◐" : "";
    span.className = `bstate f-${s}`;
    span.title = s === "none" || s === "update" ? t(`route.fetch.tree.${s}`) : "";
  }
}
async function startFetch(labels, coarse = false) {
  if (!labels.length) return;
  // the fetch reads the project as saved (the stages' route files): edits not saved are saved first
  if (anyEdits()) {
    if (!confirm(t("route.fetch.saveFirst"))) return;
    await saveFile();
    if (anyEdits()) return;
    labels = labels.filter((k) => state.outlines.some((o) => o.label === k));
    if (!labels.length) return;
  }
  const wait = [];
  try {
    for (const label of coarse ? [] : labels) if ((await api("site_files", label)).must) wait.push(label);
  } catch (e) {
    reportError(e.message);
    return;
  }
  if (wait.length) {
    labels = labels.filter((label) => !wait.includes(label));
    if (state.stage && wait.includes(state.stage.label)) {
      await loadSiteFiles();
      showSiteFiles();
    }
    setStatus(t("route.site.wait", { stages: wait.map((label) => codeOf(state.outlines.find((o) => o.label === label)) || label).join(", ") }));
    if (!labels.length) return;
  }
  try {
    build.job = await api("fetch", labels, state.opts, coarse);
  } catch (e) {
    reportError(e.message);
    return;
  }
  setBusy(+1);
  updateFetchButtons();
  pollBuild();
  build.timer = setInterval(pollBuild, 700);
}

function drawOverview() {
  layers.overview.clearLayers();
  for (const o of state.outlines) {
    if (!state.visible.has(o.label)) continue;
    const selected = state.stage === o;
    if (selected && (state.stepNo === STEP.build ? build.view && build.view.built : state.preview)) continue; // drawn in detail
    if (selected && state.lineEdit && state.stepNo !== STEP.build) continue; // being edited: only the line edited shows
    // the line is the road: drawn as it is (matching to OSM only adds road names and surfaces)
    const line = L.polyline(o.trace.map(ll), {
      color: stageColor(o),
      weight: selected ? 5 : 4,
      opacity: state.stage && !selected ? (state.stepNo === STEP.build ? 0.25 : 0.35) : 0.9,
    })
      .bindTooltip(`${shown(o)} · ${km(o.length_km)}`, { sticky: true })
      .on("click", () => !measure.on && !state.edit && !state.lineEdit && !drawing.on && selectStage(o))
      .addTo(layers.overview);
    if (!state.stage) {
      for (const m of o.marks.filter((x) => x.timing === "start" || x.timing === "finish")) {
        mapBadge(m, null, { title: `${shown(o)}: ${m.name}` }).addTo(layers.overview);
      }
    }
    if (!state.stage) {
      const mid = o.trace[Math.floor(o.trace.length / 2)];
      L.tooltip({ permanent: true, direction: "center", className: "mark-label" })
        .setLatLng(ll(mid))
        .setContent(shown(o))
        .addTo(layers.overview);
    }
    line.bringToBack();
  }
  drawFetch(); // a stage shown or hidden: its stretches with no data too
}

// edits waiting to be saved: a stage's, or the location's
function anyEdits() {
  // edits, a route file opened that is not the project yet (Save writes it into the project), pacenotes, Terrain
  // choices and 7 · Menu's pictures not saved
  const f = state.file;
  return (
    state.outlines.some((x) => x.edited) ||
    !!(f && (f.location_edited || !f.saved || (f.pacenotes_unsaved || []).length || (f.terrain_unsaved || []).length || f.menu_unsaved))
  );
}

// the location panel: the KML document's name and description
function showLocation() {
  const f = state.file;
  if (!f) return;
  $("loc-name").value = f.location.name || "";
  $("loc-desc").value = f.description || "";
  const a = f.author || {};
  $("author-name").value = a.name || "";
  $("author-email").value = a.email || "";
  $("author-url").value = a.url || "";
  renderLicence();
  renderWeather(); // weather.js
  logo.render(); // logo.js
  locMeta();
  $("location-edit").hidden = false;
}
// the location's id and country, under its fields
function locMeta() {
  const l = state.file.location;
  $("loc-meta").textContent = `id ${l.id} · ${l.country ? t("route.location.country", { country: l.country }) : t("route.location.noCountry")}`;
}
// another language (Settings): the location panel's text in it (what is typed in its fields stays)
onLanguage(() => {
  if (!state.file || $("location-edit").hidden) return;
  locMeta();
  renderLicence();
});

// the licence of the project's design: the project file's [project] licence, set at once (set_licence)
function renderLicence() {
  const f = state.file;
  const pick = $("loc-licence");
  const names = f.licences || [];
  pick.replaceChildren(el("option", { value: "", textContent: t("route.licence.none") }), ...names.map((n) => el("option", { value: n, textContent: n })));
  pick.value = f.licence || "";
  pick.disabled = !f.project;
  pick.onchange = async () => {
    const r = await api("set_licence", pick.value);
    if (r && r.error) {
      alert(r.error);
      pick.value = f.licence || "";
      return;
    }
    state.file = r.file;
    setStatus(pick.value ? t("route.licence.set", { licence: pick.value }) : t("route.licence.unset"));
  };
}

// the location panel's fields differ from what the app holds (typed, not applied yet)
function locationTyped() {
  const f = state.file;
  if (!f || $("location-edit").hidden) return false;
  const a = f.author || {};
  const norm = (s) => (s || "").trim();
  return (
    norm($("loc-name").value) !== norm(f.location.name) ||
    norm($("loc-desc").value) !== norm(f.description) ||
    norm($("author-name").value) !== norm(a.name) ||
    norm($("author-email").value) !== norm(a.email) ||
    norm($("author-url").value) !== norm(a.url)
  );
}

// the location panel's name, description and author into the app: when a field is left (or Enter), by Apply, and
// before saving; they wait for Save like every edit (a renamed location's folder moves then, after a question).
// false when it could not be
async function applyLocation() {
  if (!locationTyped()) return true;
  try {
    const renamed = $("loc-name").value.trim() !== (state.file.location.name || "").trim();
    await api("edit_author", $("author-name").value, $("author-email").value, $("author-url").value);
    const r = await api("edit_location", $("loc-name").value, $("loc-desc").value);
    state.file = r.file;
    if (renamed) {
      await reloadStages(null); // the stage ids follow the name
      showLocation();
    } else {
      buildTree();
      updateSave();
    }
    setStatus(state.file.location_edited ? t("route.location.changed") : "");
    return true;
  } catch (e) {
    reportError(e.message);
    return false;
  }
}

function showAll(keepView = false) {
  if (onTerrainStep()) {
    state.stage = null;
    markSelected();
    terrain.none(keepView);
    return;
  }
  if (state.stepNo === STEP.notes) {
    state.stage = null;
    markSelected();
    notes.none(keepView);
    return;
  }
  if (state.stepNo === STEP.replay) {
    state.stage = null;
    markSelected();
    replay.none(keepView);
    return;
  }
  if (state.stepNo === STEP.build) {
    state.stage = null;
    markSelected();
    showBuildNone();
    drawOverview();
    const all = state.outlines.filter((o) => state.visible.has(o.label)).flatMap((o) => o.trace.map(ll));
    if (all.length > 1 && !keepView) map.fitBounds(L.latLngBounds(all).pad(0.08));
    return;
  }
  $("location-edit").hidden = true;
  if (state.edit) toggleEdit(false);
  if (state.lineEdit) toggleLine(false);
  highlight.clearLayers();
  state.stage = null;
  state.preview = null;
  layers.route.clearLayers();
  layers.drawn.clearLayers();
  layers.marks.clearLayers();
  layers.osm.clearLayers();
  layers.side.clearLayers();
  $("legend").hidden = true;
  $("stage-box").hidden = true;
  $("toml-panel").hidden = true;
  markSelected();
  drawOverview();
  const pts = state.outlines.filter((o) => state.visible.has(o.label)).flatMap((o) => o.trace.map(ll));
  if (pts.length > 1 && !keepView) map.fitBounds(L.latLngBounds(pts).pad(0.08));
}
