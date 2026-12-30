// Props' groups of spectators: one click puts several people and the tape in front of them, facing the road, as the
// rules lay theirs out (export/rally.py spectators). They are objects like any other ([rally] objects), with one
// number in common (`group`): the map moves, turns and removes them together, until their card splits them.
// Loaded after rally.js, whose tools call these.
"use strict";

const GROUP_KIND = "spectator_group"; // the tool's kind only: the stage file has spectators and a tape
const GROUP_LEAST = 4,
  GROUP_MOST = 30;
const groupCount = (n) => Math.min(GROUP_MOST, Math.max(GROUP_LEAST, Math.round(n)));
rally.groupSize = 8; // the next one's: what the last one's card said

// how many people stand, seen from the middle of the front row, in metres: x to their right, y forward (0 at the
// front, less behind), turn in degrees. They stand in parties of one to four, each person at one of the free places beside
// their party, rather nearer the front: no rows and no files; another seed, another way
rally.newSeed = () => 1 + Math.floor(Math.random() * 9999);
rally.groupLayout = function (n, seed) {
  const APART = 0.6; // m between two at least
  let state = seed * 2654435761;
  const by = (a, b) => {
    // from a to b, the same ones again from the same seed (mulberry32)
    state = (state + 0x6d2b79f5) | 0;
    let v = Math.imul(state ^ (state >>> 15), 1 | state);
    v = (v + Math.imul(v ^ (v >>> 7), 61 | v)) ^ v;
    return a + (((v ^ (v >>> 14)) >>> 0) / 4294967296) * (b - a);
  };
  const beside = () => by(-1, 1) + by(-1, 1) + by(-1, 1); // mostly near 0
  const wide = 1.5 + 0.5 * n;
  const out = [];
  while (out.length < n) {
    const middle = by(-wide / 2, wide / 2);
    for (let left = Math.min(n - out.length, Math.floor(by(1, 5))); left > 0; left--) {
      let best = null;
      for (let spread = 0.8; !best; spread += 0.2) {
        const room = by(APART, 1);
        for (let k = 0; k < 12; k++) {
          const at = { x: middle + beside() * spread, y: -by(0, 2.8), turn: by(-30, 30) };
          const back = -at.y + by(0, 1.2);
          if ((!best || back < best.back) && out.every((p) => Math.hypot(p.x - at.x, p.y - at.y) >= room)) best = { ...at, back };
        }
      }
      out.push(best);
    }
  }
  const xs = out.map((p) => p.x);
  const mid = (Math.min(...xs) + Math.max(...xs)) / 2;
  const front = Math.max(...out.map((p) => p.y));
  const turn = out.reduce((a, p) => a + p.turn, 0) / n;
  return out.map((p) => ({ x: p.x - mid, y: p.y - front, turn: p.turn - turn }));
};
const groupScale = (at) => [111320 * Math.cos((at[1] * Math.PI) / 180), 111320]; // metres per degree
const groupTurn = (h) => (Math.round((((h % 360) + 360) % 360) * 10) / 10) % 360;

// a group's objects: n people, the middle of their front row at `at` (lon, lat), looking to `heading`, and their tape
rally.makeGroup = function (at, heading, n, group, seed, tape = {}) {
  const [kx, ky] = groupScale(at);
  const a = (heading * Math.PI) / 180;
  const put = (x, y) => [at[0] + (x * Math.cos(a) + y * Math.sin(a)) / kx, at[1] + (y * Math.cos(a) - x * Math.sin(a)) / ky];
  const people = rally.groupLayout(n, seed);
  const end = Math.max(...people.map((p) => p.x)) + 1.2;
  const out = people.map((p) => ({ kind: "spectator", at: put(p.x, p.y), heading: groupTurn(heading + p.turn), group }));
  if (tape) out.push({ ...tape, kind: "tape", line: [put(-end, 1), put(end, 1)], group });
  return out;
};
// where a group stands and looks: {at, heading, n}. It looks straight over its tape, or, without one, where its
// people do on average (each of them a little to a side)
rally.groupFrame = function (objects) {
  const people = objects.filter((o) => o.kind === "spectator");
  const rad = people.map((o) => (o.heading * Math.PI) / 180);
  let a = Math.atan2(rad.reduce((s, h) => s + Math.sin(h), 0), rad.reduce((s, h) => s + Math.cos(h), 0));
  const o0 = people[0].at;
  const [kx, ky] = groupScale(o0);
  const tapes = objects.filter((o) => o.line); // one; a building may have cut it
  if (tapes.length) {
    const [p, q] = [tapes[0].line[0], tapes.at(-1).line.at(-1)];
    const over = Math.atan2((q[0] - p[0]) * kx, (q[1] - p[1]) * ky) - Math.PI / 2;
    a = Math.cos(over - a) < 0 ? over + Math.PI : over;
  }
  const local = people.map((o) => {
    const [e, n] = [(o.at[0] - o0[0]) * kx, (o.at[1] - o0[1]) * ky];
    return [e * Math.cos(a) - n * Math.sin(a), e * Math.sin(a) + n * Math.cos(a)];
  });
  const xs = local.map((p) => p[0]);
  const x = (Math.min(...xs) + Math.max(...xs)) / 2;
  const y = Math.max(...local.map((p) => p[1]));
  const at = [o0[0] + (x * Math.cos(a) + y * Math.sin(a)) / kx, o0[1] + (y * Math.cos(a) - x * Math.sin(a)) / ky];
  return { at, heading: groupTurn((a * 180) / Math.PI), n: people.length };
};
const groupMap = (objects, fn, turn = 0) =>
  objects.map((o) => (o.line ? { ...o, line: o.line.map(fn) } : { ...o, at: fn(o.at), heading: groupTurn(o.heading + turn) }));
rally.movedGroup = (objects, lon, lat) => groupMap(objects, (p) => [p[0] + lon, p[1] + lat]);
// turned clockwise about a place, in degrees
rally.turnedGroup = function (objects, at, by) {
  const [kx, ky] = groupScale(at);
  const [c, s] = [Math.cos((by * Math.PI) / 180), Math.sin((by * Math.PI) / 180)];
  return groupMap(objects, ([lon, lat]) => {
    const [e, n] = [(lon - at[0]) * kx, (lat - at[1]) * ky];
    return [at[0] + (e * c + n * s) / kx, at[1] + (n * c - e * s) / ky];
  }, by);
};

// the indices that go with this one: its group's, or itself alone
rally.members = function (i) {
  const all = rally.data.objects;
  const g = all[i] && all[i].group;
  return g ? all.flatMap((o, k) => (o.group === g ? [k] : [])) : [i];
};
// the group on the map as these objects (its members', in order), before the change is made; but: the one dragged
rally.groupShown = function (members, objects, but = null) {
  members.forEach((i, k) => {
    for (const l of rally.marks[i] || []) {
      if (l.setLatLngs) l.setLatLngs(objects[k].line.map((p) => [p[1], p[0]]));
      else if (i !== but) {
        l.setLatLng([objects[k].at[1], objects[k].at[0]]);
        rally.turnShown(l, objects[k].heading);
      }
    }
  });
};
rally.changeGroup = function (members, objects, did) {
  rally.change((a) => members.forEach((i, k) => (a[i] = objects[k])), t(did, { name: RALLY[GROUP_KIND].name }));
  if (members.includes(rally.hl) && !rally.box.hidden) rally.card(rally.hl); // its card: where it is now
};
rally.addGroup = function (latlng) {
  const at = [latlng.lng, latlng.lat];
  rally.change((list) => {
    const group = 1 + list.reduce((a, o) => Math.max(a, o.group || 0), 0);
    list.push(...rally.makeGroup(at, rally.facing("spectator", latlng), rally.groupSize, group, rally.newSeed()));
  }, t("props.did.added", { name: RALLY[GROUP_KIND].name }));
};
// the handle that turns the group picked, in front of its tape
rally.drawGroupHandle = function () {
  const members = rally.members(rally.hl);
  const objects = members.map((i) => rally.data.objects[i]);
  const frame = rally.groupFrame(objects);
  const from = L.latLng(frame.at[1], frame.at[0]);
  const at = map.latLngToLayerPoint(from);
  const reach = 26 + 1 / metresPerPixel();
  const a = (frame.heading * Math.PI) / 180;
  const tip = map.layerPointToLatLng(at.add([Math.sin(a) * reach, -Math.cos(a) * reach]));
  const stem = L.polyline([from, tip], { color: "#ffd400", weight: 2, interactive: false });
  const knob = rallyDot(tip, "", t("props.map.turn"));
  const turned = () => {
    const b = map.latLngToLayerPoint(knob.getLatLng());
    return rally.turnedGroup(objects, frame.at, Math.round((Math.atan2(b.x - at.x, at.y - b.y) * 180) / Math.PI) - frame.heading);
  };
  knob.on("drag", () => {
    stem.setLatLngs([from, knob.getLatLng()]);
    rally.groupShown(members, turned());
  });
  knob.on("dragend", () => rally.changeGroup(members, turned(), "props.did.turned"));
  rally.handle = L.layerGroup([stem, knob]).addTo(rally.layer);
};
// a group's card: how many, where they look, one more like it, its people and tape each on their own
rally.groupCard = function (i) {
  const members = rally.members(i);
  const objects = members.map((k) => rally.data.objects[k]);
  const frame = rally.groupFrame(objects);
  const name = RALLY[GROUP_KIND].name;
  const turn = (h, did) => {
    rally.changeGroup(members, rally.turnedGroup(objects, frame.at, h - frame.heading), did);
  };
  const count = el("input", { type: "number", min: GROUP_LEAST, max: GROUP_MOST, step: 1, value: frame.n, title: t("props.group.count.title", { least: GROUP_LEAST, most: GROUP_MOST }) });
  count.onchange = () => {
    const n = groupCount(+count.value || frame.n);
    rally.groupSize = n;
    const { group } = objects[0];
    const tape = objects.find((o) => o.kind === "tape") || null; // Clear may have taken it
    rally.change((list) => {
      list.splice(0, list.length, ...list.filter((o) => o.group !== group), ...rally.makeGroup(frame.at, frame.heading, n, group, rally.newSeed(), tape));
    }, t("props.did.groupCount", { count: n }));
    rally.pick(rally.data.objects.findIndex((o) => o.group === group));
  };
  const shuffle = el("button", { textContent: t("props.group.shuffle"), title: t("props.group.shuffle.title") });
  shuffle.onclick = () => {
    const { group } = objects[0];
    const tape = objects.find((o) => o.kind === "tape") || null;
    rally.change((list) => {
      list.splice(0, list.length, ...list.filter((o) => o.group !== group),
        ...rally.makeGroup(frame.at, frame.heading, frame.n, group, rally.newSeed(), tape));
    }, t("props.did.groupShuffled"));
    rally.pick(rally.data.objects.findIndex((o) => o.group === group));
  };
  const deg = el("input", { type: "number", min: 0, max: 359, step: 5, value: Math.round(frame.heading) % 360, title: t("props.card.heading.title") });
  deg.onchange = () => turn(+deg.value || 0, "props.did.turned");
  const road = el("button", { textContent: t("props.group.faceRoad"), title: t("props.group.faceRoad.title") });
  road.onclick = () => turn(rally.facing("spectator", L.latLng(frame.at[1], frame.at[0])), "props.did.turned");
  const more = el("button", { textContent: t("props.card.more"), title: t("props.card.more.title") });
  more.onclick = () => {
    rally.groupSize = frame.n;
    rally.startAdd(GROUP_KIND);
  };
  const split = el("button", { textContent: t("props.group.split"), title: t("props.group.split.title") });
  split.onclick = () => {
    rally.closeCard();
    rally.change((a) => members.forEach((k) => delete a[k].group), t("props.did.groupSplit"));
  };
  const del = el("button", { textContent: t("props.card.remove") });
  del.onclick = () => rally.remove(i);
  const close = el("button", { className: "close", textContent: "×", title: t("props.card.close") });
  close.onclick = () => rally.closeCard();
  rally.box.replaceChildren(
    el("div", { className: "rally-card-head" }, el("i", { style: `background:${RALLY_CATEGORIES.spectators.color}` }), el("b", { textContent: name }), close),
    el("div", { className: "row tight" }, el("label", {}, t("props.group.count"), " ", count), shuffle),
    el("div", { className: "row tight" }, t("props.card.looks"), " ", deg, "° ", road),
    el("div", { className: "row tight" }, more, split, del)
  );
  rally.box.hidden = false;
};
