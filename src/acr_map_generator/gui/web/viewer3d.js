// The 3D view of a Stage IR (Build and Pacenotes, Show: 3D): the collision mesh (terrain and road, what the car drives on) with
// the aerial imagery draped over it, the distant scenery, the centre line, gates, timing gates and steep stretches.
// Orbit with the mouse, or drive along the centre line. Coordinates are the IR's: x east, y up, z south (metres).
// Pacenotes drives with the co-driver's calls: the corners on the road and as cards ahead (visual pacenotes), read
// aloud if wanted, at a speed the bends allow (auto).
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { rallyShape } from "./rally_shapes3d.js";

const SKY = 0xbfd4e6;
const EYE = 1.4; // m above the road when driving
const AHEAD = 18; // m the camera looks ahead when driving
// the replay cameras' lens as the game's zoom sets it (builder ReplayCameras.cs): metres; the sensor's width and the focal
// lengths in mm
const LENS = { car: 0.75, frame: 8, sensor: 23.76, min: 24, max: 260 };
const LABEL_AHEAD = 350; // m: corner labels over the road show this far ahead

const v3 = {
  box: null,
  renderer: null,
  scene: null,
  camera: null,
  controls: null,
  key: null, // the stage shown
  root: null, // this stage's objects
  scene3d: null,
  line: null, // { pts: Vector3[], s: number[] } the centre line with distances
  drive: { on: false, playing: false, s: 0, speed: "auto", v: 0 }, // speed: km/h, or "auto" (the bends'); v: m/s now
  many: false, // several stages shown together (the location): no drive
  ir: null, // the shown stage's {start, finish} (distances on the line), stage id and drive: runOn starts from them
  endS: null, // where the drive stops, when not at the end of the line (a variant's stop, runOn)
  noDrive: "", // why the drive is not offered now (its button's tip), from the one showing it; "": it is
  profile: null, // auto: the speed the road allows at each centre-line point (m/s)
  notes: { view: null, group: null, calls: [], groups: [], key: "", voice: localStorage.getItem("acrmg.voice.on") === "1" }, // the calls (Pacenotes)
  last: 0,
  visible: false,
  loading: 0,
  tv: null, // Cameras: {camera, car, ahead} (the IR's x, y, z): the view through a replay camera's lens
  orbit: null, // the view it was taken from
};

function el(tag, props = {}, ...kids) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids);
  return e;
}

function init() {
  v3.box = document.getElementById("view3d");
  const canvas = el("canvas");
  v3.box.prepend(canvas);
  v3.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, logarithmicDepthBuffer: true, stencil: true });
  v3.renderer.setPixelRatio(window.devicePixelRatio);
  v3.renderer.outputColorSpace = THREE.SRGBColorSpace;
  v3.scene = new THREE.Scene();
  v3.scene.background = new THREE.Color(SKY);
  v3.scene.fog = new THREE.Fog(SKY, 3000, 9000);
  v3.camera = new THREE.PerspectiveCamera(60, 1, 0.3, 20000);
  v3.camera.layers.enable(2); // the labels over the road: not on the minimap (layer 1 is the minimap's own)
  initMinimap();
  v3.scene.add(new THREE.HemisphereLight(0xffffff, 0x556655, 1.6));
  const sun = new THREE.DirectionalLight(0xffffff, 1.6);
  sun.position.set(-1, 2, -0.6);
  v3.scene.add(sun);
  v3.controls = new OrbitControls(v3.camera, canvas);
  v3.controls.enableDamping = true;
  v3.controls.maxPolarAngle = Math.PI * 0.495;
  v3.controls.screenSpacePanning = false;
  v3.controls.zoomToCursor = true; // the wheel zooms toward what is under the cursor (#276; its pace: wirePivot)
  canvas.addEventListener("dblclick", (e) => focusAt(e));
  canvas.addEventListener("click", (e) => pickCall(e));
  wirePivot(canvas);
  new ResizeObserver(resize).observe(v3.box);
  wireHud();
  requestAnimationFrame(tick);
}

function resize() {
  const w = v3.box.clientWidth,
    h = v3.box.clientHeight;
  if (!w || !h) return;
  v3.renderer.setSize(w, h, false);
  v3.camera.aspect = w / h;
  v3.camera.updateProjectionMatrix();
}

// the HUD's line: a key (map.json) and what goes in it, kept to draw it again in another language
let statusShown = null;
function status(key, opts) {
  statusShown = key ? [key, opts] : null;
  document.getElementById("v3-status").textContent = key ? t(key, opts) : "";
}

// --- loading stages: one (orbit or drive) or several together (the location) ---
// drive: one stage's [[variants]] one (by name), its road on the full stage's level (6 · Build, #530)
async function show(keys, drive = null) {
  keys = [].concat(keys);
  if (keys.length !== 1) drive = null;
  if (!v3.renderer) init();
  v3.visible = true;
  v3.box.hidden = false;
  resize();
  const id = keys.join("\n") + (drive ? `\n@${drive}` : "");
  if (v3.key === id && v3.root) return showPlayer(); // another step may show it now
  v3.key = id;
  clear();
  const run = ++v3.loading;
  status("map.v3.loading");
  const scs = [];
  for (const k of keys) {
    try {
      const sc = drive ? await window.pywebview.api.scene3d(k, null, drive) : await window.pywebview.api.scene3d(k);
      if (sc && sc.error) throw new Error(sc.error);
      if (sc.exists) scs.push(sc);
      else if (sc.drive) {
        status("map.v3.driveNotBuilt");
        return;
      }
    } catch (e) {
      if (keys.length === 1) {
        status("map.v3.cannotShow", { error: e.message });
        return;
      }
    }
    if (run !== v3.loading) return;
  }
  if (!scs.length) {
    status(keys.length > 1 ? "map.v3.noneBuilt" : "map.v3.noIr");
    return;
  }
  // every stage in the first one's frame (the IRs share a CRS; y is the absolute height)
  const o0 = scs[0].origin;
  v3.root = new THREE.Group();
  v3.scene.add(v3.root);
  document.getElementById("v3-rally").hidden = true; // until a stage has rally items
  document.getElementById("v3-ground").hidden = !scs.some((sc) => sc.native_ground); // the game's Ground look to switch to
  v3.groundChoice = null; // each stage as its own Ground look setting, until a button says otherwise
  v3.groundOwn = scs.some((sc) => sc.native_ground && sc.native_ground.enabled);
  const groups = scs.map((sc) => {
    const g = new THREE.Group();
    g.position.set(sc.origin.easting - o0.easting, 0, -(sc.origin.northing - o0.northing));
    v3.root.add(g);
    addLines(sc, g, scs.length === 1);
    addScenery(sc, g);
    return g;
  });
  placeCamera(scs, groups);
  applyEdges();
  v3.many = scs.length !== 1;
  showDriveButton();
  if (v3.line) {
    v3.profile = speedProfile(v3.line);
    // the start line: the drive begins there (the countdown too)
    const st = scs[0].timing.find((t) => t.type === "start");
    v3.startS = st ? project([(st.left[0] + st.right[0]) / 2, (st.left[2] + st.right[2]) / 2]) : null;
    const fin = scs[0].timing.find((t) => t.type === "finish");
    v3.finishS = fin ? project([(fin.left[0] + fin.right[0]) / 2, (fin.left[2] + fin.right[2]) / 2], v3.line.s[v3.line.s.length - 1], 400) : null;
    v3.endS = null;
    v3.ir = { start: v3.startS, finish: v3.finishS, stage: scs.length === 1 ? scs[0].stage_id : null, drive };
    const route = ribbon(0, v3.line.s[v3.line.s.length - 1], "#ffffff", 3.5, 2, 2.5);
    route.material.opacity = 0.75;
    route.layers.set(1);
    route.renderOrder = 4;
    v3.root.add(route);
    applyNotes(); // a variant's calls (Pacenotes): its start, finish and stop on this line (runOn)
    v3.drive.s = v3.startS ?? 0;
    showPlayer();
    placeCar(false); // the car at the start, the view as placed
  }
  const loader = new GLTFLoader();
  const covered = new Set(); // the CELL m cells the corridors' terrain covers (cellKey), in groups[0]'s frame
  for (let i = 0; i < scs.length; i++) {
    const sc = scs[i];
    const what = { what: scs.length > 1 ? ` (${i + 1}/${scs.length}: ${sc.name || sc.stage_id})` : "" };
    let tex = null;
    if (sc.ground) {
      status("map.v3.loadingImagery", what);
      tex = await new THREE.TextureLoader().loadAsync(sc.ground.url).catch(() => null);
      if (tex) {
        tex.colorSpace = THREE.SRGBColorSpace;
        tex.anisotropy = v3.renderer.capabilities.getMaxAnisotropy();
      }
    }
    const ng = sc.native_ground;
    const cover = ng && ng.cover ? await loadCover(ng.cover) : null;
    if (run !== v3.loading) return;
    status("map.v3.loadingTerrain", what);
    try {
      const gl = await loader.loadAsync(sc.collision);
      if (run !== v3.loading) return;
      gl.scene.traverse((o) => {
        if (!o.isMesh) return;
        const g = o.geometry;
        const code = o.material && o.material.name; // the collision mesh's material: the surface code
        g.computeVertexNormals();
        markCovered(g, groups[i].position, covered);
        if (tex) drapeUV(g, sc.ground.bounds_xz);
        // the stencil marks where the corridor's terrain is drawn: the coarse distant terrain stays out of there
        const stencil = { stencilWrite: true, stencilRef: 1, stencilZPass: THREE.ReplaceStencilOp };
        const aerial = new THREE.MeshLambertMaterial({ map: tex, color: tex ? 0xffffff : 0x8a9a70, ...stencil });
        o.material = aerial;
        if (ng) {
          groundColours(g, code, ng, cover, sc.level_gates || sc.gates); // a variant's: on the level's gates (#530)
          o.userData.looks = { aerial, native: new THREE.MeshLambertMaterial({ vertexColors: true, ...stencil }), own: ng.enabled };
        }
        o.renderOrder = 0;
      });
      groups[i].add(gl.scene);
      applyGround();
    } catch (e) {
      status("map.v3.terrainError", { error: e.message });
      if (scs.length === 1) return;
    }
  }
  for (let i = 0; i < scs.length; i++) {
    if (!scs[i].roadside) continue;
    status("map.v3.loadingRoadside");
    await addRoadside(scs[i].roadside, groups[i], loader);
    if (run !== v3.loading) return;
  }
  const vista = scs[0].vista; // one distant terrain: the stages' ones overlap
  if (vista) {
    status("map.v3.loadingVista");
    try {
      const gl = await loader.loadAsync(vista);
      if (run !== v3.loading) return;
      gl.scene.traverse((o) => {
        if (!o.isMesh) return;
        dropCovered(o.geometry, covered);
        o.geometry.computeVertexNormals();
        o.material = new THREE.MeshLambertMaterial({
          color: 0x7d8c66,
          stencilWrite: true,
          stencilRef: 1,
          stencilFunc: THREE.NotEqualStencilFunc,
          stencilFail: THREE.KeepStencilOp,
          stencilZFail: THREE.KeepStencilOp,
          stencilZPass: THREE.KeepStencilOp,
        });
        o.renderOrder = 1; // after the corridors, so their stencil is there
      });
      groups[0].add(gl.scene);
    } catch (_) {}
  }
  status(scs.length > 1 ? "map.v3.stages" : null, { count: scs.length });
}

function clear() {
  if (v3.root) {
    v3.scene.remove(v3.root);
    v3.root.traverse((o) => {
      if (o.geometry) o.geometry.dispose();
      // a mesh can have several (the car's mirrors: an array, whose .map is the array's own)
      for (const m of [].concat(o.material || [])) {
        if (m.map) m.map.dispose();
        m.dispose();
      }
    });
  }
  v3.root = null;
  v3.ir = null; // its timing (runOn)
  v3.endS = null;
  v3.car = null; // with the scene
  v3.line = null;
  v3.profile = null;
  v3.notes.group = null;
  v3.notes.calls = [];
  v3.notes.groups = [];
  showCards();
  setDrive(false);
}

function hide() {
  v3.visible = false;
  v3.noDrive = ""; // asked by the one showing it: the next one asks again
  showDriveButton();
  if (v3.box && v3.box.contains(document.activeElement)) document.activeElement.blur(); // the map's keys work again
  if (v3.box) v3.box.hidden = true;
  if (v3.drive.playing) setPlaying(false);
}

// The distant terrain runs under the corridors too, coarser (16 m): where it passes above the corridor's terrain it
// showed over a crest as a flat grey triangle. As the builder does in the game, its triangles over a corridor go:
// the cells the corridor's triangles cover (their corners and centres) less those at its edge (a cell there is only
// partly covered: a neighbour is not), and a triangle of the distant terrain wholly in them (its corners and centre)
// is dropped. Along the edge it stays (dropped, it left the sky showing there); the stencil keeps it out where the
// corridor is drawn.
const CELL = 8; // m
const cellKey = (x, z) => `${Math.floor(x / CELL)},${Math.floor(z / CELL)}`;
function markCovered(g, offset, covered) {
  const p = g.attributes.position,
    idx = g.index;
  const n = idx ? idx.count : p.count;
  const at = (k) => (idx ? idx.getX(k) : k);
  for (let t = 0; t + 2 < n; t += 3) {
    let cx = 0,
      cz = 0;
    for (let j = 0; j < 3; j++) {
      const x = p.getX(at(t + j)) + offset.x,
        z = p.getZ(at(t + j)) + offset.z;
      covered.add(cellKey(x, z));
      cx += x / 3;
      cz += z / 3;
    }
    covered.add(cellKey(cx, cz));
  }
}
function inner(covered) {
  const out = new Set();
  for (const k of covered) {
    const [i, j] = k.split(",").map(Number);
    let all = true;
    for (let di = -1; di <= 1 && all; di++) for (let dj = -1; dj <= 1 && all; dj++) all = covered.has(`${i + di},${j + dj}`);
    if (all) out.add(k);
  }
  return out;
}
function dropCovered(g, covered) {
  covered = inner(covered);
  if (!covered.size) return;
  const p = g.attributes.position,
    idx = g.index;
  const n = idx ? idx.count : p.count;
  const at = (k) => (idx ? idx.getX(k) : k);
  const keep = [];
  for (let t = 0; t + 2 < n; t += 3) {
    const a = at(t),
      b = at(t + 1),
      c = at(t + 2);
    const cx = (p.getX(a) + p.getX(b) + p.getX(c)) / 3,
      cz = (p.getZ(a) + p.getZ(b) + p.getZ(c)) / 3;
    const inside = covered.has(cellKey(cx, cz)) && [a, b, c].every((k) => covered.has(cellKey(p.getX(k), p.getZ(k))));
    if (!inside) keep.push(a, b, c);
  }
  g.setIndex(keep);
}

// the Ground look's land cover map (builds/ground_look.py cover_image): its pixels, to look a point up in
async function loadCover(cover) {
  try {
    const img = await new THREE.ImageLoader().loadAsync(cover.url);
    const cv = document.createElement("canvas");
    cv.width = img.width;
    cv.height = img.height;
    const g = cv.getContext("2d");
    g.drawImage(img, 0, 0);
    return { px: g.getImageData(0, 0, cv.width, cv.height).data, w: cv.width, h: cv.height, b: cover.bounds_xz };
  } catch {
    return null;
  }
}

// the distance along the line (the gates' scale) of the gate nearest a point: gates [[left, right, distance]] in cells
// of GATE_CELL m, looked up in the cell and the eight around it (gates are 10 m apart; a verge is a few metres off them)
const GATE_CELL = 25;
function nearestGate(gates) {
  const cells = new Map();
  const key = (x, z) => `${Math.floor(x / GATE_CELL)},${Math.floor(z / GATE_CELL)}`;
  for (const [l, r, d] of gates) {
    const x = (l[0] + r[0]) / 2,
      z = (l[2] + r[2]) / 2,
      k = key(x, z);
    if (!cells.has(k)) cells.set(k, []);
    cells.get(k).push([x, z, d]);
  }
  return (x, z) => {
    const cx = Math.floor(x / GATE_CELL),
      cz = Math.floor(z / GATE_CELL);
    let best = Infinity,
      at = null;
    for (let i = -1; i <= 1; i++)
      for (let j = -1; j <= 1; j++)
        for (const [gx, gz, d] of cells.get(`${cx + i},${cz + j}`) || []) {
          const e = (gx - x) ** 2 + (gz - z) ** 2;
          if (e < best) (best = e), (at = d);
        }
    return at;
  };
}

// the Ground look (builds/ground_look.py): each vertex in its class's colour, as the builder sorts the terrain
// (NativeGround.cs): a code with a colour of its own (the road, the verge, the linings), else on the terrain by its slope
// (rock, then dirt), else by the land cover map, else grass. Beside a road whose look has a worn edge (ng.worn), the
// verge, the edge strip and the unlined ditches (ng.open) are the terrain there too, as the builder draws them. The
// builder sorts whole triangles; the colours here run between the vertices.
function groundColours(g, code, ng, cover, gates) {
  const c = (hex) => new THREE.Color(hex);
  const cls = { grass: c(ng.classes.grass), dirt: c(ng.classes.dirt), rock: c(ng.classes.rock) };
  const p = g.attributes.position,
    n = g.attributes.normal;
  const out = new Float32Array(p.count * 3);
  const own = code !== ng.terrain ? c(ng.codes[code] || ng.classes.grass) : null;
  const opens = own && ng.worn.length && ng.open.includes(code); // drawn as the ground where the edge is worn
  const gateAt = opens ? nearestGate(gates) : null;
  const worn = (d) => d !== null && ng.worn.some(([a, b]) => d >= a && d <= b);
  const tmp = new THREE.Color();
  for (let i = 0; i < p.count; i++) {
    let col = opens && worn(gateAt(p.getX(i), p.getZ(i))) ? null : own;
    if (!col) {
      const deg = (Math.acos(Math.min(1, Math.abs(n.getY(i)))) * 180) / Math.PI;
      if (deg >= ng.rock_slope_deg) col = cls.rock;
      else if (deg >= ng.dirt_slope_deg) col = cls.dirt;
      else if (cover) {
        const [x0, z0, x1, z1] = cover.b;
        const u = Math.floor(((p.getX(i) - x0) / (x1 - x0)) * cover.w),
          v = Math.floor(((p.getZ(i) - z0) / (z1 - z0)) * cover.h);
        const k = (v * cover.w + u) * 4;
        if (u >= 0 && v >= 0 && u < cover.w && v < cover.h && cover.px[k + 3] > 0) {
          col = tmp.setRGB(cover.px[k] / 255, cover.px[k + 1] / 255, cover.px[k + 2] / 255, THREE.SRGBColorSpace);
        }
      }
      if (!col) col = cls.grass;
    }
    out[3 * i] = col.r;
    out[3 * i + 1] = col.g;
    out[3 * i + 2] = col.b;
  }
  g.setAttribute("color", new THREE.BufferAttribute(out, 3));
}

// the ground: the game's Ground look as plain colours, or the aerial imagery. Each stage starts as its own setting
// (2 · Terrain); a button shows every stage the other way, until the view loads again
function applyGround() {
  const native = v3.groundChoice ?? v3.groundOwn;
  document.querySelectorAll("#v3-ground button").forEach((b) => b.classList.toggle("on", (b.dataset.look === "native") === native));
  if (v3.root) v3.root.traverse((o) => {
    const l = o.userData.looks;
    if (l) o.material = (v3.groundChoice ?? l.own) ? l.native : l.aerial;
  });
}

// planar UVs: the aerial texture is north up over bounds (x0, z0, x1, z1)
function drapeUV(g, [x0, z0, x1, z1]) {
  const p = g.attributes.position;
  const uv = new Float32Array(p.count * 2);
  for (let i = 0; i < p.count; i++) {
    uv[2 * i] = (p.getX(i) - x0) / (x1 - x0);
    uv[2 * i + 1] = 1 - (p.getZ(i) - z0) / (z1 - z0);
  }
  g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
}

function addLines(sc, parent, single) {
  const V = (a, lift = 0.25) => new THREE.Vector3(a[0], a[1] + lift, a[2]);
  const pts = sc.centreline.map((a) => V(a, 0.15));
  const s = [0];
  for (let i = 1; i < pts.length; i++) s.push(s[i - 1] + pts[i].distanceTo(pts[i - 1]));
  if (single) v3.line = { pts, s };
  const line = (points, color, opacity = 1) =>
    new THREE.Line(new THREE.BufferGeometry().setFromPoints(points), new THREE.LineBasicMaterial({ color, transparent: opacity < 1, opacity }));
  const centre = line(pts, 0xffd400);
  centre.name = "centre";
  parent.add(centre);
  // gates: a line across the road every 10 m
  const gp = [];
  for (const [l, r] of sc.gates) gp.push(V(l), V(r));
  const gates = new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(gp), new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.6 }));
  gates.name = "gates";
  parent.add(gates);
  // the road's edges: the gates' ends, left and right (as the Stage IR has them: drawn by hand where they were);
  // shown or hidden with the legends' road edges toggle (view.roadEdges)
  for (const k of [0, 1]) {
    const edge = line(
      sc.gates.map((g) => V(g[k], 0.3)),
      0x3ddc84
    );
    edge.name = "edges";
    edge.visible = edgesShown();
    parent.add(edge);
  }
  // timing gates: posts and a bar
  const colors = { start: 0x2e9d47, time: 0xe08a00, finish: 0xd93025 };
  for (const t of sc.timing) {
    const mat = new THREE.MeshLambertMaterial({ color: colors[t.type] || 0x888888 });
    const l = V(t.left, 0),
      r = V(t.right, 0);
    for (const p of [l, r]) {
      const post = new THREE.Mesh(new THREE.CylinderGeometry(0.15, 0.15, 4, 8), mat);
      post.position.copy(p).add(new THREE.Vector3(0, 2, 0));
      parent.add(post);
    }
    const bar = line([l.clone().add(new THREE.Vector3(0, 4, 0)), r.clone().add(new THREE.Vector3(0, 4, 0))], colors[t.type] || 0x888888);
    parent.add(bar);
  }
  // steep gate steps (> 20 %)
  const steep = new Set(sc.steep.map((d) => Math.round(d)));
  const sp = [];
  for (let i = 1; i < sc.gates.length; i++) {
    if (steep.has(Math.round(sc.gates[i][2]))) sp.push(V(sc.gates[i - 1][0], 0.4), V(sc.gates[i][0], 0.4), V(sc.gates[i - 1][1], 0.4), V(sc.gates[i][1], 0.4));
  }
  if (sp.length) parent.add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(sp), new THREE.LineBasicMaterial({ color: 0xff2fb4 })));
  if (single) document.getElementById("v3-pos").max = Math.round(s[s.length - 1]);
}

// what stands beside the road (builds.ir_roadside): the Stage IR's preview meshes (render/objects.glb, a node per
// template, roadside.py: guardrails, walls, the line props' stand-ins in bars; the builder draws the game's meshes) at
// each of its pieces, one instanced mesh per template; the rally day's in shapes of their own (rally_shapes3d.js),
// where the Stage IR has boxes. Shown or hidden with the roadside toggle.
const ROADSIDE_COLOURS = {
  guardrail_metal: 0xb4b9be,
  retaining_wall_stone: 0x9e9384,
  parapet_stone: 0xcbb68f,
  rockface_rock: 0x6f6658,
  fence_wire: 0x24432f,
  fence_wood: 0x7a5a3c,
  barrier_metal: 0xc9ccd0,
  rally_sign: 0xf2c230, // the rally day's stand-ins (export/rally_objects.py)
  rally_red: 0xd32f2f,
  rally_house: 0xb98a6a,
  rally_rock: 0x6f6658,
  rally_tape: 0xe04040,
  rally_tape_red: 0xb71c1c,
  rally_tape_green: 0x2e7d32,
  rally_white: 0xf2f2f2,
  rally_blue: 0x1e66ff,
  rally_wood: 0x8d6e3f,
  rally_wire: 0x8f969c, // the barbed wire's
  rally_net: 0xe85c10, // the safety netting's
  rally_hay: 0xd4a94a,
  rally_wrapped: 0x4a4d50, // the wrapped bale's
  rally_cone: 0xff6d2e,
  rally_person: 0x4f6fb5,
  // the parked vehicles' (rally_kinds.js RALLY_PAINT)
  rally_paint_white: 0xf2f2f2,
  rally_paint_gray: 0x757f81,
  rally_paint_black: 0x26282a,
  rally_paint_blue: 0x1f5f99,
  rally_paint_red: 0xa82020,
  rally_paint_beige: 0xb5a78f,
  rally_paint_brown: 0x5d3b17,
  rally_paint_yellow: 0xe8b82b,
  rally_paint_green: 0x1b6b2a,
  rally_paint_orange: 0xf4793a,
};
const RALLY_TEMPLATE = "acrmg_rally_"; // export/rally_objects.py PREFIX
async function addRoadside(rs, parent, loader) {
  let gl;
  try {
    gl = await loader.loadAsync(rs.file);
  } catch (_) {
    return;
  }
  // the rally day's pieces (acrmg_rally_*) in their own group: the legend's rally items box
  const group = new THREE.Group(),
    day = new THREE.Group();
  group.name = "roadside";
  group.visible = roadsideShown();
  day.name = "rally";
  day.visible = rallyShown();
  parent.add(group, day);
  const m = new THREE.Matrix4(),
    q = new THREE.Quaternion(),
    p = new THREE.Vector3(),
    k = new THREE.Vector3();
  for (const [tpl, pieces] of Object.entries(rs.pieces)) {
    const node = gl.scene.getObjectByName(tpl);
    if (!node || !node.isMesh) continue;
    const rally = tpl.startsWith(RALLY_TEMPLATE);
    let shape = null;
    try {
      shape = rally && (await rallyShape(tpl.slice(RALLY_TEMPLATE.length), node));
    } catch (e) {
      console.error(tpl, e); // its box then
    }
    const colour = ROADSIDE_COLOURS[node.material?.name] ?? 0x9a9a9a;
    shape = shape || [{ geometry: node.geometry, material: new THREE.MeshLambertMaterial({ color: colour, side: THREE.DoubleSide }) }];
    for (const { geometry, material } of shape) {
      const mesh = new THREE.InstancedMesh(geometry, material, pieces.length);
      pieces.forEach(([x, y, z, qx, qy, qz, qw, sx, sy, sz], i) => {
        m.compose(p.set(x, y, z), q.set(qx, qy, qz, qw), k.set(sx, sy, sz));
        mesh.setMatrixAt(i, m);
      });
      (rally ? day : group).add(mesh);
    }
  }
  if (day.children.length) document.getElementById("v3-rally").hidden = false;
}

// the trees and buildings the Stage IR places, as simple shapes (builds.ir_scenery): a conifer a cone, a broadleaf a
// round crown, each on a trunk, at the tree's measured size; a building a box as the IR places it. One instanced mesh per shape: thousands of trees
// draw at once. Shown or hidden with the scenery toggle.
const SCENERY_COLOURS = { conifer: 0x2f5a35, broadleaf: 0x5d8a3a, trunk: 0x6b4a2b, building: 0xd9d0c1 };
function addScenery(sc, parent) {
  const trees = sc.scenery?.trees || [],
    blds = sc.scenery?.buildings || [];
  if (!trees.length && !blds.length) return;
  const group = new THREE.Group();
  group.name = "scenery";
  group.visible = sceneryShown();
  parent.add(group);
  const m = new THREE.Matrix4(),
    q = new THREE.Quaternion(),
    p = new THREE.Vector3(),
    k = new THREE.Vector3();
  const up = (geo) => geo.translate(0, 0.5, 0); // unit shapes standing on y = 0
  const many = (geo, colour, n) => {
    const mesh = new THREE.InstancedMesh(geo, new THREE.MeshLambertMaterial({ color: colour }), n);
    group.add(mesh);
    return mesh;
  };
  const conifers = trees.filter((t) => t[5]),
    broadleaves = trees.filter((t) => !t[5]);
  const trunks = many(up(new THREE.CylinderGeometry(0.5, 0.5, 1, 6)), SCENERY_COLOURS.trunk, trees.length);
  const cones = many(up(new THREE.ConeGeometry(1, 1, 8)), SCENERY_COLOURS.conifer, conifers.length);
  const crowns = many(new THREE.IcosahedronGeometry(1, 1), SCENERY_COLOURS.broadleaf, broadleaves.length);
  trees.forEach(([x, y, z, h, r], i) => {
    // the trunk up to where the crown starts: a fifth of the height under a cone, under a round crown what it leaves
    const crownH = Math.min(2 * r, 0.8 * h);
    m.compose(p.set(x, y, z), q.identity(), k.set(Math.max(0.2, h / 40), h - crownH * 0.9, Math.max(0.2, h / 40)));
    trunks.setMatrixAt(i, m);
  });
  conifers.forEach(([x, y, z, h, r], i) => {
    m.compose(p.set(x, y + 0.2 * h, z), q.identity(), k.set(r, 0.8 * h, r));
    cones.setMatrixAt(i, m);
  });
  broadleaves.forEach(([x, y, z, h, r], i) => {
    const ry = Math.min(r, 0.4 * h); // the crown's half height
    m.compose(p.set(x, y + h - ry, z), q.identity(), k.set(r, ry, r));
    crowns.setMatrixAt(i, m);
  });
  if (blds.length) {
    const boxes = many(up(new THREE.BoxGeometry(1, 1, 1)), SCENERY_COLOURS.building, blds.length);
    const Y = new THREE.Vector3(0, 1, 0);
    blds.forEach(([x, y, z, len, wid, angle, h], i) => {
      m.compose(p.set(x, y, z), q.setFromAxisAngle(Y, angle), k.set(len, h, wid));
      boxes.setMatrixAt(i, m);
    });
  }
}

function placeCamera(scs, groups) {
  const box = new THREE.Box3();
  scs.forEach((sc, i) => {
    const off = groups[i].position;
    for (const a of sc.centreline) box.expandByPoint(new THREE.Vector3(a[0] + off.x, a[1], a[2] + off.z));
  });
  const c = box.getCenter(new THREE.Vector3());
  const size = box.getSize(new THREE.Vector3());
  const r = Math.max(size.x, size.z) * 0.7 + 200;
  v3.camera.position.set(c.x - r * 0.3, c.y + r * 0.8, c.z + r * 0.9);
  v3.controls.target.copy(c);
  v3.controls.update();
}

// driving, a click on a corner's label (or its strip on the road) hands the call to whoever listens (Pacenotes opens it
// to change)
function pickCall(e) {
  if (!v3.drive.on || !v3.notes.group || !window.viewer3d.onCall) return;
  const r = v3.renderer.domElement.getBoundingClientRect();
  const ndc = new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  const ray = new THREE.Raycaster();
  ray.layers.enable(2); // the labels
  ray.setFromCamera(ndc, v3.camera);
  const objs = v3.notes.group.children.filter((o) => o.userData.call && o.visible !== false && (o.isSprite || o.layers.isEnabled(0)));
  const hit = ray.intersectObjects(objs, false)[0];
  if (hit) window.viewer3d.onCall(hit.object.userData.call);
}

// the ground (or a tree, a building) under the cursor: the first mesh a ray from the camera meets, or null
function groundAt(e) {
  const r = v3.renderer.domElement.getBoundingClientRect();
  const ndc = new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  const ray = new THREE.Raycaster();
  ray.setFromCamera(ndc, v3.camera);
  return ray.intersectObjects(v3.root.children, true).find((h) => h.object.isMesh && h.object.visible) || null;
}

// turning (left drag) goes around the spot clicked, not the orbit centre (#276): the camera and the centre turn about
// it together, so it stays under the cursor and nothing jumps. Left and right turn about the vertical, up and down
// about the camera's own horizontal axis (tilting the view where the camera stood instead felt wrong: the spot slid
// away). Held at the limits, not dropped there: never looking up at the sky nor past straight down (the orbit's), never
// under the spot. Off the ground (the sky) the orbit turns as before.
const PIVOT_SPEED = 2 * Math.PI; // radians for a drag the canvas's height (OrbitControls' rotateSpeed 1)
const pivot = { at: null, x: 0, y: 0, id: null };
function wirePivot(canvas) {
  canvas.addEventListener(
    "pointerdown",
    (e) => {
      // the left button alone turns (with Ctrl, Shift or Meta the orbit pans)
      if (e.button !== 0 || e.ctrlKey || e.shiftKey || e.metaKey || !v3.root || v3.drive.on || !v3.controls.enabled) return;
      const hit = groundAt(e);
      if (!hit) return;
      Object.assign(pivot, { at: hit.point.clone(), x: e.clientX, y: e.clientY, id: e.pointerId });
      v3.controls.enableRotate = false; // this drag is ours
      canvas.setPointerCapture(e.pointerId); // off the canvas too
    },
    { capture: true } // before the orbit's own handler
  );
  canvas.addEventListener("pointermove", (e) => {
    if (!pivot.at || e.pointerId !== pivot.id) return;
    const h = canvas.clientHeight || 1;
    turnAbout(pivot.at, (-PIVOT_SPEED * (e.clientX - pivot.x)) / h, (-PIVOT_SPEED * (e.clientY - pivot.y)) / h);
    pivot.x = e.clientX;
    pivot.y = e.clientY;
  });
  const end = (e) => {
    if (e.pointerId !== pivot.id) return;
    // the orbit centre ahead, as far as the spot turned about (on the line of sight: nothing moves): the wheel then
    // zooms as fast as near what was looked at (the ground in the middle of a low view can be kilometres away)
    const cam = v3.camera.position;
    const fwd = new THREE.Vector3(0, 0, -1).applyQuaternion(v3.camera.quaternion);
    v3.controls.target.copy(cam).addScaledVector(fwd, cam.distanceTo(pivot.at));
    v3.controls.update();
    pivot.at = pivot.id = null;
    v3.controls.enableRotate = true;
  };
  canvas.addEventListener("pointerup", end);
  canvas.addEventListener("pointercancel", end);
  // the wheel: the orbit centre first on the line of sight, as far as the ground under the cursor (nothing moves), so
  // each step is a share of the way to what the cursor is on, never past it into the ground; the ray once in a while
  // (a wheel sends many events)
  let asked = 0;
  canvas.addEventListener(
    "wheel",
    (e) => {
      if (!v3.root || v3.drive.on || !v3.controls.enabled || e.timeStamp - asked < 120) return;
      asked = e.timeStamp;
      const hit = groundAt(e);
      if (!hit) return;
      const cam = v3.camera.position;
      const fwd = new THREE.Vector3(0, 0, -1).applyQuaternion(v3.camera.quaternion);
      v3.controls.target.copy(cam).addScaledVector(fwd, cam.distanceTo(hit.point));
    },
    { capture: true, passive: true } // before the orbit's own zoom
  );
}
// the camera and the orbit centre turned about p: about the vertical (yaw), then about the camera's horizontal axis
// (pitch), the pitch held to the limits: looking a little down at least, straight down at most, the camera above p
const TILT_MIN = Math.asin(0.02), // radians below the horizon at least (the orbit's maxPolarAngle: not up at the sky)
  TILT_MAX = Math.asin(0.9995); // ... and at most (not past straight down)
function turnAbout(p, yaw, pitch) {
  const cam = v3.camera,
    tgt = v3.controls.target;
  const turn = (q) => {
    cam.position.sub(p).applyQuaternion(q).add(p);
    tgt.sub(p).applyQuaternion(q).add(p);
    cam.quaternion.premultiply(q);
  };
  turn(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), yaw));
  // a turn about a horizontal axis tilts the view by as much: the tilt wanted, held to the limits
  const fwd = new THREE.Vector3(0, 0, -1).applyQuaternion(cam.quaternion);
  const now = Math.asin(Math.max(-1, Math.min(1, -fwd.y)));
  let a = now - Math.max(TILT_MIN, Math.min(TILT_MAX, now - pitch));
  const right = new THREE.Vector3(1, 0, 0).applyQuaternion(cam.quaternion);
  const above = (ang) => cam.position.clone().sub(p).applyQuaternion(new THREE.Quaternion().setFromAxisAngle(right, ang)).y > 0.5;
  for (let k = 0; k < 8 && a && !above(a); k++) a /= 2; // not under the spot: as far as there is room
  if (above(a)) turn(new THREE.Quaternion().setFromAxisAngle(right, a));
  v3.controls.update();
}

// a double click puts the orbit centre on the ground there
function focusAt(e) {
  if (!v3.root || v3.drive.on) return;
  const hit = groundAt(e);
  if (!hit) return;
  const shift = hit.point.clone().sub(v3.controls.target);
  v3.controls.target.add(shift);
  v3.camera.position.add(shift.multiplyScalar(0.6));
  v3.controls.update();
}

// --- the minimap: the scene from above around the car, turning with it (the way ahead up), in a corner ---
// R: half its width (m), changed with the mouse wheel over it (kept)
const MM = { on: localStorage.getItem("acrmg.minimap") !== "0", R: +localStorage.getItem("acrmg.minimap.r") || 180, cam: null, car: null, size: 220 };
const MM_R = [40, 1500]; // m: the closest and the widest
function minimapZoom(factor) {
  MM.R = Math.min(MM_R[1], Math.max(MM_R[0], MM.R * factor));
  localStorage.setItem("acrmg.minimap.r", String(Math.round(MM.R)));
  Object.assign(MM.cam, { left: -MM.R, right: MM.R, top: MM.R, bottom: -MM.R });
  MM.cam.updateProjectionMatrix();
  // the car's arrow keeps its size on the screen
  if (MM.car) MM.car.scale.setScalar(MM.R / 180);
}
function initMinimap() {
  MM.cam = new THREE.OrthographicCamera(-MM.R, MM.R, MM.R, -MM.R, 1, 6000);
  MM.cam.layers.enable(1);
  const tri = new THREE.Shape([new THREE.Vector2(0, 11), new THREE.Vector2(-7, -8), new THREE.Vector2(0, -4), new THREE.Vector2(7, -8)]);
  const g = new THREE.ShapeGeometry(tri);
  g.rotateX(-Math.PI / 2); // flat, the tip towards -z
  // the car: a red arrow with a white edge, big enough to see at this scale
  MM.car = new THREE.Group();
  for (const [color, k, order] of [[0xffffff, 2.7, 10], [0xff2a2a, 2, 11]]) {
    const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color, depthTest: false }));
    m.scale.setScalar(k);
    m.position.y = order - 10; // the red one over the white one
    m.layers.set(1);
    m.renderOrder = order;
    MM.car.add(m);
  }
  v3.scene.add(MM.car);
  minimapZoom(1);
  document.getElementById("v3-minimap").addEventListener(
    "wheel",
    (e) => {
      e.preventDefault();
      minimapZoom(e.deltaY > 0 ? 1.2 : 1 / 1.2);
    },
    { passive: false }
  );
  document.getElementById("v3-minimap").onclick = (e) => {
    // a click goes there: the point under it, on the road near it
    const r = e.currentTarget.getBoundingClientRect();
    const ndc = new THREE.Vector3(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1, 0).unproject(MM.cam);
    const s = project([ndc.x, ndc.z], v3.drive.s, MM.R * 1.6);
    v3.drive.s = s;
    v3.drive.v = 0;
    placeDriver();
    catchUp();
  };
}
function drawMinimap() {
  const s = v3.drive.s;
  const p = pointAt(s);
  const d = pointAt(s + 10).sub(pointAt(s - 10));
  const len = Math.hypot(d.x, d.z) || 1;
  const fx = d.x / len,
    fz = d.z / len;
  // the car low in the square: more of the way ahead shows
  const cx = p.x + fx * MM.R * 0.45,
    cz = p.z + fz * MM.R * 0.45;
  MM.cam.position.set(cx, p.y + 2500, cz);
  MM.cam.up.set(fx, 0, fz);
  MM.cam.lookAt(cx, p.y, cz);
  MM.car.position.set(p.x, p.y + 6, p.z);
  MM.car.rotation.y = Math.atan2(-fx, -fz);
  const r = v3.renderer;
  const w = v3.box.clientWidth,
    S = MM.size;
  const x = w - S - 14,
    y = 72; // from the bottom: above the bar
  r.setScissorTest(true);
  r.setScissor(x, y, S, S);
  r.setViewport(x, y, S, S);
  const fog = v3.scene.fog;
  v3.scene.fog = null;
  r.render(v3.scene, MM.cam);
  v3.scene.fog = fog;
  r.setScissorTest(false);
  r.setViewport(0, 0, w, v3.box.clientHeight);
}
function showMinimap() {
  const frame = document.getElementById("v3-minimap");
  frame.hidden = !(v3.drive.on && MM.on);
  frame.style.width = frame.style.height = `${MM.size}px`;
  const b = document.getElementById("v3-mm");
  b.classList.toggle("on", MM.on);
  b.title = t(MM.on ? "map.v3.minimap.on" : "map.v3.minimap.off");
}

// --- driving along the centre line ---
function pointAt(s) {
  const { pts, s: d } = v3.line;
  s = Math.max(0, Math.min(d[d.length - 1], s));
  let i = d.findIndex((x) => x >= s);
  if (i <= 0) return pts[0].clone();
  const t = (s - d[i - 1]) / (d[i] - d[i - 1] || 1);
  return pts[i - 1].clone().lerp(pts[i], t);
}
function placeDriver() {
  const p = pointAt(v3.drive.s).add(new THREE.Vector3(0, EYE, 0));
  const q = pointAt(v3.drive.s + AHEAD).add(new THREE.Vector3(0, EYE * 0.7, 0));
  v3.camera.position.copy(p);
  v3.camera.lookAt(q);
  hud();
}
// whether the stage can be played: driving, and orbiting in Pacenotes (a car on the road, the calls read); in the other
// steps' 3D view the mouse alone moves the view (#277)
const plays = () => !!v3.line && (v3.drive.on || document.body.classList.contains("notes-drive"));
// the playback bar and the car, where it can
function showPlayer() {
  document.getElementById("v3-bar").hidden = !plays();
  showCards();
  drawCar();
}
// the car: a low-poly rally hatchback, opaque and flat-shaded, a hatchback's proportions and not any maker's design.
// Drawn from side profiles (along the car, up) drawn out to a width, the nose along +z, the ground at y = 0; sizes in
// metres. The profiles' positions along the car are on a 4.08 m drawing (-2.04 the rear bumper), scaled to its length.
const CAR = {
  length: 3.57, wheelbase: 2.23, width: 1.68,
  belt: 1.02, beltRise: 0.04, roof: 1.49, roofDrop: 0.05, glassTaper: 0.02, roofBack: -1.6, screen: 1.07,
  nose: 0.65, wheel: 0.345, wheelSides: 20, flare: 0.095,
  archBand: 0.11, archGap: 0.105, archSides: 24, archFoot: -0.12, archFlat: 0.98, archCorner: 0.24,
  spoilerLen: 0.23, spoilerAngle: 6,
  diffLen: 0.21, diffAngle: 6, diffWidth: 1.34, diffFins: 4, diffFinH: 0.04,
  lipOut: 0.115, lipH: 0.045, lipWidth: 1.81,
  wingText: "ACRMG", wingTextSize: 0.94, wingTextX: 0.01, wingHeight: 0.18, wingSpan: 1.65, wingZ: -0.2, wingChord: 0.35, wingAngle: -10,
  mirrorW: 0.205, mirrorH: 0.075, mirrorZ: 0.39, mirrorY: 0.13, mirrorAngle: 1, mirrorDepth: 0.1, mirrorNose: 11, mirrorNoseV: -2,
  headW: 0.33, headH: 0.02, tailW: 0.05, tailH: 0.3, tailY: 0.86, tailIn: 0.09, podLamps: 4, podSize: 0.035,
  scoopZ: 0, scoopLen: 0.45, scoopH: 0.07, scoopW: 0.45,
  paint: 0x6382b4, glass: 0x16222c, trim: 0x0c0c0c, rim: 0x9aa0a6,
};
function makeCar() {
  const P = CAR;
  const g = new THREE.Group();
  const k = P.length / 4.08, hw = P.width / 2, r = P.wheel, wz = P.wheelbase / 2, rad = Math.PI / 180;
  const mat = (color) => new THREE.MeshLambertMaterial({ color, flatShading: true });
  const paint = mat(P.paint), glass = mat(P.glass), dark = mat(P.trim), rim = mat(P.rim), mirrorGlass = mat(0x050505);
  const lamp = new THREE.MeshBasicMaterial({ color: 0xfff4d0 }); // lit, as at dusk
  const tail = new THREE.MeshBasicMaterial({ color: 0xff2a1a });
  // a profile drawn out to a width, centred; narrow, if given, scales the width by the position along the car
  const side = (pts, width, m, x = 0, s = k, narrow = null) => {
    const geo = new THREE.ExtrudeGeometry(new THREE.Shape(pts.map(([a, y]) => new THREE.Vector2(a * s, y))), { depth: width, bevelEnabled: false });
    geo.translate(0, 0, -width / 2);
    if (narrow) {
      const pos = geo.attributes.position;
      for (let i = 0; i < pos.count; i++) pos.setZ(i, pos.getZ(i) * narrow(pos.getX(i)));
      geo.computeVertexNormals();
    }
    const mesh = new THREE.Mesh(geo, m);
    mesh.rotation.y = -Math.PI / 2; // its length along +z
    mesh.position.x = x;
    g.add(mesh);
  };
  const box = (w, h, d, m, x, y, z, rx = 0) => {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m);
    mesh.position.set(x, y, z * k);
    mesh.rotation.x = rx;
    g.add(mesh);
    return mesh;
  };
  // the window line: the belt rising to the back, the roof dropping; the glasshouse narrowing to the back
  const bf = P.belt - P.beltRise / 2, br = P.belt + P.beltRise / 2, rf = P.roof, rr = P.roof - P.roofDrop;
  const roofAt = (a) => rr + ((rf - rr) * (a - P.roofBack)) / (0.02 - P.roofBack);
  const gFront = P.screen * k, gBack = -1.98 * k;
  const taper = (x) => 1 - P.glassTaper * Math.min(1, Math.max(0, (gFront - x) / (gFront - gBack)));
  // the rear underside: flat to zh, then rising along the diffuser to the bumper's end
  const zh = Math.min(-1.0, -2.08 + P.diffLen / k), rise = Math.min(0.36, P.diffLen * Math.tan(P.diffAngle * rad));
  const yAt = (a) => (a >= zh ? 0.2 : 0.2 + (rise * (zh - a)) / (zh + 2.08));
  // the body to the belt line, the bonnet sloping to a blunt nose
  side([[zh, 0.2], [-2.06, yAt(-2.06)], [-2.06, 0.58], [-2.0, br], [P.screen, bf], [1.8, (bf + P.nose) / 2], [2.04, P.nose], [2.06, 0.34], [1.92, 0.2]], P.width, paint);
  // a dark sill between the wheels, the bumpers' lower edge, the floor
  const sill = Math.max(0.05, (wz - r - 0.1) / k);
  side([[-sill, 0.2], [-sill, 0.36], [sill, 0.36], [sill, 0.2]], P.width + 0.02, dark);
  const rear = [[-2.08, yAt(-2.08)], [-2.08, 0.4], [-1.86, 0.4], [-1.86, yAt(-1.86)]];
  if (zh > -2.08 && zh < -1.86) rear.push([zh, 0.2]);
  if (yAt(-2.08) < 0.39) side(rear, P.width + 0.02, dark);
  side([[1.86, 0.2], [1.86, 0.4], [2.08, 0.4], [2.07, 0.2]], P.width + 0.02, dark);
  const floor = new THREE.Mesh(new THREE.BoxGeometry(P.width, 0.02, (2.04 - zh) * k), dark);
  floor.position.set(0, 0.19, ((2.04 + zh) / 2) * k);
  g.add(floor);
  // the glasshouse and the roof over it, in the body's colour
  side([[-1.98, br - 0.01], [P.roofBack - 0.14, rr - 0.06], [P.roofBack, rr], [0.02, rf], [P.screen, bf + 0.01]], P.width - 0.32, glass, 0, k, taper);
  side([[P.roofBack - 0.02, rr - 0.01], [P.roofBack + 0.03, rr + 0.03], [-0.02, rf + 0.03], [0.04, rf - 0.01]], P.width - 0.42, paint, 0, k, taper);
  // a roof scoop, open forward
  {
    const f = P.scoopZ, back = f - P.scoopLen / k, top = roofAt(f) + 0.03;
    side([[back, roofAt(back) + 0.03], [f - 0.02, top + P.scoopH], [f, top]], P.scoopW, paint);
    box(P.scoopW * 0.8, P.scoopH * 0.6, 0.01, dark, 0, top + P.scoopH * 0.5, f - 0.005);
  }
  // the arches: round over the front half, a box over the back with its corner rounded; the opening round
  const arch = (z) => {
    const n = P.archSides, ri = r + P.archGap, ro = ri + P.archBand, fy = r + P.archFoot, h = P.archFlat;
    const at = (radius, i, m) => { const a = (i / m) * Math.PI; return [z + radius * Math.cos(a), r + radius * Math.sin(a) * h]; };
    const half = Math.max(1, Math.round(n / 2)), top = r + ro * h, c = Math.min(P.archCorner, ro * 0.95, top - fy - 0.01);
    const pts = [[z + ro, fy]];
    for (let i = 0; i <= half; i++) pts.push(at(ro, i, half * 2));
    for (let i = 0; i <= half; i++) {
      const a = Math.PI / 2 + (i / half) * (Math.PI / 2);
      pts.push([z - ro + c + c * Math.cos(a), top - c + c * Math.sin(a)]);
    }
    pts.push([z - ro, fy], [z - ri, fy]);
    for (let i = n; i >= 0; i--) pts.push(at(ri, i, n));
    pts.push([z + ri, fy]);
    return pts;
  };
  const ax = hw - 0.01 + P.flare / 2;
  for (const z of [-wz, wz]) for (const s of [-1, 1]) side(arch(z), P.flare, paint, s * ax, 1);
  // a spoiler off the roof's back edge, its trailing edge up a little
  const spoiler = new THREE.Mesh(new THREE.BoxGeometry((P.width - 0.4) * taper(P.roofBack * k), 0.04, P.spoilerLen).translate(0, 0, -P.spoilerLen / 2), dark);
  spoiler.position.set(0, rr + 0.02, P.roofBack * k);
  spoiler.rotation.x = P.spoilerAngle * rad;
  g.add(spoiler);
  // a diffuser under the rear bumper, its back raised, with fins under it
  const diff = new THREE.Mesh(new THREE.BoxGeometry(P.diffWidth, 0.02, P.diffLen).translate(0, 0, -P.diffLen / 2), dark);
  diff.position.set(0, 0.2, -2.08 * k + P.diffLen);
  diff.rotation.x = P.diffAngle * rad;
  for (let i = 0; i < P.diffFins; i++) {
    const fin = new THREE.Mesh(new THREE.BoxGeometry(0.02, P.diffFinH, P.diffLen).translate(0, -P.diffFinH / 2, -P.diffLen / 2), dark);
    fin.position.x = (i / (P.diffFins - 1) - 0.5) * (P.diffWidth - 0.1);
    diff.add(fin);
  }
  g.add(diff);
  // a lip under the front bumper
  const lipD = 0.3 + P.lipOut;
  const lip = new THREE.Mesh(new THREE.BoxGeometry(P.lipWidth, P.lipH, lipD), dark);
  lip.position.set(0, 0.2 - P.lipH / 2, 2.07 * k + P.lipOut - lipD / 2);
  g.add(lip);
  // the rear wing on two stands, with end plates, the project's name on it
  {
    const y = rr + P.wingHeight, z = P.roofBack - 0.06 + P.wingZ / k, tilt = -P.wingAngle * rad;
    const wing = box(P.wingSpan, 0.05, P.wingChord, dark, 0, y, z, tilt);
    for (const s of [-1, 1]) {
      box(0.05, P.wingHeight, 0.1, dark, s * 0.4, rr + P.wingHeight / 2, z + 0.08);
      box(0.03, 0.14, P.wingChord + 0.04, dark, (s * P.wingSpan) / 2, y, z, tilt);
    }
    wing.add(wingLabel(P));
  }
  // headlights along the nose's slope, a dark grille, a pod of small lamps on the bumper
  for (const s of [-1, 1]) box(P.headW, P.headH, 0.12, lamp, s * (hw - 0.29), P.nose + 0.08, 1.94, 0.6);
  box(1.0, 0.16, 0.04, dark, 0, 0.52, 2.06);
  for (let i = 0; i < P.podLamps; i++) {
    const l = new THREE.Mesh(new THREE.CylinderGeometry(P.podSize, P.podSize, 0.05, 8), lamp);
    l.rotation.x = Math.PI / 2;
    l.position.set((i - (P.podLamps - 1) / 2) * 0.24, 0.52, 2.09 * k);
    g.add(l);
  }
  for (const s of [-1, 1]) {
    // tail lights
    box(P.tailW, P.tailH, 0.04, tail, s * (hw - P.tailIn - P.tailW / 2), P.tailY, -2.03);
    // mirrors: a painted housing, its front cut back toward the outer end and the bottom, the glass black
    const mg = new THREE.BoxGeometry(P.mirrorW, P.mirrorH, P.mirrorDepth);
    const pos = mg.attributes.position, sweep = Math.tan(P.mirrorNose * rad), tv = Math.tan(Math.abs(P.mirrorNoseV) * rad);
    for (let i = 0; i < pos.count; i++)
      if (pos.getZ(i) > 0) {
        const out = s * pos.getX(i) + P.mirrorW / 2;
        const up = P.mirrorNoseV >= 0 ? pos.getY(i) + P.mirrorH / 2 : P.mirrorH / 2 - pos.getY(i);
        pos.setZ(i, Math.max(-P.mirrorDepth / 2 + 0.005, pos.getZ(i) - out * sweep - up * tv));
      }
    mg.computeVertexNormals();
    const m = new THREE.Mesh(mg, [paint, paint, paint, paint, paint, mirrorGlass]); // box faces +x, -x, +y, -y, +z, -z
    m.position.set(s * hw, bf + P.mirrorY, P.mirrorZ * k);
    m.rotation.y = s * P.mirrorAngle * rad;
    g.add(m);
  }
  // wheels, flush with the arches
  const wx = ax + P.flare / 2 - 0.12;
  for (const x of [-wx, wx])
    for (const z of [-wz, wz])
      for (const [radius, width, m] of [[r, 0.24, dark], [r * 0.6, 0.25, rim]]) {
        const w = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, width, P.wheelSides), m);
        w.rotation.z = Math.PI / 2;
        w.position.set(x, r, z);
        g.add(w);
      }
  return g;
}
// the name on the wing's top, read from the front, upright in the app's Barlow Bold (drawn again once the font has loaded)
function wingLabel(P) {
  const cv = document.createElement("canvas");
  cv.width = 1024;
  cv.height = Math.round((1024 * P.wingChord) / P.wingSpan);
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  const draw = () => {
    const c = cv.getContext("2d");
    c.clearRect(0, 0, cv.width, cv.height);
    let size = cv.height * P.wingTextSize;
    c.font = `bold ${size}px AcrmgBarlow, sans-serif`;
    const w = c.measureText(P.wingText).width;
    if (w > cv.width * 0.9) {
      size *= (cv.width * 0.9) / w;
      c.font = `bold ${size}px AcrmgBarlow, sans-serif`;
    }
    c.fillStyle = "#ffffff";
    c.textAlign = "center";
    c.textBaseline = "middle";
    c.fillText(P.wingText, cv.width * (0.5 + P.wingTextX), cv.height / 2 + size * 0.04);
    tex.needsUpdate = true;
  };
  draw();
  if (![...document.fonts].some((f) => f.family === "AcrmgBarlow")) {
    const font = new FontFace("AcrmgBarlow", "url(vendor/barlow/Barlow-Bold.ttf)", { weight: "bold" });
    document.fonts.add(font);
    font.load().then(draw, () => {});
  } else document.fonts.load("bold 10px AcrmgBarlow").then(draw, () => {});
  const geo = new THREE.PlaneGeometry(P.wingSpan * 0.96, P.wingChord * 0.9).rotateX(-Math.PI / 2);
  const label = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false }));
  label.position.y = 0.026;
  return label;
}
// the car on the road while orbiting in Pacenotes, an arrow over it that keeps its size: the car itself is a dot from afar
function drawCar() {
  if (v3.tv) return; // film() places it
  const on = plays() && !v3.drive.on;
  if (!on) {
    if (v3.car) v3.car.visible = v3.car.userData.arrow.visible = false;
    return;
  }
  ownCar();
  const arrow = v3.car.userData.arrow;
  const p = carAt(v3.drive.s);
  v3.car.visible = arrow.visible = true;
  v3.car.position.copy(p);
  v3.car.lookAt(carAt(v3.drive.s + 4));
  arrow.position.copy(p).add(new THREE.Vector3(0, 2.2, 0));
  arrow.quaternion.copy(v3.camera.quaternion); // down on the screen, from above too
  arrow.scale.setScalar(Math.max(1, v3.camera.position.distanceTo(p) / 35));
}
// the scene's car and its arrow, made when first needed
function ownCar() {
  if (!v3.car) {
    v3.car = makeCar();
    const arrow = new THREE.Mesh(
      new THREE.ConeGeometry(0.5, 1.2, 20).rotateX(Math.PI).translate(0, 0.6, 0), // its tip at the origin
      new THREE.MeshBasicMaterial({ color: 0xff5a1f, depthTest: false, transparent: true, opacity: 0.9 })
    );
    arrow.renderOrder = 20; // over the trees
    v3.car.userData.arrow = arrow;
    v3.root.add(v3.car, arrow);
  }
}
// Cameras: the car seen from a replay camera, the lens zoomed on it as the game does (the car about the same size at any
// distance, within the lens's ends). null: the view as it was before
function tv(shot) {
  v3.tv = shot;
  if (shot || !v3.orbit) return;
  v3.camera.fov = v3.orbit.fov;
  v3.camera.updateProjectionMatrix();
  v3.camera.position.copy(v3.orbit.at);
  v3.controls.target.copy(v3.orbit.to);
  v3.orbit = null;
  v3.controls.enabled = !v3.drive.on;
  v3.controls.update();
  if (v3.notes.group) v3.notes.group.visible = true;
  drawCar();
}
function film() {
  const { camera, car, ahead } = v3.tv;
  if (!v3.orbit) v3.orbit = { at: v3.camera.position.clone(), to: v3.controls.target.clone(), fov: v3.camera.fov };
  v3.controls.enabled = false;
  if (v3.notes.group) v3.notes.group.visible = false;
  const at = new THREE.Vector3(...car);
  ownCar();
  v3.car.visible = true;
  v3.car.userData.arrow.visible = false;
  v3.car.position.copy(at);
  v3.car.lookAt(new THREE.Vector3(...ahead));
  v3.camera.position.set(...camera);
  at.y += LENS.car;
  v3.camera.lookAt(at);
  const focal = Math.max(LENS.min, Math.min(LENS.max, (LENS.sensor * v3.camera.position.distanceTo(at)) / LENS.frame));
  v3.camera.fov = THREE.MathUtils.radToDeg(2 * Math.atan(LENS.sensor / 2 / focal / v3.camera.aspect)); // the sensor's width across the view
  v3.camera.updateProjectionMatrix();
}
const carAt = (s) => pointAt(s).add(new THREE.Vector3(0, -0.15, 0)); // on the road (the line is lifted a little)
// orbiting while it plays: the view goes along with the car, as turned, zoomed and moved by the mouse (a drag under way
// goes on around its spot, which goes along too)
function rideAlong(from) {
  const d = carAt(v3.drive.s).sub(from);
  v3.controls.target.add(d);
  v3.camera.position.add(d);
  if (pivot.at) pivot.at.add(d);
  hud();
}
// the car near enough and in the view to follow it from there
function carInView() {
  const p = carAt(v3.drive.s);
  if (v3.camera.position.distanceTo(p) > 600) return false;
  v3.camera.updateMatrixWorld();
  const n = p.project(v3.camera);
  return Math.abs(n.x) < 0.9 && Math.abs(n.y) < 0.9 && n.z < 1;
}
// where the car is: the driver's seat (Drive); orbiting, the view taken to that point of the road when asked (a call
// picked in Pacenotes, the slider, back from driving)
function placeCar(follow = true) {
  if (!v3.line) return;
  if (v3.drive.on) return placeDriver();
  const p = carAt(v3.drive.s);
  if (v3.controls && follow) {
    const d = p.clone().sub(v3.controls.target);
    v3.controls.target.add(d);
    v3.camera.position.add(d);
  }
  hud();
}
// the bar, the timeline, the labels and the cards, where the car is
function hud() {
  if (window.viewer3d.onMove) window.viewer3d.onMove(v3.drive.s - (v3.notes.shift || 0)); // the timeline follows
  document.getElementById("v3-pos").value = Math.round(v3.drive.s);
  const kmh = v3.drive.playing ? ` · ${Math.round(v3.drive.v * 3.6)} km/h` : "";
  const total = v3.line.s[v3.line.s.length - 1] / 1000;
  document.getElementById("v3-km").textContent = `${(v3.drive.s / 1000).toFixed(2)} / ${total.toFixed(2)} km${kmh}`;
  // the labels of the corners ahead along the road (25 .. LABEL_AHEAD m): close by one would fill the view, the ones
  // further on or passed are clutter
  if (v3.notes.group && v3.drive.on)
    for (const o of v3.notes.group.children) {
      if (!o.isSprite) continue;
      const d = o.userData.s - v3.drive.s;
      o.visible = d > 25 && d < LABEL_AHEAD;
    }
  showCards();
}
function showDriveButton() {
  const b = document.getElementById("v3-mode-drive");
  b.disabled = v3.many || !!v3.noDrive;
  b.title = v3.noDrive || t("map.v3.drive.title");
}
// no drive, with why (the button's tip); "": the drive again. Driving, it goes back to orbiting
function blockDrive(why) {
  v3.noDrive = why || "";
  showDriveButton();
  if (v3.noDrive && v3.drive.on) setDrive(false);
}
function setDrive(on) {
  v3.drive.on = on && !!v3.line && !v3.noDrive;
  if (v3.controls) v3.controls.enabled = !v3.drive.on;
  document.getElementById("v3-mode-orbit").classList.toggle("on", !v3.drive.on);
  document.getElementById("v3-mode-drive").classList.toggle("on", v3.drive.on);
  showPlayer();
  document.getElementById("v3-mm").hidden = !v3.drive.on;
  if (window.viewer3d && window.viewer3d.onMode) window.viewer3d.onMode(v3.drive.on ? "drive" : "3d");
  showMinimap();
  if (v3.drive.on) placeDriver();
  else {
    if (v3.count) stopCountdown();
    showCards();
    if (v3.notes.group) for (const o of v3.notes.group.children) if (o.isSprite) o.visible = true;
    if (!plays()) setPlaying(false); // Pacenotes: it plays on, seen from outside
    if (v3.line && v3.controls) {
      v3.controls.target.copy(pointAt(v3.drive.s));
      v3.camera.position.copy(v3.controls.target).add(new THREE.Vector3(-60, 80, 60));
      v3.controls.update();
      placeCar();
    }
  }
}
// Play: from the start line, a countdown first if wanted (3, 2, 1, GO); Pause during it stops it
const COUNT_KEY = "acrmg.countdown";
function togglePlay() {
  if (v3.count) return stopCountdown();
  if (v3.drive.playing) return setPlaying(false);
  // at a variant's end (Pacenotes, its road on the full stage's line): from its start again
  if (v3.endS != null && v3.drive.s >= v3.endS - 3) v3.drive.s = v3.startS ?? 0;
  // on the start line, or before it (the stage's start, the run-up): to the line, count down, go
  const atStart = v3.startS != null && v3.drive.s <= v3.startS + 5;
  if (atStart && localStorage.getItem(COUNT_KEY) !== "0") return startCountdown();
  setPlaying(true);
}
function startCountdown() {
  const box = document.getElementById("v3-count");
  v3.drive.s = v3.startS;
  v3.drive.v = 0;
  placeCar(!carInView()); // orbiting, the view stays as it is when the car is in it
  v3.count = -1; // counting (the timer follows)
  playIcon();
  const steps = ["3", "2", "1", "GO"];
  let k = 0;
  const show = () => {
    const t = steps[k];
    box.textContent = t;
    box.className = t === "GO" ? "go" : "";
    box.hidden = false;
    // the game's co-driver says only the go (its countdown recording is a longer one)
    if (v3.notes.voice) say(t === "GO" ? "go" : t, t === "GO" ? ["EventCountdownGo"] : []);
    if (t === "GO") {
      setTimeout(() => box.className === "go" && (box.hidden = true), 800);
      v3.count = null;
      setPlaying(true);
      return;
    }
    k++;
    v3.count = setTimeout(show, 1000);
  };
  show();
}
// over the finish line: FINISH on the screen, and the co-driver's "stop at the marshal"
function finished() {
  const box = document.getElementById("v3-count");
  box.textContent = "FINISH";
  box.className = "finish";
  box.hidden = false;
  setTimeout(() => box.className === "finish" && (box.hidden = true), 2500);
  if (v3.notes.voice) say("Stop at the marshal", ["StopAtMarshals"]);
}
function stopCountdown() {
  clearTimeout(v3.count);
  v3.count = null;
  document.getElementById("v3-count").hidden = true;
  setPlaying(false);
}


function setPlaying(on) {
  if (on && !v3.drive.on && !carInView()) placeCar(); // orbiting: to the car, when it is out of the view
  v3.drive.playing = on;
  playIcon();
  if (!on) return hush();
  v3.drive.v = 0;
  v3.notes.spoken = null;
  catchUp(); // the call ahead, if its read point is behind the car
}

// --- the speed the road allows (auto): from the bends' radius, braking before them and pulling away after ---
const A_LAT = 6.5; // m/s² in a bend
const A_BRAKE = 7; // m/s²
const A_GO = 3.2; // m/s²
const V_TOP = 150 / 3.6;
function speedProfile({ pts, s }) {
  const n = pts.length;
  const v = new Float64Array(n).fill(V_TOP);
  const k = 2; // the bend over the points either side (~ 20 m)
  for (let i = k; i < n - k; i++) {
    const a = pts[i - k],
      b = pts[i],
      c = pts[i + k];
    const ab = Math.hypot(b.x - a.x, b.z - a.z),
      bc = Math.hypot(c.x - b.x, c.z - b.z),
      ca = Math.hypot(a.x - c.x, a.z - c.z);
    const cross = Math.abs((b.x - a.x) * (c.z - a.z) - (b.z - a.z) * (c.x - a.x));
    const r = cross > 1e-6 ? (ab * bc * ca) / (2 * cross) : Infinity;
    v[i] = Math.min(V_TOP, Math.sqrt(A_LAT * r));
  }
  for (let i = n - 2; i >= 0; i--) v[i] = Math.min(v[i], Math.sqrt(v[i + 1] ** 2 + 2 * A_BRAKE * (s[i + 1] - s[i])));
  v[0] = Math.min(v[0], 8);
  for (let i = 1; i < n; i++) v[i] = Math.min(v[i], Math.sqrt(v[i - 1] ** 2 + 2 * A_GO * (s[i] - s[i - 1])));
  return v;
}
function speedAt(s) {
  const d = v3.line.s;
  let i = d.findIndex((x) => x >= s);
  if (i <= 0) return v3.profile[0];
  const t = (s - d[i - 1]) / (d[i] - d[i - 1] || 1);
  return v3.profile[i - 1] + (v3.profile[i] - v3.profile[i - 1]) * t;
}

// --- the co-driver's calls (Pacenotes): pacenote_view() with the places in the IR frame (x, z) ---
const SEV_COLORS = {
  1: "#d32f2f", 2: "#f4511e", 3: "#fb8c00", 4: "#fdd835", 5: "#9ccc65", 6: "#43a047",
  flat: "#2e7d32", kink: "#26a69a", square: "#5e35b1", hairpin: "#8e24aa", acute_hairpin: "#6a1b9a", open_hairpin: "#ba68c8",
  sudden: "#c62828", kinks: "#00897b", kinks_starting: "#00897b", left_right: "#0277bd", right_left: "#0277bd", chicane: "#0277bd", chicane_entry: "#0277bd",
};
// the arrow's turn, degrees
const SEV_TURN = { 6: 18, 5: 32, 4: 50, 3: 70, 2: 95, 1: 120, flat: 8, kink: 25, square: 90, hairpin: 165, acute_hairpin: 175, open_hairpin: 140, sudden: 80, kinks: 20, kinks_starting: 20, chicane: 45, chicane_entry: 45, left_right: 30, right_left: 30 };
// the grades as the calls carry them (pacenote_view: value -> [label, spoken "two {dir}", token, has a side])
const gradeOf = (s) => (v3.notes.view && v3.notes.view.grades && v3.notes.view.grades[s]) || [s, `${s} {dir}`, "", true];
const PM = { plus: ["+", "plus"], minus: ["-", "minus"] };
const pmOf = (c) => (c.modifiers || []).find((m) => PM[m]);
// the modifiers after the grade and its plus / minus (length, change, cut): [label, spoken, game tokens] each
const modsAfter = (c) =>
  (c.modifiers || []).filter((m) => !PM[m]).map((m) => (v3.notes.view && v3.notes.view.mods && v3.notes.view.mods[m]) || [m, m, [m]]);
const cutOf = (c) => {
  const cuts = (v3.notes.view && v3.notes.view.cuts) || {};
  const k = (c.modifiers || []).find((m) => cuts[m]);
  return k ? cuts[k] : null; // [label, spoken, game token]
};
// "2R-", "KinkL", "Kinks": the grade first, then the side, then plus / minus
const gradeLabel = (c) => {
  const g = gradeOf(c.severity);
  return `${g[0]}${g[3] ? (c.direction === "left" ? "L" : "R") : ""}${pmOf(c) ? PM[pmOf(c)][0] : ""}`;
};
const isTurn = (w) => !!(v3.notes.view && v3.notes.view.words && (v3.notes.view.words.TurnDetails || []).includes(w));
const turnWords = (c) => (c.extras || []).filter(isTurn);
const restWords = (c) => (c.extras || []).filter((w) => !isTurn(w));
const sevText = (c) => `${gradeOf(c.severity)[0]}${pmOf(c) ? PM[pmOf(c)][0] : ""}`;
const words = (w) => w.replace(/([a-z])([A-Z0-9])/g, "$1 $2").toLowerCase();
// a call of words alone (kind "note", no corner): its words in order
const noteWords = (c) => [...(c.pre || []), ...(c.extras || [])];

// the distance along the drive's line of a point (x, z): its nearest point, or with a hint (the distance it should be
// near) the nearest within win m of it: at a hairpin the other leg of the road is as near
function project([x, z], hint = null, win = 60) {
  const { pts, s } = v3.line;
  let best = hint ?? 0,
    bd = Infinity;
  for (let i = 1; i < pts.length; i++) {
    if (hint != null && (s[i] < hint - win || s[i - 1] > hint + win)) continue;
    const a = pts[i - 1],
      b = pts[i];
    const dx = b.x - a.x,
      dz = b.z - a.z;
    const L2 = dx * dx + dz * dz || 1;
    const t = Math.max(0, Math.min(1, ((x - a.x) * dx + (z - a.z) * dz) / L2));
    const d = (a.x + t * dx - x) ** 2 + (a.z + t * dz - z) ** 2;
    if (d < bd) [bd, best] = [d, s[i - 1] + t * (s[i] - s[i - 1])];
  }
  return best;
}

function setNotes(view) {
  const was = [v3.startS, v3.endS];
  v3.notes.view = view;
  applyNotes();
  // another variant's calls on the same line (no reload): the car to its start when it is outside its road
  if (!v3.line || !v3.root || (was[0] === v3.startS && was[1] === v3.endS)) return;
  const end = v3.endS ?? v3.line.s[v3.line.s.length - 1];
  if (v3.drive.s > end || (v3.startS != null && v3.drive.s < v3.startS - 100)) {
    if (v3.count) stopCountdown();
    setPlaying(false);
    v3.drive.s = v3.startS ?? 0;
    v3.drive.v = 0;
    placeCar();
  }
}

function applyNotes() {
  const N = v3.notes;
  if (N.group) {
    N.group.parent && N.group.parent.remove(N.group);
    N.group.traverse((o) => {
      if (o.geometry) o.geometry.dispose();
      // a mesh can have several (the car's mirrors: an array, whose .map is the array's own)
      for (const m of [].concat(o.material || [])) {
        if (m.map) m.map.dispose();
        m.dispose();
      }
    });
  }
  N.group = null;
  N.calls = [];
  N.groups = [];
  N.key = "";
  const view = N.view;
  if (!view || !view.calls || !v3.line || !v3.root || !(view.line_xz || []).length) {
    runOn(null);
    return showCards();
  }
  N.group = new THREE.Group();
  v3.root.add(N.group);
  // the calls' distances are along the line they come from (a point every 4 m in line_xz); the drive's line may start
  // elsewhere: the shift between the two, from points of the line (the median: hairpins and loops do not count)
  const lx = view.line_xz;
  const ir = v3.ir || {};
  const own = !!(view.variant && ir.drive && ir.drive === view.variant.name); // a variant built: its own road loaded
  let shift;
  if (own && ir.start != null) shift = ir.start - view.start_m; // its line runs the full stage's length: the start lines
  else {
    const shifts = [];
    for (let k = 0; k < lx.length; k += 10) shifts.push(project(lx[k]) - 4 * k);
    shifts.sort((a, b) => a - b);
    shift = shifts[Math.floor(shifts.length / 2)] || 0;
  }
  N.shift = shift; // the drive's distance = the calls' line distance + shift
  runOn(view, shift);
  // a reversed variant not built, on the full stage's line: its distances run the other way, no shift maps them; each
  // call at its nearest point instead
  const free = !!(view.variant && view.variant.reverse && !own);
  const near = (xz, m) => project(xz, m != null && !free ? m + shift : null);
  for (const c of view.calls) {
    const x = { c, read: c.read_xz ? near(c.read_xz, c.gate_distance) : null };
    if ((c.kind === "corner" || c.kind === "note") && c.coords_xz && c.coords_xz.length) {
      x.s0 = near(c.coords_xz[0], c.s0_m);
      x.s1 = near(c.coords_xz[c.coords_xz.length - 1], c.s1_m);
      if (x.s1 < x.s0) [x.s0, x.s1] = [x.s1, x.s0];
      const strip = ribbon(x.s0, x.s1, SEV_COLORS[c.severity] || "#90a4ae");
      strip.userData.call = c;
      N.group.add(strip);
      const wide = ribbon(x.s0, x.s1, SEV_COLORS[c.severity] || "#90a4ae", 5, 2, 3); // on the minimap
      wide.layers.set(1);
      wide.renderOrder = 5;
      N.group.add(wide);
      const label = sprite(c.kind === "note" ? noteWords(c).map(words).join(" ") : `${gradeLabel(c)}${cutOf(c) ? " " + cutOf(c)[0] : ""}`, SEV_COLORS[c.severity]);
      label.position.copy(pointAt(x.s0)).add(new THREE.Vector3(0, 3.2, 0));
      label.userData.s = x.s0;
      label.userData.call = c;
      label.layers.set(2);
      N.group.add(label);
    }
    N.calls.push(x);
  }
  // one call (number) is read at once: its corners and words, at the first one's read point
  const byCall = new Map();
  for (const x of N.calls) byCall.set(x.c.call, [...(byCall.get(x.c.call) || []), x]);
  N.groups = [...byCall.values()].map((xs) => {
    const corner = xs.find((x) => x.s0 != null);
    const read = xs.find((x) => x.read != null);
    const at = corner ? corner.s0 : read ? read.read : 0;
    return { xs, at, read: read ? Math.min(read.read, at) : at, end: Math.max(...xs.map((x) => x.s1 ?? x.read ?? at)) };
  });
  // the finish last: it is read 50 m before the line, which can come before the last corner starts; and passed only
  // once the corners before it are (its card stays after theirs)
  const isFin = (g) => (g.xs[0].c.kind === "finish" ? 1 : 0);
  N.groups.sort((a, b) => isFin(a) - isFin(b) || a.at - b.at);
  for (const g of N.groups) if (isFin(g)) g.end = Math.max(g.end, ...N.groups.map((o) => (isFin(o) ? -Infinity : o.end)));
  showCards();
}

// where the drive starts, finishes and stops: the IR's timing, or a forward variant's own (Pacenotes shows a variant's
// calls on the full stage's line: its start, finish and stop there, the calls' line distance + shift)
function runOn(view, shift = 0) {
  const ir = v3.ir || {};
  v3.startS = ir.start ?? null;
  v3.finishS = ir.finish ?? null;
  v3.endS = null;
  const own = view && view.variant && !view.variant.reverse && !ir.drive && ir.stage && view.stage_id === ir.stage;
  if (!own || !v3.line) return;
  const L = v3.line.s[v3.line.s.length - 1];
  const at = (m) => Math.max(0, Math.min(L, m + shift));
  v3.startS = at(view.start_m);
  v3.finishS = at(view.finish_m);
  // the end of its road, as its build cuts it (its finish or stop, the run-out after it): it stops there
  v3.endS = at(view.end_m ?? 4 * (view.line_xz.length - 1));
}

// a strip on the road over a corner, in its grade's colour
function ribbon(s0, s1, color, W = 0.7, step = 1, lift = 0.12) {
  const pos = [];
  const idx = [];
  for (let s = s0, k = 0; s <= s1 + 0.01; s += step, k++) {
    const p = pointAt(s);
    const d = pointAt(s + 0.5).sub(pointAt(s - 0.5));
    const len = Math.hypot(d.x, d.z) || 1;
    const nx = -d.z / len,
      nz = d.x / len;
    pos.push(p.x + nx * W, p.y + lift, p.z + nz * W, p.x - nx * W, p.y + lift, p.z - nz * W);
    if (k) idx.push(2 * k - 2, 2 * k - 1, 2 * k, 2 * k - 1, 2 * k + 1, 2 * k);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setIndex(idx);
  const m = new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.6, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -4, depthWrite: false });
  const mesh = new THREE.Mesh(g, m);
  mesh.renderOrder = 2;
  return mesh;
}

// a label over the road where a corner starts
function sprite(text, color) {
  const cv = document.createElement("canvas");
  cv.width = 256;
  cv.height = 128;
  const x = cv.getContext("2d");
  x.fillStyle = "rgba(20,24,28,0.82)";
  x.beginPath();
  x.roundRect(8, 8, 240, 112, 22);
  x.fill();
  x.fillStyle = color || "#fff";
  x.fillRect(8, 104, 240, 16);
  x.fillStyle = "#fff";
  x.font = "bold 72px sans-serif";
  const wide = x.measureText(text).width;
  if (wide > 224) x.font = `bold ${Math.max(24, Math.floor((72 * 224) / wide))}px sans-serif`; // long words: smaller
  x.textAlign = "center";
  x.textBaseline = "middle";
  x.fillText(text, 128, 58);
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex })); // hidden behind the terrain, as the road is
  s.scale.set(3.2, 1.6, 1);
  s.renderOrder = 3;
  return s;
}

// a roadbook arrow (SVG): up the stem, then turning left or right by the grade
function arrow(dir, sev) {
  const deg = SEV_TURN[sev] ?? 60;
  const th = (deg * Math.PI) / 180;
  const sg = dir === "left" ? -1 : 1;
  const R = 15,
    y0 = 54; // the stem goes up to y0, then turns on a circle of radius R by th
  const ax = 50 + sg * R * (1 - Math.cos(th)),
    ay = y0 - R * Math.sin(th);
  const ux = sg * Math.sin(th),
    uy = -Math.cos(th); // the way out
  const lead = deg > 120 ? 14 : 20;
  const ex = ax + ux * lead,
    ey = ay + uy * lead;
  const px = -uy,
    py = ux;
  const f = (v) => v.toFixed(1);
  const tip = [ex + ux * 11, ey + uy * 11],
    l = [ex + px * 9, ey + py * 9],
    r = [ex - px * 9, ey - py * 9];
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 100 100");
  svg.innerHTML =
    `<circle cx="50" cy="90" r="5" fill="currentColor"/>` +
    `<path d="M50 88 L50 ${y0} A${R} ${R} 0 0 ${sg > 0 ? 1 : 0} ${f(ax)} ${f(ay)} L${f(ex)} ${f(ey)}" fill="none" stroke="currentColor" stroke-width="8" stroke-linejoin="round" stroke-linecap="round"/>` +
    `<path d="M${tip.map(f).join(" ")} L${l.map(f).join(" ")} L${r.map(f).join(" ")} Z" fill="currentColor"/>`;
  return svg;
}

// the cards of the next calls, over the road (visual pacenotes); the one being read is lit
function showCards() {
  const box = document.getElementById("v3-notes");
  if (!box) return;
  const N = v3.notes;
  if (!plays() || !N.groups.length) {
    box.hidden = true;
    N.key = "";
    N.shown = null;
    return;
  }
  const s = v3.drive.s;
  // the call just passed stays on the left, faded (a right-click still opens it), then the next three
  const upcoming = N.groups.filter((g) => g.end > s - 2).slice(0, 3);
  const past = N.groups.filter((g) => g.end <= s - 2).pop();
  const next = past ? [past, ...upcoming] : upcoming;
  const key = next.map((g) => g.at).join(",");
  if (key !== N.key) {
    // one call passed: the row slides one card to the left (by the width of the card that goes)
    const passed = N.shown && N.shown.length && past && N.shown.includes(past) && N.shown[0] !== past;
    const gone = passed && box.firstElementChild ? box.firstElementChild.getBoundingClientRect().width + 10 : 0;
    N.key = key;
    N.shown = next;
    box.replaceChildren(...next.map((g) => makeCard(g.xs.map((x) => x.c))));
    N.align = true; // once shown
    if (gone) box.animate([{ transform: `translateX(calc(-50% + ${gone}px))` }, { transform: "translateX(-50%)" }], { duration: 380, easing: "ease-out" });
  }
  box.hidden = !next.length;
  if (N.align && !box.hidden) {
    N.align = false;
    alignLinks(box);
  }
  [...box.children].forEach((card, i) => {
    const g = next[i];
    const d = g.at - s;
    const isPast = g === past;
    card.classList.toggle("past", isPast);
    card.classList.toggle("next", g === upcoming[0]);
    card.classList.toggle("now", !isPast && g === upcoming[0] && s >= g.read); // the call being read
    card.lastChild.textContent = g === upcoming[0] && d > 0 ? `${Math.round(d)} m` : ""; // only the next call: how far
  });
}

// a card's leading → / + at the height of its corner (once the cards are laid out)
function alignLinks(root) {
  for (const link of root.querySelectorAll(".v3-lead-link")) {
    const call = link.parentElement.querySelector(".v3-call");
    if (call) link.style.top = `${call.offsetTop + call.offsetHeight / 2}px`;
  }
}

// one call's card (its corners as roadbook arrows, its words, the distance under them); also the map player's
// a corner's card in its grade's colour, as the game's visual notes paint them (its content black)
const CARD_COLORS = {
  flat: "#5fd32f", kink: "#5fd32f", kinks: "#5fd32f", kinks_starting: "#5fd32f", 6: "#4cc72b", 5: "#93d94a",
  4: "#f2e124", 3: "#f2a43c", 2: "#ef6f35", 1: "#ec3434", square: "#ec3b3b", sudden: "#ec3434",
  hairpin: "#c9343f", acute_hairpin: "#b32a35", open_hairpin: "#d7454f",
  left_right: "#f2a43c", right_left: "#f2a43c", chicane: "#f2a43c", chicane_entry: "#f2a43c",
}; // fmt: skip
// how the cards write a corner's words: null, the co-driver's words (BRAKE, AT JUNCTION); or the page's notation,
// {link(c), pre(c), grade(c), post(c)} giving HTML (Pacenotes sets it from its legend)
let cardFormat = null;
function makeCard(calls) {
  const f = cardFormat;
  const g = { xs: calls.map((c) => ({ c })) };
  const card = el("div", { className: "v3-card", title: t("map.v3.card.title") });
  const lead = calls.find((c) => c.kind === "corner");
  if (lead && CARD_COLORS[lead.severity]) {
    card.classList.add("graded");
    card.style.background = CARD_COLORS[lead.severity];
  }
  // a right-click on a corner opens it to change (on the card elsewhere: its first corner)
  const open = (c) => (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (window.viewer3d.onCall) window.viewer3d.onCall(c);
  };
  const first = g.xs.find((x) => x.c.kind === "corner" || x.c.kind === "note");
  if (first) card.oncontextmenu = open(first.c);
  // the corners side by side, as they are read ("4R into 3L and 5R"), on three lines: the words before them, the
  // arrows (and into / and between them), the words after them. Whatever words a corner has, the arrows stay in line.
  // A distance or the finish under them
  const row = el("div", { className: "v3-row" });
  card.append(row);
  let col = 0;
  const put = (node, r) => {
    node.style.gridColumn = String(col);
    node.style.gridRow = String(r);
    row.append(node);
  };
  g.xs.forEach(({ c }) => {
    if (c.kind === "corner") {
      if (c.link && c === g.xs[0].c) {
        // the card starts with it (one card per corner): / or + in a column of its own, the rest centred beside it
        card.classList.add("linked");
        card.prepend(f ? el("div", { className: "v3-lead-link note", innerHTML: f.link(c) }) : el("div", { className: "v3-lead-link", textContent: c.link }));
      } else if (c.link) {
        col++;
        put(f ? el("div", { className: "v3-link note", innerHTML: f.link(c) }) : el("div", { className: "v3-link", textContent: c.link }), 2);
      }
      col++;
      // the words before the corner (brake, caution): their line kept even empty, so every corner sits at one height
      if (c.pre && c.pre.length)
        put(f ? el("div", { className: "v3-words pre note", innerHTML: f.pre(c) }) : el("div", { className: "v3-words pre", textContent: c.pre.map(words).join(" · ") }), 1);
      else put(el("div", { className: "v3-words pre empty", innerHTML: "&nbsp;" }), 1);
      const a = el("div", { className: "v3-call" });
      if (!card.classList.contains("graded")) a.style.color = SEV_COLORS[c.severity] || "#fff";
      // the notation writes the corner (side included) in its grade's colour; the words draw its arrow
      if (f) a.append(el("b", { innerHTML: f.grade(c) }));
      else a.append(arrow(gradeOf(c.severity)[3] ? c.direction : "right", c.severity), el("b", { textContent: sevText(c) }));
      a.oncontextmenu = open(c);
      put(a, 2);
      // the words after it (DC, over crest): their line kept even empty too
      const post = f ? f.post(c) : [...modsAfter(c).map((m) => m[1]), ...[...turnWords(c), ...restWords(c)].map(words)].join(" · ");
      if (post) put(f ? el("div", { className: "v3-words note", innerHTML: post }) : el("div", { className: "v3-words", textContent: post }), 3);
      else put(el("div", { className: "v3-words empty", innerHTML: "&nbsp;" }), 3);
    } else if (c.kind === "note") {
      // words alone, no corner ("caution, jump"): in the corner's place, between the two empty lines
      if (c.link && c === g.xs[0].c) {
        card.classList.add("linked");
        card.prepend(f ? el("div", { className: "v3-lead-link note", innerHTML: f.link(c) }) : el("div", { className: "v3-lead-link", textContent: c.link }));
      } else if (c.link) {
        col++;
        put(f ? el("div", { className: "v3-link note", innerHTML: f.link(c) }) : el("div", { className: "v3-link", textContent: c.link }), 2);
      }
      col++;
      put(el("div", { className: "v3-words pre empty", innerHTML: "&nbsp;" }), 1);
      const a = el("div", { className: "v3-call words-only" });
      a.append(f ? el("b", { innerHTML: f.words(c) }) : el("b", { textContent: noteWords(c).map(words).join(", ") }));
      a.oncontextmenu = open(c);
      put(a, 2);
      put(el("div", { className: "v3-words empty", innerHTML: "&nbsp;" }), 3);
    } else if (c.kind === "distance") card.append(el("div", { className: "v3-dist", textContent: `${c.distance_call_m}` }));
    else card.append(el("div", { className: "v3-dist", textContent: "FINISH" }));
  });
  card.append(el("div", { className: "v3-m" }));
  return card;
}

// the co-driver's voice: each call read where the game reads it (speech of the system)
// after a jump (← →, the slider) or on Play: the call whose read point the car is past but whose corner it has not
// reached yet is read then (it was jumped over), once
function catchUp() {
  if (!v3.drive.playing) return;
  const s = v3.drive.s;
  const g = v3.notes.groups.filter((g) => g.read <= s && s < g.at).pop();
  if (g && g !== v3.notes.spoken) {
    hush();
    speak(g);
  }
}
function speak(g) {
  v3.notes.spoken = g;
  if (!v3.notes.voice) return;
  const parts = [],
    tokens = [];
  g.xs.forEach(({ c }, i) => {
    if (c.kind === "corner") {
      if (c.link) parts.push(c.link), tokens.push(c.link === "into" ? "Into" : "And"); // as the builder links them
      parts.push(...(c.pre || []).map(words)), tokens.push(...(c.pre || [])); // caution, brake: before the corner
      const gr = gradeOf(c.severity);
      parts.push(gr[1].replace("{dir}", c.direction)); // as the game says it: "two right", "kinks"
      tokens.push((gr[2] || `{Dir}${c.severity}`).replace("{Dir}", c.direction === "left" ? "Left" : "Right"));
      if (pmOf(c)) parts.push(PM[pmOf(c)][1]), tokens.push(pmOf(c) === "plus" ? "Plus" : "Minus");
      for (const [, spoken, toks] of modsAfter(c)) parts.push(spoken), tokens.push(...toks); // length, change, cut
      parts.push(...turnWords(c).map(words)), tokens.push(...turnWords(c)); // then the rest
      parts.push(...restWords(c).map(words)), tokens.push(...restWords(c));
    } else if (c.kind === "note") {
      if (c.link) parts.push(c.link), tokens.push(c.link === "into" ? "Into" : "And");
      parts.push(...noteWords(c).map(words)), tokens.push(...noteWords(c)); // words alone: "caution, jump"
    } else if (c.kind === "distance") parts.push(`${c.distance_call_m}`), tokens.push(distToken(c.distance_call_m));
    else parts.push("finish"), tokens.push("Finish");
  });
  say(parts.join(", "), tokens);
}

// --- the game's own co-driver (clips extracted from the user's install: acr-map-generator codriver-voice) ---
// A call is the game's tokens; the recordings are per token, and per common pair ("Into-Right2", "Right2-DontCut"),
// each by its place in the sentence (Any alone, else Start, Mid, End) in a few takes. Pairs first, then single
// tokens; a token with no recording is skipped.
const ACR = { voices: {}, queue: [], playing: null };
const DISTS = [40, 50, 60, 70, 80, 90, 100, 130, 150, 170, 200, 250, 300, 350, 400];
function distToken(m) {
  const d = DISTS.reduce((a, b) => (Math.abs(b - m) < Math.abs(a - m) ? b : a));
  return `Dist${d}`;
}
function acrClips(voice, tokens) {
  const v = ACR.voices[voice];
  if (!v) return [];
  const has = (name) => v.lower[name.toLowerCase()];
  const seq = [];
  for (let i = 0; i < tokens.length; ) {
    const pair = i + 1 < tokens.length && has(`${tokens[i]}-${tokens[i + 1]}`);
    if (pair) {
      seq.push(pair);
      i += 2;
      continue;
    }
    if (has(tokens[i])) seq.push(has(tokens[i]));
    i++;
  }
  return seq.map((name, k) => {
    const pos = seq.length === 1 ? "Any" : k === 0 ? "Start" : k === seq.length - 1 ? "End" : "Mid";
    // a place with no recording: the nearest that sounds right there (not an ending at the start)
    const order = { Any: ["Any", "End", "Start", "Mid"], Start: ["Start", "Any", "Mid", "End"], Mid: ["Mid", "Any", "Start", "End"], End: ["End", "Any", "Mid", "Start"] }[pos];
    const takes = v.clips[name][order.find((o) => v.clips[name][o])];
    return v.url + takes[Math.floor(Math.random() * takes.length)];
  });
}
// one after the other; a new call waits for the one being read (as the game does)
function acrPlay(urls) {
  ACR.queue.push(...urls.map((u) => Object.assign(new Audio(u), { preload: "auto" })));
  if (!ACR.playing) acrNext();
}
function acrNext() {
  const a = ACR.queue.shift();
  ACR.playing = a || null;
  if (!a) return;
  a.onended = a.onerror = () => acrNext();
  a.play().catch(() => acrNext());
}
function acrHush() {
  ACR.queue = [];
  if (ACR.playing) ACR.playing.pause();
  ACR.playing = null;
}
async function loadAcrVoices() {
  const api = window.pywebview && window.pywebview.api;
  if (!api || !api.codriver_voices) return [];
  try {
    const r = await api.codriver_voices();
    for (const v of r.voices || []) {
      const lower = {};
      for (const name of Object.keys(v.clips)) lower[name.toLowerCase()] = name;
      ACR.voices[v.voice] = { url: v.url, clips: v.clips, lower };
    }
    return r.voices || [];
  } catch (_) {
    return [];
  }
}
// the co-driver's voice: one of the system's (through the app, "app:<name>") or of the page ("page:<name>"); the
// choice is kept. Without a choice: the app's English voice, else the page's (British first)
let pageSpeech = false; // the app could not speak: the page does
const liveSpeech = new Set();
const VOICE_KEY = "acrmg.voice";
async function fillVoices() {
  const pick = document.getElementById("v3-voice-pick");
  const api = window.pywebview && window.pywebview.api;
  let app = [];
  let fetchable = []; // Piper voices this machine could fetch (Linux, Piper installed, none fetched yet)
  try {
    const r = api && api.voices ? await api.voices() : {};
    app = r.voices || [];
    fetchable = r.fetch || [];
  } catch (_) {}
  const page = window.speechSynthesis ? speechSynthesis.getVoices() : [];
  const acr = await loadAcrVoices();
  const saved = localStorage.getItem(VOICE_KEY) || "";
  const opt = (value, text, title) => el("option", { value, textContent: text, title, selected: value === saved });
  // short names: "Hazel (GB)"; a voice both have is listed once (the app's)
  const short = (name) => name.replace(/^Microsoft /, "").replace(/ (Desktop|Online.*)$/, "").replace(/ - .*$/, "");
  const region = (lang) => (lang.split("-")[1] || lang).toUpperCase();
  const seen = new Set(app.map((v) => short(v.name)));
  const game = el("optgroup", { label: acr.length ? t("map.voice.game") : t("map.voice.gameNone") });
  game.append(...acr.map((v) => opt(`acr:${v.voice}`, `ACR ${v.voice.replace("voice", "")}`, t("map.voice.game.title", { voice: v.voice }))));
  // the Piper download, its size kept on it (said again in another language: labelVoices)
  const piperOpt = () => {
    const mb = 60 * fetchable.length;
    const o = opt(FETCH_VOICE, t("map.voice.piper", { mb }), t("map.voice.piper.title"));
    o.dataset.mb = mb;
    return o;
  };
  const options = () => [
    (() => {
      const g = game.cloneNode(true);
      for (const o of g.querySelectorAll("option")) o.selected = o.value === saved;
      return g;
    })(),
    opt("", t("map.voice.default")),
    ...app.filter((v) => /^en/.test(v.lang)).map((v) => opt(`app:${v.name}`, `${short(v.name)} (${region(v.lang)})`, v.name)),
    ...(fetchable.length ? [piperOpt()] : []),
    ...page
      .filter((v) => /^en/.test(v.lang) && !seen.has(short(v.name)))
      .map((v) => opt(`page:${v.name}`, `${short(v.name)} (${region(v.lang)})`, t("map.voice.page.title", { name: v.name }))),
  ];
  // the same list in the drive's bar and in the map's player
  for (const sel of document.querySelectorAll("#v3-voice-pick, #np-voice-pick")) sel.replaceChildren(...options());
}
// a voice chosen in either list: kept, both lists show it, and a call is read with it
const FETCH_VOICE = "fetch:piper";
// the Piper voice fetched (the lists say so meanwhile), then chosen
async function fetchVoice() {
  const lists = [...document.querySelectorAll("#v3-voice-pick, #np-voice-pick")];
  for (const sel of lists) {
    sel.disabled = true;
    const o = [...sel.options].find((o) => o.value === FETCH_VOICE);
    if (o) o.textContent = t("map.voice.piper.downloading");
  }
  let r = {};
  try {
    r = await window.pywebview.api.fetch_voices();
  } catch (e) {
    r = { error: String(e) };
  }
  for (const sel of lists) sel.disabled = false;
  if (r.error) {
    console.warn(r.error);
    await fillVoices();
    for (const sel of lists) {
      const o = [...sel.options].find((o) => o.value === FETCH_VOICE);
      if (o) {
        o.textContent = t("map.voice.piper.failed");
        o.dataset.failed = "1"; // said again in another language (labelVoices)
      }
      sel.value = localStorage.getItem(VOICE_KEY) || "";
    }
    return;
  }
  const v = (r.voices || []).find((v) => /^Piper northern/i.test(v.name));
  await fillVoices();
  pickVoice(v ? `app:${v.name}` : "");
}
function pickVoice(value) {
  if (value === FETCH_VOICE) return fetchVoice();
  localStorage.setItem(VOICE_KEY, value);
  for (const sel of document.querySelectorAll("#v3-voice-pick, #np-voice-pick")) sel.value = value;
  hush();
  say("four left, don't cut", ["Left4", "DontCut"]);
}
// text for the system's voice; tokens (the game's), when the game's co-driver is chosen and has recordings for them
async function say(text, tokens = null) {
  const choice = localStorage.getItem(VOICE_KEY) || "";
  if (choice.startsWith("acr:") && tokens) {
    const urls = acrClips(choice.slice(4), tokens);
    if (urls.length) acrPlay(urls);
    return; // the game's co-driver only: a token with no recording stays silent
  }
  const api = window.pywebview && window.pywebview.api;
  if (api && api.speak && !choice.startsWith("page:") && !(pageSpeech && !choice)) {
    try {
      const r = await api.speak(text, choice.startsWith("app:") ? choice.slice(4) : null);
      if (r && r.ok) return;
      console.warn(r && r.error);
    } catch (e) {
      console.warn(e);
    }
    pageSpeech = true;
  }
  if (!window.speechSynthesis) return;
  const u = new SpeechSynthesisUtterance(text);
  const vs = speechSynthesis.getVoices();
  u.voice =
    (choice.startsWith("page:") && vs.find((v) => v.name === choice.slice(5))) || vs.find((v) => v.lang === "en-GB") || vs.find((v) => v.lang.startsWith("en")) || null;
  u.lang = u.voice ? u.voice.lang : "en-US";
  u.rate = 1.2;
  // kept until read: Chromium drops an utterance nothing refers to any more, mid-sentence
  liveSpeech.add(u);
  u.onend = u.onerror = () => liveSpeech.delete(u);
  speechSynthesis.speak(u);
}
function hush() {
  acrHush();
  const api = window.pywebview && window.pywebview.api;
  if (api && api.stop_speaking) api.stop_speaking().catch(() => {});
  if (window.speechSynthesis) speechSynthesis.cancel();
}

// where the car is: its distance and point (x, z), and the call there (Recce): a corner it is in, or the next one
// starting within 60 m
function here() {
  if (!v3.line) return null;
  const s = v3.drive.s;
  const p = pointAt(s);
  const corners = v3.notes.calls.filter((x) => x.s0 != null);
  const inside = corners.find((x) => x.s0 - 5 <= s && s <= x.s1 + 5);
  const ahead = corners.filter((x) => x.s0 > s && x.s0 - s < 60).sort((a, b) => a.s0 - b.s0)[0];
  const call = inside || ahead;
  return { s, xz: [p.x, p.z], call: call ? call.c : null };
}

function tick(t) {
  requestAnimationFrame(tick);
  const dt = Math.max(0, Math.min(0.1, (t - v3.last) / 1000)); // a frame's time can come before the last one
  v3.last = t;
  if (!v3.visible) return;
  if (v3.drive.playing && v3.line) {
    const end = v3.endS ?? v3.line.s[v3.line.s.length - 1];
    let want = v3.drive.speed === "auto" && v3.profile ? speedAt(v3.drive.s) : (+v3.drive.speed * 1000) / 3600;
    // past the finish line: slow down to a stop at the end of the road (the stop control)
    if (v3.finishS != null && v3.drive.s > v3.finishS) want = Math.min(want, Math.sqrt(2 * 3 * Math.max(0, end - 3 - v3.drive.s)));
    const dv = want - v3.drive.v; // towards it, as a car would
    v3.drive.v += Math.max(-A_BRAKE * dt, Math.min(A_GO * 1.5 * dt, dv));
    if (v3.drive.speed === "auto") v3.drive.v = Math.min(v3.drive.v, want + 0.5);
    const before = v3.drive.s;
    const from = v3.drive.on ? null : carAt(before);
    v3.drive.s += Math.max(0.5, v3.drive.v) * dt;
    for (const g of v3.notes.groups) if (g.read > before && g.read <= v3.drive.s) speak(g);
    if (v3.finishS != null && before < v3.finishS && v3.drive.s >= v3.finishS) finished();
    if (v3.drive.s >= end - 3 && v3.drive.v < 1) v3.drive.s = end; // stopped at the stop control
    if (v3.drive.s >= end) {
      v3.drive.s = end;
      setPlaying(false);
    }
    if (from) rideAlong(from);
    else placeDriver();
  }
  if (v3.tv && v3.root) film();
  else if (!v3.drive.on) {
    v3.controls.update();
    drawCar();
  }
  v3.renderer.render(v3.scene, v3.camera);
  if (v3.drive.on && MM.on && v3.line) drawMinimap();
}

// the bar's icons (24 px, stroke in the text colour)
const ICONS = {
  play: '<svg viewBox="0 0 24 24"><path d="M7 4.5v15l12.5-7.5z" fill="currentColor"/></svg>',
  pause: '<svg viewBox="0 0 24 24"><path d="M6 4.5h4.5v15H6zM13.5 4.5H18v15h-4.5z" fill="currentColor"/></svg>',
  stop: '<svg viewBox="0 0 24 24"><rect x="6" y="6" width="12" height="12" rx="1.5" fill="currentColor"/></svg>',
  start: '<svg viewBox="0 0 24 24"><path d="M5 4.5h2.5v15H5zM19.5 4.5v15L9 12z" fill="currentColor"/></svg>',
  countdown:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="13.5" r="7.5"/><path d="M12 13.5V9.5M9.5 2.5h5M18.5 6l1.5-1.5"/></svg>',
  voice:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M3.5 9.5h3.5l5-4v13l-5-4H3.5z" fill="currentColor" stroke="none"/><path d="M15.5 9a4.5 4.5 0 0 1 0 6M18.5 6a8.5 8.5 0 0 1 0 12"/></svg>',
  mute:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M3.5 9.5h3.5l5-4v13l-5-4H3.5z" fill="currentColor" stroke="none"/><path d="M15.5 9.5l5 5M20.5 9.5l-5 5"/></svg>',
  minimap:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><rect x="3.5" y="3.5" width="17" height="17" rx="3"/><path d="M12 7.5l3.5 8-3.5-2-3.5 2z" fill="currentColor" stroke="none"/></svg>',
  recce:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M4 20l1-4.5L16 4.5l3.5 3.5L8.5 19z"/><path d="M14 7l3.5 3.5"/></svg>',
};
function icon(id, name) {
  document.getElementById(id).innerHTML = ICONS[name];
}
function playIcon() {
  icon("v3-play", v3.count ? "stop" : v3.drive.playing ? "pause" : "play");
  document.getElementById("v3-play").title = t(v3.count ? "map.v3.play.stopCount" : v3.drive.playing ? "map.v3.play.pause" : "map.v3.play.play");
}

// the voice button and its list, as the voice is (shared with the map's player)
function voiceShow() {
  const voice = document.getElementById("v3-voice"),
    pick = document.getElementById("v3-voice-pick");
  if (!voice || !pick) return;
  icon("v3-voice", v3.notes.voice ? "voice" : "mute");
  voice.classList.toggle("on", v3.notes.voice);
  voice.title = t(v3.notes.voice ? "map.v3.voice.on" : "map.v3.voice.off");
  pick.hidden = !v3.notes.voice;
}

// the road's edges toggle (the map legends' too: one setting)
function edgesShown() {
  return typeof view === "undefined" || view.roadEdges !== false;
}
function applyEdges() {
  const box = document.querySelector("#v3-edges input");
  if (box) box.checked = edgesShown();
  if (v3.root) v3.root.traverse((o) => o.name === "edges" && (o.visible = edgesShown()));
}
window.applyEdges = applyEdges; // the map legends' toggle (build.js) sets it here too

// the map's boxes (boxes.js): one setting each, the map legends' and these
const boxShown = (key) => typeof view === "undefined" || view[key] !== false;
function setBox(name, on) {
  view[BOX_KEYS[name]] = on;
  saveView();
  if (typeof boxes !== "undefined") boxes.apply(name); // the map's too, and these (applyBoxes3d)
}
window.applyBoxes3d = () => {
  if (typeof boxes !== "undefined") boxes.label3d(); // their words and counts, as the map's
  applyEdges();
  applyRoadside();
  applyScenery();
  applyRally();
};

// the roadside toggle: the map's "along the road" box
function roadsideShown() {
  return boxShown("mapProps");
}
function applyRoadside() {
  const box = document.querySelector("#v3-roadside input");
  if (box) box.checked = roadsideShown();
  if (v3.root) v3.root.traverse((o) => o.name === "roadside" && (o.visible = roadsideShown()));
}

// the rally items toggle: the map's box
function rallyShown() {
  return boxShown("mapRally");
}
function applyRally() {
  const box = document.querySelector("#v3-rally input");
  if (box) box.checked = rallyShown();
  if (v3.root) v3.root.traverse((o) => o.name === "rally" && (o.visible = rallyShown()));
}

// the trees and buildings toggle: the map's box
function sceneryShown() {
  return boxShown("mapScenery");
}
function applyScenery() {
  const box = document.querySelector("#v3-scenery input");
  if (box) box.checked = sceneryShown();
  if (v3.root) v3.root.traverse((o) => o.name === "scenery" && (o.visible = sceneryShown()));
}

// the countdown's button, as it is set
function cdShow() {
  const cd = document.getElementById("v3-countdown");
  const on = localStorage.getItem(COUNT_KEY) !== "0";
  cd.classList.toggle("on", on);
  cd.title = t(on ? "map.v3.countdown.on" : "map.v3.countdown.off");
}
// the voice lists' own words (the voices' names are theirs), in another language
function labelVoices() {
  for (const sel of document.querySelectorAll("#v3-voice-pick, #np-voice-pick")) {
    for (const g of sel.querySelectorAll("optgroup")) g.label = g.querySelector("option") ? t("map.voice.game") : t("map.voice.gameNone");
    for (const o of sel.options) {
      if (o.value === "") o.textContent = t("map.voice.default");
      else if (o.value.startsWith("acr:")) o.title = t("map.voice.game.title", { voice: o.value.slice(4) });
      else if (o.value.startsWith("page:")) o.title = t("map.voice.page.title", { name: o.value.slice(5) });
      else if (o.value === FETCH_VOICE) {
        o.title = t("map.voice.piper.title");
        // its text says how the download goes: going (the list is off meanwhile), failed, or its size
        o.textContent = sel.disabled ? t("map.voice.piper.downloading") : o.dataset.failed ? t("map.voice.piper.failed") : t("map.voice.piper", { mb: Number(o.dataset.mb) });
      }
    }
  }
}
// what the 3D view drew, in another language (once it was made). The voice lists first: the Pacenotes map player's is
// filled (notes.js) without the 3D view being opened
onLanguage(() => {
  labelVoices();
  if (!v3.renderer) return;
  if (statusShown) status(...statusShown);
  playIcon();
  voiceShow();
  showMinimap();
  cdShow();
  for (const c of document.querySelectorAll(".v3-card")) c.title = t("map.v3.card.title");
});

function wireHud() {
  document.querySelector("#v3-roadside input").onchange = (e) => setBox("props", e.target.checked);
  document.querySelector("#v3-rally input").onchange = (e) => setBox("rally", e.target.checked);
  document.querySelector("#v3-scenery input").onchange = (e) => setBox("scenery", e.target.checked);
  document.querySelector("#v3-edges input").onchange = (e) => setBox("edges", e.target.checked);
  document.querySelectorAll("#v3-ground button").forEach((b) => (b.onclick = () => {
    v3.groundChoice = b.dataset.look === "native";
    applyGround();
 }));
  window.applyBoxes3d();
  icon("v3-start", "start");
  icon("v3-countdown", "countdown");
  icon("v3-recce", "recce");
  icon("v3-mm", "minimap");
  document.getElementById("v3-mm").onclick = () => {
    MM.on = !MM.on;
    localStorage.setItem("acrmg.minimap", MM.on ? "1" : "0");
    showMinimap();
  };
  playIcon();
  document.getElementById("v3-start").onclick = () => {
    if (v3.count) stopCountdown();
    setPlaying(false);
    v3.drive.s = v3.startS ?? 0;
    v3.drive.v = 0;
    placeCar();
  };
  document.getElementById("v3-mode-orbit").onclick = () => setDrive(false);
  document.getElementById("v3-mode-drive").onclick = () => setDrive(true);
  document.getElementById("v3-play").onclick = () => togglePlay();
  const cd = document.getElementById("v3-countdown");
  cdShow();
  cd.onclick = () => {
    localStorage.setItem(COUNT_KEY, localStorage.getItem(COUNT_KEY) === "0" ? "1" : "0");
    cdShow();
  };
  document.getElementById("v3-speed").onchange = (e) => (v3.drive.speed = e.target.value === "auto" ? "auto" : +e.target.value);
  document.getElementById("v3-pos").oninput = (e) => {
    v3.drive.s = +e.target.value;
    v3.drive.v = 0;
    placeCar();
  };
  document.getElementById("v3-pos").onchange = () => catchUp(); // let go of the slider
  const voice = document.getElementById("v3-voice");
  const pick = document.getElementById("v3-voice-pick");
  voiceShow();
  voice.onclick = () => {
    v3.notes.voice = !v3.notes.voice;
    localStorage.setItem("acrmg.voice.on", v3.notes.voice ? "1" : "0");
    voiceShow();
    if (v3.notes.voice) fillVoices().then(() => say("voice on", ["Left4", "DontCut"]));
    else hush();
  };
  pick.onchange = () => pickVoice(pick.value);
  if (window.speechSynthesis) speechSynthesis.onvoiceschanged = () => v3.notes.voice && fillVoices();
}

// a jump along the stage (← →)
// to the road nearest a point (x, z), stopped there
function goTo(xz) {
  if (!v3.line) return;
  if (v3.count) stopCountdown();
  setPlaying(false);
  v3.drive.s = project(xz);
  v3.drive.v = 0;
  placeCar();
}

// to a distance along the calls' line (the timeline), stopped there
function goToM(m) {
  if (!v3.line) return;
  if (v3.count) stopCountdown();
  setPlaying(false);
  v3.drive.s = Math.max(0, Math.min(v3.endS ?? v3.line.s[v3.line.s.length - 1], m + (v3.notes.shift || 0)));
  v3.drive.v = 0;
  placeCar(); // orbiting, the view moves over there at the same distance
}

function step(d) {
  if (!v3.line) return;
  v3.drive.s = Math.max(0, Math.min(v3.line.s[v3.line.s.length - 1], v3.drive.s + d));
  v3.drive.v = 0;
  placeCar();
  catchUp();
}

window.viewer3d = {
  show,
  hide,
  tv,
  drive: (on) => setDrive(on),
  blockDrive,
  play: (on) => setPlaying(on),
  setNotes,
  here,
  step,
  goTo,
  goToM,
  // for the map's player (Pacenotes): the calls read with the voice chosen here, no 3D needed
  speakCall: (calls) => speak({ xs: calls.map((c) => ({ c })) }),
  setVoice: (on) => {
    v3.notes.voice = !!on;
    localStorage.setItem("acrmg.voice.on", on ? "1" : "0");
    if (!on) hush();
    else fillVoices();
    voiceShow();
  },
  voiceOn: () => v3.notes.voice,
  pickVoice: (value) => pickVoice(value),
  makeCard: (calls) => makeCard(calls),
  alignLinks: (root) => alignLinks(root),
  setCardFormat: (f) => {
    cardFormat = f;
    v3.notes.key = ""; // the drive's cards drawn again
    showCards();
  },
  fillVoices: () => fillVoices(),
  // where the drive is (the calls' line distance) and whether it runs: the map's player goes on from there
  lineM: () => v3.drive.s - (v3.notes.shift || 0),
  isPlaying: () => v3.drive.playing || !!v3.count,
  hush: () => hush(),
  clear: () => ((v3.key = null), clear()),
  stale: () => (v3.key = null), // a build ended: the next show() loads the stage again
  space: () => (plays() ? togglePlay() : null),
  state: v3, // for checks
  acr: { voices: ACR.voices, clips: acrClips }, // for checks
};
