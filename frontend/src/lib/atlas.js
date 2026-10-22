// "Learning Atlas" layout: a deterministic top-to-bottom skill tree in its own coordinate space, plus
// connectors that route around nodes. Pure functions (no graph import) so Node can test them.

export const NODE_H = 84;
export const MIN_W = 220;
export const MAX_W = 250;
export const ROW_GAP = 80; // vertical room between rows for connectors and badges
export const GUTTER = 36; // minimum horizontal space between nodes in a row
export const PAD = 32;
export const TEXT_INSET = 90; // padding (2×14) + state disc (46) + gap (12) + borders inside a node
const CHAR_W = 8.5; // average glyph width of the 15px semibold label, measured in Chrome (8.2 wrapped to 3 lines)
const CLEAR = 14; // connector clearance around nodes

/** Greedy word wrap with an estimated glyph width; returns the lines. */
export function wrapLabel(text, width) {
  const max = Math.max(1, Math.floor(width / CHAR_W));
  const lines = [];
  let line = "";
  for (const word of text.split(/\s+/)) {
    const next = line ? `${line} ${word}` : word;
    if (next.length <= max || !line) line = next;
    else {
      lines.push(line);
      line = word;
    }
  }
  if (line) lines.push(line);
  return lines;
}

/** Smallest width in [MIN_W, MAX_W] whose label fits in two lines (one if it fits at MAX_W anyway). */
export function nodeWidth(name) {
  for (let w = MIN_W; w <= MAX_W; w += 10) if (wrapLabel(name, w - TEXT_INSET).length <= 1) return w;
  for (let w = MIN_W; w <= MAX_W; w += 10) if (wrapLabel(name, w - TEXT_INSET).length <= 2) return w;
  return MAX_W;
}

const mean = (xs) => xs.reduce((a, b) => a + b, 0) / xs.length;

/** Place a row: keep `order`, start from desired centres, then push neighbours apart and re-balance. */
function settleRow(row, desired, width) {
  const xs = [];
  row.forEach((id, i) => {
    const min = i ? xs[i - 1] + (width[row[i - 1]] + width[id]) / 2 + GUTTER : -Infinity;
    xs.push(Math.max(desired[id], min));
  });
  const shift = mean(row.map((id, i) => desired[id] - xs[i])); // uniform shift keeps spacing
  return Object.fromEntries(row.map((id, i) => [id, xs[i] + shift]));
}

/**
 * ids: concepts in topological order. prereqsOf(id) -> direct prerequisites. nameOf(id) -> label.
 * Returns {nodes: {id: {x (centre), y (top), w, h, row}}, rows: [[ids left->right]], width, height}.
 */
export function atlasLayout(ids, prereqsOf, nameOf) {
  const set = new Set(ids);
  const parents = (id) => prereqsOf(id).filter((p) => set.has(p));
  const children = Object.fromEntries(ids.map((id) => [id, ids.filter((c) => parents(c).includes(id))]));
  const level = {};
  for (const id of ids) level[id] = Math.max(-1, ...parents(id).map((p) => level[p])) + 1;
  const rows = [];
  for (const id of ids) (rows[level[id]] ||= []).push(id);
  const width = Object.fromEntries(ids.map((id) => [id, nodeWidth(nameOf(id))]));

  const x = {};
  rows.forEach((row, r) => {
    if (r === 0) {
      let cursor = 0;
      row.forEach((id) => {
        x[id] = cursor + width[id] / 2;
        cursor += width[id] + GUTTER;
      });
      return;
    }
    const desired = Object.fromEntries(row.map((id) => [id, mean(parents(id).map((p) => x[p]))]));
    const order = [...row].sort((a, b) => desired[a] - desired[b] || ids.indexOf(a) - ids.indexOf(b));
    rows[r] = order;
    Object.assign(x, settleRow(order, desired, width));
  });
  // Bottom-up: pull nodes halfway toward the centre of what they unlock, so roots sit above their subtrees.
  for (let r = rows.length - 2; r >= 0; r--) {
    const desired = Object.fromEntries(
      rows[r].map((id) => [id, children[id].length ? (x[id] + mean(children[id].map((c) => x[c]))) / 2 : x[id]])
    );
    const order = [...rows[r]].sort((a, b) => desired[a] - desired[b] || ids.indexOf(a) - ids.indexOf(b));
    rows[r] = order;
    Object.assign(x, settleRow(order, desired, width));
  }

  const minX = Math.min(...ids.map((id) => x[id] - width[id] / 2));
  const maxX = Math.max(...ids.map((id) => x[id] + width[id] / 2));
  const nodes = {};
  for (const id of ids) {
    nodes[id] = { x: Math.round(x[id] - minX + PAD), y: PAD + level[id] * (NODE_H + ROW_GAP), w: width[id], h: NODE_H, row: level[id] };
  }
  return { nodes, rows, width: Math.round(maxX - minX + 2 * PAD), height: PAD * 2 + rows.length * NODE_H + (rows.length - 1) * ROW_GAP };
}

export const GOAL_ID = "finish";
export const GOAL_W = MIN_W;

/**
 * Add the goal (certificate) node one row below the layout, centred, and the connectors from every node in the last
 * row into it. Returns {layout, edges}; the layout's `rows`, `nodes` and `height` include the goal.
 */
export function withGoal(L) {
  const lastRow = L.rows.length - 1;
  const top = L.height - PAD + ROW_GAP;
  const goal = { x: Math.round(L.width / 2), y: top, w: GOAL_W, h: NODE_H, row: lastRow + 1 };
  const layout = { ...L, nodes: { ...L.nodes, [GOAL_ID]: goal }, rows: [...L.rows, [GOAL_ID]], height: top + NODE_H + PAD };
  const edges = (L.rows[lastRow] ?? []).map((from) => {
    const a = L.nodes[from];
    const start = [a.x, a.y + a.h];
    const end = [goal.x, goal.y];
    const dy = (end[1] - start[1]) / 2;
    return { from, d: `M${start[0]},${start[1]} C${start[0]},${start[1] + dy} ${end[0]},${end[1] - dy} ${end[0]},${end[1]}` };
  });
  return { layout, edges };
}

const blocked = (L, row, x, skip) =>
  (L.rows[row] || []).some((id) => !skip.has(id) && Math.abs(L.nodes[id].x - x) < L.nodes[id].w / 2 + CLEAR);

/** Free x in `row` nearest to `want`: either `want` itself or just beside the node in the way. */
function freeX(L, row, want, skip) {
  if (!blocked(L, row, want, skip)) return want;
  const candidates = (L.rows[row] || []).flatMap((id) => {
    const n = L.nodes[id];
    return [n.x - n.w / 2 - CLEAR - 10, n.x + n.w / 2 + CLEAR + 10];
  });
  return candidates.filter((c) => !blocked(L, row, c, skip)).sort((a, b) => Math.abs(a - want) - Math.abs(b - want))[0] ?? want;
}

/** Spread attachment points of several connectors along one side of a node. */
function ports(n, count, i) {
  if (count <= 1) return n.x;
  const span = Math.min(n.w * 0.5, (count - 1) * 30);
  return n.x - span / 2 + (span * i) / (count - 1);
}

/**
 * Route every edge {from, to} of a layout. Each route: {d, segments, chip: {x, y}, start, end}.
 * Segments are cubic ("C") gap crossings and straight ("L") passes through the rows in between.
 */
export function routeEdges(L, edges) {
  const out = {};
  const inbound = {};
  const outbound = {};
  for (const e of edges) {
    (inbound[e.to] ||= []).push(e);
    (outbound[e.from] ||= []).push(e);
  }
  for (const list of Object.values(inbound)) list.sort((a, b) => L.nodes[a.from].x - L.nodes[b.from].x);
  for (const list of Object.values(outbound)) list.sort((a, b) => L.nodes[a.to].x - L.nodes[b.to].x);

  for (const e of edges) {
    const a = L.nodes[e.from];
    const b = L.nodes[e.to];
    const start = [ports(a, outbound[e.from].length, outbound[e.from].indexOf(e)), a.y + a.h];
    const end = [ports(b, inbound[e.to].length, inbound[e.to].indexOf(e)), b.y];
    const skip = new Set([e.from, e.to]);
    const points = [start];
    for (let r = a.row + 1; r < b.row; r++) {
      const top = L.nodes[L.rows[r][0]].y;
      const t = (r - a.row) / (b.row - a.row);
      const want = start[0] + (end[0] - start[0]) * t;
      const wx = freeX(L, r, want, skip);
      points.push([wx, top - 6], [wx, top + NODE_H + 6]);
    }
    points.push(end);
    const segments = [];
    for (let i = 0; i < points.length - 1; i++) {
      const [p0, p1] = [points[i], points[i + 1]];
      if (i % 2 === 0) {
        const dy = (p1[1] - p0[1]) / 2;
        segments.push({ type: "C", p: [p0, [p0[0], p0[1] + dy], [p1[0], p1[1] - dy], p1] });
      } else segments.push({ type: "L", p: [p0, p1] });
    }
    const d =
      `M${start[0]},${start[1]} ` +
      segments.map((s) => (s.type === "C" ? `C${s.p[1].join(",")} ${s.p[2].join(",")} ${s.p[3].join(",")}` : `L${s.p[1].join(",")}`)).join(" ");
    const last = segments.at(-1).p;
    out[`${e.from}->${e.to}`] = { d, segments, start, end, chip: { x: (last[0][0] + last[3][0]) / 2, y: (last[0][1] + last[3][1]) / 2 } };
  }
  return out;
}

/** Sample a route for tests and hit-checks. */
export function samplePath(segments, steps = 24) {
  const pts = [];
  for (const s of segments) {
    for (let i = 0; i <= steps; i++) {
      const t = i / steps;
      if (s.type === "L") pts.push([s.p[0][0] + (s.p[1][0] - s.p[0][0]) * t, s.p[0][1] + (s.p[1][1] - s.p[0][1]) * t]);
      else {
        const [p0, p1, p2, p3] = s.p;
        const u = 1 - t;
        const k = [u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t];
        pts.push([0, 1].map((ax) => k[0] * p0[ax] + k[1] * p1[ax] + k[2] * p2[ax] + k[3] * p3[ax]));
      }
    }
  }
  return pts;
}

/** Viewport transform that fits the layout into (vw x vh) minus insets, capped at 1 and floored at minScale. */
export function fitTransform(L, vw, vh, { insetRight = 0, insetBottom = 0, margin = 24, minScale = 0.35, maxScale = 1 } = {}) {
  const aw = Math.max(1, vw - insetRight - 2 * margin);
  const ah = Math.max(1, vh - insetBottom - 2 * margin);
  const s = Math.max(minScale, Math.min(maxScale, aw / L.width, ah / L.height));
  return { s, tx: margin + (aw - L.width * s) / 2, ty: margin + Math.max(0, (ah - L.height * s) / 2) };
}

/** Transform that brings node `n` into view (with insets), changing as little as possible. */
export function revealTransform(view, n, vw, vh, { insetRight = 0, insetBottom = 0, margin = 32 } = {}) {
  const { s } = view;
  let { tx, ty } = view;
  const left = (n.x - n.w / 2) * s + tx;
  const right = (n.x + n.w / 2) * s + tx;
  const top = n.y * s + ty;
  const bottom = (n.y + n.h) * s + ty;
  const maxR = vw - insetRight - margin;
  const maxB = vh - insetBottom - margin;
  if (right > maxR) tx -= right - maxR;
  if (left + (tx - view.tx) < margin) tx += margin - (left + (tx - view.tx));
  if (bottom > maxB) ty -= bottom - maxB;
  if (top + (ty - view.ty) < margin) ty += margin - (top + (ty - view.ty));
  return { s, tx, ty };
}

/** Zoom by `factor` keeping the screen point (px, py) fixed. */
export function zoomAt(view, factor, px, py, { min = 0.35, max = 1.6 } = {}) {
  const s = Math.min(max, Math.max(min, view.s * factor));
  const k = s / view.s;
  return { s, tx: px - (px - view.tx) * k, ty: py - (py - view.ty) * k };
}
