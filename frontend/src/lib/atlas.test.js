// Layout invariants for the Learning Atlas, checked on the real concept graph for every cluster.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  MAX_W,
  MIN_W,
  NODE_H,
  GOAL_ID,
  PAD,
  ROW_GAP,
  TEXT_INSET,
  atlasLayout,
  fitTransform,
  nodeWidth,
  revealTransform,
  routeEdges,
  samplePath,
  withGoal,
  wrapLabel,
  zoomAt,
} from "./atlas.js";

const graph = JSON.parse(readFileSync(new URL("../../../backend/app/data/webdev_graph.json", import.meta.url), "utf8"));
const C = Object.fromEntries(graph.concepts.map((c) => [c.id, c]));
const prereqsOf = (id) => C[id].prereqs;
const nameOf = (id) => C[id].name;
const ORDER = graph.concepts.map((c) => c.id);

/** Same rule as engine/graph.py target_concepts, in file topological order. */
function targets(clusterId) {
  const seen = new Set();
  const stack = [...graph.clusters.find((c) => c.id === clusterId).concepts];
  while (stack.length) {
    const id = stack.pop();
    if (!seen.has(id)) seen.add(id), stack.push(...prereqsOf(id));
  }
  return ORDER.filter((id) => seen.has(id));
}
const edgesOf = (ids) => ids.flatMap((to) => prereqsOf(to).filter((p) => ids.includes(p)).map((from) => ({ from, to })));
const SETS = { ...Object.fromEntries(graph.clusters.map((c) => [c.id, targets(c.id)])), all: ORDER };
const rect = (n, pad = 0) => ({ l: n.x - n.w / 2 - pad, r: n.x + n.w / 2 + pad, t: n.y - pad, b: n.y + n.h + pad });
const inside = ([x, y], q) => x > q.l && x < q.r && y > q.t && y < q.b;

for (const [name, ids] of Object.entries(SETS)) {
  test(`${name}: deterministic layout`, () => {
    assert.deepEqual(atlasLayout(ids, prereqsOf, nameOf), atlasLayout(ids, prereqsOf, nameOf));
  });

  test(`${name}: nodes are large, inside the canvas and never overlap`, () => {
    const L = atlasLayout(ids, prereqsOf, nameOf);
    assert.equal(Object.keys(L.nodes).length, ids.length);
    const list = ids.map((id) => [id, L.nodes[id]]);
    for (const [id, n] of list) {
      assert.ok(n.w >= MIN_W && n.w <= MAX_W, `${id} width ${n.w}`);
      assert.equal(n.h, NODE_H);
      const q = rect(n);
      assert.ok(q.l >= 0 && q.t >= 0 && q.r <= L.width && q.b <= L.height, `${id} outside canvas`);
      assert.ok(wrapLabel(nameOf(id), n.w - TEXT_INSET).length <= 2, `${id} label needs more than two lines`);
    }
    for (let i = 0; i < list.length; i++)
      for (let j = i + 1; j < list.length; j++) {
        const [a, b] = [rect(list[i][1], 12), rect(list[j][1], 12)];
        assert.ok(a.r <= b.l || b.r <= a.l || a.b <= b.t || b.b <= a.t, `${list[i][0]} overlaps ${list[j][0]}`);
      }
  });

  test(`${name}: every prerequisite sits in an earlier row (top-to-bottom journey)`, () => {
    const L = atlasLayout(ids, prereqsOf, nameOf);
    for (const { from, to } of edgesOf(ids)) assert.ok(L.nodes[from].row < L.nodes[to].row, `${from} -> ${to}`);
  });

  test(`${name}: connectors run downward, start/end on the right nodes and never cross another node`, () => {
    const L = atlasLayout(ids, prereqsOf, nameOf);
    const edges = edgesOf(ids);
    const routes = routeEdges(L, edges);
    for (const e of edges) {
      const r = routes[`${e.from}->${e.to}`];
      const a = L.nodes[e.from];
      const b = L.nodes[e.to];
      assert.equal(r.start[1], a.y + a.h);
      assert.equal(r.end[1], b.y);
      assert.ok(Math.abs(r.start[0] - a.x) <= a.w / 2 && Math.abs(r.end[0] - b.x) <= b.w / 2);
      const pts = samplePath(r.segments);
      for (let i = 1; i < pts.length; i++) assert.ok(pts[i][1] >= pts[i - 1][1] - 0.01, `${e.from}->${e.to} goes upward`);
      for (const id of ids) {
        if (id === e.from || id === e.to) continue;
        const q = rect(L.nodes[id], -2);
        assert.ok(!pts.some((p) => inside(p, q)), `${e.from}->${e.to} crosses ${id}`);
      }
      // the badge spot for refresher/merge chips sits in open space
      const chip = { l: r.chip.x - 70, r: r.chip.x + 70, t: r.chip.y - 13, b: r.chip.y + 13 };
      for (const id of ids) {
        const q = rect(L.nodes[id]);
        assert.ok(chip.r <= q.l || q.r <= chip.l || chip.b <= q.t || q.b <= chip.t, `${e.from}->${e.to} chip overlaps ${id}`);
      }
    }
  });
}

test("node width adapts to label length within bounds", () => {
  assert.equal(nodeWidth("CSS Basics"), MIN_W);
  assert.ok(nodeWidth("Functions, Scope & Closures") > MIN_W);
  assert.ok(nodeWidth("A".repeat(80)) <= MAX_W);
});

test("viewport helpers: fit caps at 100%, reveal brings a node into view, zoom keeps the anchor point", () => {
  const L = atlasLayout(SETS.react, prereqsOf, nameOf);
  const fit = fitTransform(L, 4000, 4000);
  assert.equal(fit.s, 1);
  const small = fitTransform(L, 360, 600, { minScale: 0.7 });
  assert.equal(small.s, 0.7);
  const n = L.nodes.react_data_fetching;
  const v = revealTransform({ s: 1, tx: 0, ty: 0 }, n, 400, 400);
  const bottom = (n.y + n.h) * v.s + v.ty;
  assert.ok(bottom <= 400 - 32 + 0.01);
  const z = zoomAt({ s: 1, tx: 10, ty: 20 }, 1.25, 200, 100);
  assert.ok(Math.abs((200 - z.tx) / z.s - (200 - 10)) < 1e-9 && Math.abs((100 - z.ty) / z.s - (100 - 20)) < 1e-9);
});

for (const [name, ids] of Object.entries(SETS)) {
  test(`${name}: the goal node sits centred below the last row, inside the canvas, fed by every last-row node`, () => {
    const L = atlasLayout(ids, prereqsOf, nameOf);
    const { layout, edges } = withGoal(L);
    const g = layout.nodes[GOAL_ID];
    const last = L.rows.at(-1);
    assert.equal(g.row, L.rows.length);
    assert.deepEqual(layout.rows.at(-1), [GOAL_ID]);
    assert.ok(Math.abs(g.x - L.width / 2) <= 0.5);
    for (const id of last) assert.equal(g.y - (L.nodes[id].y + L.nodes[id].h), ROW_GAP);
    assert.equal(layout.height, g.y + g.h + PAD);
    assert.ok(g.x - g.w / 2 >= 0 && g.x + g.w / 2 <= layout.width, "goal outside canvas");
    assert.deepEqual(edges.map((e) => e.from), last);
    for (const e of edges) assert.match(e.d, new RegExp(`${g.x},${g.y}$`));
  });
}
