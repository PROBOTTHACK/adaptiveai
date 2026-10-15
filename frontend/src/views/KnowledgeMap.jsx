// Learning Atlas: the goal's real prerequisite graph as a large, pannable/zoomable top-to-bottom journey.
// Mastery, current module, paused parents, refresher routes (with depth) and merges are all derived from
// GET /path + the concept graph; positions come from lib/atlas.js (deterministic, viewport-independent).
import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { atlasLayout, fitTransform, revealTransform, routeEdges, zoomAt } from "../lib/atlas.js";
import { ACTIONABLE, CLUSTERS, CONCEPTS, actionInBranch, ancestors, conceptName, levels, prereqs, unlocks } from "../lib/graph.js";
import { useSize } from "../lib/hooks.js";
import * as I from "../ui/icons.jsx";
import { Button, Eyebrow, Pill, STATE, StatePill, cx, focusRing } from "../ui/kit.jsx";

const MIN_ZOOM = 0.35;
const MAX_ZOOM = 1.6;
const DRAWER_W = 352; // drawer width + margin, kept clear when fitting/revealing on wide canvases

// Visual "kind" of a node: the resume node is the current one; other states map 1:1.
const SURFACE = {
  current: "border-signal-500 bg-white shadow-[0_0_0_6px_rgb(110_91_245/0.12),0_22px_44px_-22px_rgb(90_69_224/0.7)]",
  available: "border-ink-300 bg-white shadow-[0_1px_2px_rgb(17_22_41/0.06)] hover:border-signal-400",
  known: "border-ink-200 bg-white shadow-[0_1px_2px_rgb(17_22_41/0.05)]",
  mastered: "border-mastery-300 bg-white shadow-[0_1px_2px_rgb(17_22_41/0.05)]",
  paused: "border-detour-400 bg-[repeating-linear-gradient(135deg,var(--color-detour-50)_0_8px,#fff_8px_16px)]",
  locked: "border-ink-200 bg-ink-50",
};
const DISC = {
  current: "bg-signal-600 text-white",
  available: "bg-ink-900 text-white",
  known: "bg-mastery-50 text-mastery-700 ring-1 ring-inset ring-mastery-200",
  mastered: "bg-mastery-500 text-white",
  paused: "bg-detour-400 text-ink-950",
  locked: "bg-ink-100 text-ink-500",
};
const GLYPH = { current: I.Play, available: I.ArrowRight, known: I.Check, mastered: I.Check, paused: I.Pause, locked: I.Lock };
const DOT = { known: "bg-mastery-300", mastered: "bg-mastery-500", in_progress: "bg-signal-500", available: "bg-signal-500", paused: "bg-detour-400", locked: "bg-ink-300" };

export const EDGE = {
  done: { stroke: "#69d8bd", width: 2, label: "Prerequisite met" },
  open: { stroke: "#8c7cfb", width: 2, label: "Route ahead" },
  pending: { stroke: "#b6bcd1", width: 1.75, dash: "4 6", label: "Not yet reachable" },
  remediation: { stroke: "#df8a0c", width: 2.5, dash: "7 7", label: "Refresher route" },
  merged: { stroke: "#f5a524", width: 2.25, label: "Merged back" },
};

function look(n, isResume) {
  const active = n.state === "in_progress" || n.state === "available";
  if (active) return { kind: isResume ? "current" : "available", label: isResume ? (n.state === "in_progress" ? "Continue here" : "Up next") : STATE[n.state].label };
  return { kind: n.state, label: n.state === "known" ? "Known · skipped" : STATE[n.state].label };
}

export function describeNode(node, model) {
  const parts = [node.name, STATE[node.state].label];
  if (model.resume?.concept_id === node.id) parts.push("your current module");
  if (node.gap) parts.push(`gap: refresher at depth ${node.gap.depth}`);
  const req = prereqs(node.id).filter((p) => model.nodes[p]).map(conceptName);
  if (req.length) parts.push(`requires ${req.join(", ")}`);
  const un = unlocks(node.id, model.targets).map(conceptName);
  if (un.length) parts.push(`unlocks ${un.join(", ")}`);
  return parts.join(". ");
}

function narrative(node) {
  if (node.state === "paused")
    return "Paused: an assessment found a prerequisite gap. Finish the refresher and this module resumes where you left off.";
  if (node.gap)
    return `A recent assessment found a gap here. This refresher (depth ${node.gap.depth}) must be passed before “${node.gap.branch.parentItem.title}” resumes.`;
  if (node.state === "known") return "You answered this correctly in the diagnostic, so it was skipped from your path.";
  if (node.state === "mastered") return node.remediated ? "Mastered in a refresher after a gap was found." : "Mastered: you passed its assessment.";
  if (node.state === "in_progress") return "Your current module. Its assessment isn't passed yet.";
  if (node.state === "available") return "Unlocked and ready to start.";
  return "Locked. It unlocks once the modules before it are passed.";
}

export function actionFor(node, model) {
  const it = node.item;
  if (it && ACTIONABLE.includes(it.status))
    return { label: it.status === "in_progress" ? "Continue module" : "Start module", itemId: it.id, detour: !!it.lane };
  if (it?.status === "paused") {
    const b = model.branches.find((x) => x.parentItem.id === it.id && x.status === "active");
    const target = b && actionInBranch(model, b.id);
    if (target) return { label: "Open refresher", itemId: target.id, detour: true };
  }
  return null;
}

function ConceptList({ title, ids, model, empty }) {
  return (
    <div className="mt-5">
      <Eyebrow>{title}</Eyebrow>
      {ids.length === 0 ? (
        <p className="mt-2 text-[13px] text-ink-400">{empty}</p>
      ) : (
        <ul className="mt-2 space-y-1.5">
          {ids.map((id) => {
            const n = model.nodes[id];
            return (
              <li key={id} className="flex items-center gap-2 text-[13px]">
                <span aria-hidden="true" className={cx("size-2 shrink-0 rounded-full", DOT[n.state])} />
                <span className="min-w-0 flex-1 truncate text-ink-800">{n.name}</span>
                <span className="text-[11px] text-ink-500">{STATE[n.state].label}</span>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

function Drawer({ node, model, wide, onOpenItem, onClose }) {
  const action = actionFor(node, model);
  return (
    <aside
      data-no-pan
      aria-label="Concept details"
      className={cx(
        "absolute z-20 flex animate-rise flex-col overflow-hidden rounded-2xl border border-ink-200/80 bg-white/95 shadow-lift backdrop-blur-md",
        wide ? "bottom-4 right-4 top-4 w-[320px]" : "inset-x-3 bottom-3 max-h-[52%]"
      )}
    >
      <div className="flex items-start justify-between gap-3 border-b border-ink-100 px-5 pb-3 pt-4">
        <div className="min-w-0">
          <Eyebrow>Selected concept</Eyebrow>
          <h3 className="mt-1 font-display text-xl leading-snug text-ink-950">{node.name}</h3>
          <p className="text-[12px] text-ink-500">{CLUSTERS[CONCEPTS[node.id].cluster]?.name}</p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close concept details"
          className={cx("grid size-8 shrink-0 place-items-center rounded-lg text-ink-500 hover:bg-ink-100 hover:text-ink-900", focusRing)}
        >
          <I.X className="size-4" />
        </button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
        <div className="flex flex-wrap gap-1.5">
          <StatePill state={node.state} />
          {node.gap && (
            <Pill tone="detour" icon={I.Branch}>
              Gap · depth {node.gap.depth}
            </Pill>
          )}
          {node.skipped && node.state === "known" && <Pill>Skipped by diagnostic</Pill>}
        </div>
        <p className="mt-3 text-[13px] leading-relaxed text-ink-600">{narrative(node)}</p>
        <ConceptList title="Requires" ids={prereqs(node.id).filter((p) => model.nodes[p])} model={model} empty="No prerequisites" />
        <ConceptList title="Unlocks" ids={unlocks(node.id, model.targets)} model={model} empty="Nothing further in this goal" />
      </div>
      {action && onOpenItem && (
        <div className="border-t border-ink-100 p-4">
          <Button className="w-full" variant={action.detour ? "detour" : "primary"} iconRight={I.ArrowRight} onClick={() => onOpenItem(action.itemId)}>
            {action.label}
          </Button>
        </div>
      )}
    </aside>
  );
}

export function MapLegend({ keyboardHint = true }) {
  const nodes = [
    ["current", "Current module"],
    ["mastered", "Mastered"],
    ["known", "Known (diagnostic)"],
    ["paused", "Paused parent"],
    ["locked", "Locked"],
  ];
  return (
    <div className="mt-3 px-1">
      <ul aria-label="Map legend" className="flex flex-wrap items-center gap-x-5 gap-y-2 text-[12px] text-ink-600">
        {nodes.map(([k, l]) => (
          <li key={k} className="flex items-center gap-1.5">
            <span aria-hidden="true" className={cx("grid h-4 w-6 place-items-center rounded-md border-[1.5px] shadow-none", SURFACE[k].replace(/shadow-\[[^\]]*\]/g, ""))}>
              <span className={cx("size-2 rounded-full", DISC[k].split(" ")[0])} />
            </span>
            {l}
          </li>
        ))}
        <li className="flex items-center gap-1.5">
          <span aria-hidden="true" className="h-4 w-6 rounded-md border-[1.5px] border-dashed border-detour-400" />
          Gap (in a refresher)
        </li>
        {Object.entries(EDGE).map(([k, s]) => (
          <li key={k} className="flex items-center gap-1.5">
            <svg width="26" height="8" aria-hidden="true">
              <line x1="0" y1="4" x2="26" y2="4" stroke={s.stroke} strokeWidth={s.width} strokeDasharray={s.dash} />
            </svg>
            {s.label}
          </li>
        ))}
      </ul>
      {keyboardHint && (
        <p className="mt-2 text-[11px] text-ink-400">
          Drag to pan · pinch or Ctrl + scroll to zoom · Tab into the map, arrow keys to move, Enter to open details, + / − / 0 to zoom or fit.
        </p>
      )}
    </div>
  );
}

function CtrlButton({ label, icon: Icon, onClick, disabled }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={onClick}
      className={cx("grid size-9 place-items-center text-ink-600 transition-colors hover:bg-ink-100 hover:text-ink-950 disabled:text-ink-300 disabled:hover:bg-transparent", focusRing)}
    >
      <Icon className="size-4" />
    </button>
  );
}

export function KnowledgeMap({ model, onOpenItem, initialSelected, inspector = true, label = "Knowledge map", className }) {
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  const L = useMemo(() => atlasLayout(model.targets, prereqs, conceptName), [model.targets]);
  const routes = useMemo(() => routeEdges(L, model.edges), [L, model.edges]);
  const [observe, size] = useSize();
  const viewportEl = useRef(null);
  const setViewport = useCallback(
    (el) => {
      viewportEl.current = el;
      observe(el);
    },
    [observe]
  );
  const groupRef = useRef(null);
  const start = initialSelected && model.nodes[initialSelected] ? initialSelected : (model.resume?.concept_id ?? model.targets[0]);
  const [selected, setSelected] = useState(start);
  const [focusId, setFocusId] = useState(start);
  const [hover, setHover] = useState(null);
  const [drawerPref, setDrawerPref] = useState(null); // null: open by default on wide canvases only
  const [view, setView] = useState(null);
  const [animate, setAnimate] = useState(false);
  const touched = useRef(false);
  const wide = size.w >= 900;
  const drawerOpen = inspector && (drawerPref ?? wide);
  const insetsFor = (open) => ({
    insetRight: open && wide ? DRAWER_W : 0,
    insetBottom: open && !wide ? Math.min(size.h * 0.52, 320) : 0,
  });
  const insets = insetsFor(drawerOpen);

  // Initial view (and re-fit on resize until the learner moves the map): readable scale, focused on the current module.
  useEffect(() => {
    if (!size.w || !size.h || touched.current) return;
    // Never open below a readable scale: the canvas pans, so a partly off-screen map is fine; tiny labels are not.
    const fit = fitTransform(L, size.w, size.h, { ...insets, minScale: size.w >= 600 ? 0.9 : 0.85 });
    setView(L.nodes[start] ? revealTransform(fit, L.nodes[start], size.w, size.h, insets) : fit);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [size.w, size.h, L, drawerOpen]);

  // Ctrl/⌘ + wheel (and trackpad pinch) zooms; a plain wheel keeps scrolling the page.
  useEffect(() => {
    const el = viewportEl.current;
    if (!el) return undefined;
    const onWheel = (e) => {
      if (!(e.ctrlKey || e.metaKey)) return;
      e.preventDefault();
      const r = el.getBoundingClientRect();
      touched.current = true;
      setAnimate(false);
      setView((v) => v && zoomAt(v, Math.exp(-e.deltaY * 0.0025), e.clientX - r.left, e.clientY - r.top, { min: MIN_ZOOM, max: MAX_ZOOM }));
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, []);

  const apply = (next) => {
    touched.current = true;
    setAnimate(true);
    setView(next);
  };
  const center = () => [(size.w - insets.insetRight) / 2, (size.h - insets.insetBottom) / 2];
  const zoom = (f) => view && apply(zoomAt(view, f, ...center(), { min: MIN_ZOOM, max: MAX_ZOOM }));
  const fit = () => apply(fitTransform(L, size.w, size.h, { ...insets, minScale: MIN_ZOOM }));
  const reveal = (id, ins = insets) => {
    if (!view || !L.nodes[id]) return;
    const next = revealTransform(view, L.nodes[id], size.w, size.h, ins);
    if (next.tx !== view.tx || next.ty !== view.ty) apply(next);
  };
  const select = (id) => {
    setSelected(id);
    setFocusId(id);
    if (inspector) {
      setDrawerPref(true);
      reveal(id, insetsFor(true));
    }
  };

  // Pointer panning (one finger/mouse) and pinch zoom (two fingers). Capture starts only after a real drag,
  // so a tap still clicks the node underneath.
  const pointers = useRef(new Map());
  const gesture = useRef(null);
  const suppressClick = useRef(false);
  function onPointerDown(e) {
    if ((e.pointerType === "mouse" && e.button !== 0) || e.target.closest("[data-no-pan]")) return;
    suppressClick.current = false;
    pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    gesture.current ??= { moved: false, origin: { x: e.clientX, y: e.clientY } };
  }
  function onPointerMove(e) {
    const prev = pointers.current.get(e.pointerId);
    const g = gesture.current;
    if (!prev || !g || !view) return;
    const next = { x: e.clientX, y: e.clientY };
    if (!g.moved && pointers.current.size === 1 && Math.hypot(next.x - g.origin.x, next.y - g.origin.y) < 6) return;
    if (!e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.setPointerCapture(e.pointerId);
    g.moved = true;
    touched.current = true;
    setAnimate(false);
    if (pointers.current.size === 1) {
      setView((v) => ({ ...v, tx: v.tx + next.x - prev.x, ty: v.ty + next.y - prev.y }));
    } else if (pointers.current.size === 2) {
      const [a0, b0] = [...pointers.current.values()];
      const other = [...pointers.current.entries()].find(([id]) => id !== e.pointerId)[1];
      const r = e.currentTarget.getBoundingClientRect();
      const d0 = Math.hypot(a0.x - b0.x, a0.y - b0.y) || 1;
      const d1 = Math.hypot(next.x - other.x, next.y - other.y) || 1;
      const m0 = [(a0.x + b0.x) / 2 - r.left, (a0.y + b0.y) / 2 - r.top];
      const m1 = [(next.x + other.x) / 2 - r.left, (next.y + other.y) / 2 - r.top];
      setView((v) => {
        const z = zoomAt(v, d1 / d0, m0[0], m0[1], { min: MIN_ZOOM, max: MAX_ZOOM });
        return { ...z, tx: z.tx + m1[0] - m0[0], ty: z.ty + m1[1] - m0[1] };
      });
    }
    pointers.current.set(e.pointerId, next);
  }
  function onPointerEnd(e) {
    pointers.current.delete(e.pointerId);
    if (gesture.current?.moved) suppressClick.current = true;
    if (pointers.current.size === 0) gesture.current = null;
  }
  function onClickCapture(e) {
    if (suppressClick.current) {
      suppressClick.current = false;
      e.stopPropagation();
      e.preventDefault();
    }
  }

  function onKeyDown(e) {
    if (e.target.closest("[data-no-pan]") && e.key !== "Escape") return;
    if (e.key === "+" || e.key === "=") return e.preventDefault(), zoom(1.2);
    if (e.key === "-" || e.key === "_") return e.preventDefault(), zoom(1 / 1.2);
    if (e.key === "0") return e.preventDefault(), fit();
    if (e.key === "Escape") return drawerOpen && setDrawerPref(false);
    const p = L.nodes[focusId];
    if (!p) return;
    const row = L.rows[p.row];
    const i = row.indexOf(focusId);
    let target = null;
    if (e.key === "ArrowLeft") target = row[i - 1];
    else if (e.key === "ArrowRight") target = row[i + 1];
    else if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      const r = L.rows[p.row + (e.key === "ArrowDown" ? 1 : -1)];
      if (r) target = r.reduce((best, id) => (Math.abs(L.nodes[id].x - p.x) < Math.abs(L.nodes[best].x - p.x) ? id : best), r[0]);
    } else if (e.key === "Home") target = L.rows[0][0];
    else if (e.key === "End") target = L.rows.at(-1).at(-1);
    else return;
    e.preventDefault();
    if (!target) return;
    setFocusId(target);
    groupRef.current?.querySelector(`[data-node="${target}"]`)?.focus({ preventScroll: true });
  }

  // Hover/focus tracing: the concept, its whole prerequisite chain and what it directly unlocks.
  const lit = useMemo(() => {
    if (!hover) return null;
    const anc = ancestors(hover, model.targets);
    anc.add(hover);
    return { anc, un: new Set(unlocks(hover, model.targets)) };
  }, [hover, model.targets]);
  const nodeLit = (id) => !lit || lit.anc.has(id) || lit.un.has(id);
  const edgeLit = (e) => !lit || (lit.anc.has(e.from) && lit.anc.has(e.to)) || (e.from === hover && lit.un.has(e.to));

  // One badge per target concept for refresher routes and merges (several gaps can feed one parent).
  const chips = useMemo(() => {
    const groups = {};
    for (const e of model.edges) {
      if (e.kind !== "remediation" && e.kind !== "merged") continue;
      const key = `${e.to}:${e.kind}`;
      const c = routes[`${e.from}->${e.to}`].chip;
      (groups[key] ||= { kind: e.kind, depth: e.depth, to: e.to, from: [], xs: [], y: c.y }).xs.push(c.x);
      groups[key].from.push(e.from);
    }
    return Object.values(groups).map((g) => ({ ...g, x: g.xs.reduce((a, b) => a + b, 0) / g.xs.length }));
  }, [model.edges, routes]);

  const selectedNode = model.nodes[selected] ?? model.nodes[model.targets[0]];
  return (
    <div>
      <div className={cx("relative overflow-hidden rounded-3xl border border-ink-200/80 bg-[#fbfaf7] shadow-panel", className ?? "h-[560px]")}>
        <div
          ref={setViewport}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerEnd}
          onPointerCancel={onPointerEnd}
          onClickCapture={onClickCapture}
          onKeyDown={onKeyDown}
          onScroll={(e) => {
            // Focus can scroll an overflow:hidden box; the transform owns positioning, so undo it.
            e.currentTarget.scrollTop = 0;
            e.currentTarget.scrollLeft = 0;
          }}
          className="absolute inset-0 cursor-grab touch-none select-none overflow-hidden bg-[radial-gradient(var(--color-ink-200)_1px,transparent_1px)] bg-[size:24px_24px] active:cursor-grabbing"
        >
          {view && (
            <div
              ref={groupRef}
              role="group"
              aria-label={`${label}: ${model.targets.length} concepts, prerequisites above the concepts they unlock. Use arrow keys to move between concepts, Enter to open details, plus and minus to zoom, 0 to fit.`}
              className={cx("absolute left-0 top-0 origin-top-left", animate && "transition-transform duration-300 ease-out")}
              style={{ width: L.width, height: L.height, transform: `translate(${view.tx}px, ${view.ty}px) scale(${view.s})` }}
              onTransitionEnd={(e) => e.target === e.currentTarget && setAnimate(false)}
            >
              <svg width={L.width} height={L.height} className="absolute inset-0 overflow-visible" aria-hidden="true">
                <defs>
                  {Object.entries(EDGE).map(([k, s]) => (
                    <marker key={k} id={`${uid}-${k}`} viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                      <path d="M0,0.5 L10,5 L0,9.5 z" fill={s.stroke} />
                    </marker>
                  ))}
                </defs>
                {model.edges.map((e) => {
                  const s = EDGE[e.kind];
                  const r = routes[`${e.from}->${e.to}`];
                  const on = edgeLit(e);
                  return (
                    <g key={`${e.from}-${e.to}`} className="transition-opacity duration-200" opacity={on ? 1 : 0.18}>
                      {(e.kind === "remediation" || e.kind === "merged") && (
                        <path d={r.d} fill="none" stroke="#f5a524" strokeOpacity="0.16" strokeWidth="10" strokeLinecap="round" />
                      )}
                      <path
                        d={r.d}
                        fill="none"
                        stroke={s.stroke}
                        strokeWidth={s.width + (lit && on ? 0.75 : 0)}
                        strokeDasharray={s.dash}
                        strokeLinecap="round"
                        markerEnd={`url(#${uid}-${e.kind})`}
                        className={e.kind === "remediation" ? "animate-dash" : undefined}
                      />
                    </g>
                  );
                })}
              </svg>

              {chips.map((c) => (
                <span
                  key={`${c.to}:${c.kind}`}
                  aria-hidden="true"
                  className={cx(
                    "pointer-events-none absolute flex -translate-x-1/2 -translate-y-1/2 items-center gap-1 whitespace-nowrap rounded-full border px-2.5 py-1 text-[11px] font-semibold shadow-[0_2px_6px_-2px_rgb(17_22_41/0.15)] transition-opacity duration-200",
                    c.kind === "remediation" ? "border-detour-300 bg-detour-50 text-detour-800" : "border-detour-200 bg-white text-detour-700",
                    lit && !(c.from.some((f) => lit.anc.has(f)) || lit.anc.has(c.to)) && "opacity-30"
                  )}
                  style={{ left: c.x, top: c.y }}
                >
                  {c.kind === "remediation" ? <I.Branch className="size-3" /> : <I.Merge className="size-3" />}
                  {c.kind === "remediation" ? `Refresher · depth ${c.depth}` : "Merged back"}
                </span>
              ))}

              {model.targets.map((id) => {
                const n = model.nodes[id];
                const p = L.nodes[id];
                const isResume = model.resume?.concept_id === id;
                const v = look(n, isResume);
                const Glyph = GLYPH[v.kind];
                return (
                  <button
                    key={id}
                    type="button"
                    data-node={id}
                    tabIndex={focusId === id ? 0 : -1}
                    aria-label={describeNode(n, model)}
                    aria-pressed={selected === id}
                    aria-current={isResume ? "step" : undefined}
                    onClick={() => select(id)}
                    onMouseEnter={() => setHover(id)}
                    onMouseLeave={() => setHover(null)}
                    onFocus={() => {
                      setFocusId(id);
                      setHover(id);
                      reveal(id);
                    }}
                    onBlur={() => setHover(null)}
                    className={cx(
                      "absolute flex cursor-pointer items-center gap-3.5 rounded-[22px] border-[1.5px] pl-4 pr-4 text-left transition-[opacity,transform,box-shadow,border-color] duration-200 hover:-translate-y-0.5",
                      SURFACE[v.kind],
                      !nodeLit(id) && "opacity-35",
                      selected === id && drawerOpen && "ring-2 ring-ink-900 ring-offset-2 ring-offset-[#fbfaf7]",
                      "focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-signal-600"
                    )}
                    style={{ left: p.x - p.w / 2, top: p.y, width: p.w, height: p.h }}
                  >
                    {n.gap && (
                      <>
                        <span aria-hidden="true" className="pointer-events-none absolute -inset-[8px] rounded-[30px] border-2 border-dashed border-detour-400" />
                        <span
                          aria-hidden="true"
                          // top-right corner: connectors attach around the centre of the top edge, so the arrowhead stays visible
                          className="absolute -right-7 -top-3 flex items-center gap-1 whitespace-nowrap rounded-full bg-detour-400 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-ink-950 shadow-[0_2px_6px_-2px_rgb(108_62_14/0.5)]"
                        >
                          <I.Branch className="size-3" />
                          Gap · depth {n.gap.depth}
                        </span>
                      </>
                    )}
                    <span aria-hidden="true" className={cx("grid size-10 shrink-0 place-items-center rounded-full", DISC[v.kind])}>
                      <Glyph className="size-[18px]" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className={cx("block text-[15px] font-semibold leading-[1.25]", v.kind === "locked" ? "text-ink-600" : "text-ink-950")}>{n.name}</span>
                      <span
                        className={cx(
                          "mt-1 block truncate text-[12px]",
                          v.kind === "current" ? "font-medium text-signal-700" : v.kind === "paused" ? "font-medium text-detour-700" : n.state === "mastered" ? "text-mastery-700" : "text-ink-500"
                        )}
                      >
                        {v.label}
                      </span>
                    </span>
                    {isResume && (
                      <span aria-hidden="true" className="absolute -left-1 -top-1 size-3.5">
                        <span className="absolute inset-0 animate-ping rounded-full bg-signal-400/60" />
                        <span className="absolute inset-0.5 rounded-full bg-signal-500 ring-2 ring-white" />
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {view && (
          <div data-no-pan className="absolute left-3 top-3 z-10 flex flex-col overflow-hidden rounded-xl border border-ink-200/80 bg-white/90 shadow-panel backdrop-blur">
            <CtrlButton label="Zoom in" icon={I.Plus} onClick={() => zoom(1.2)} disabled={view.s >= MAX_ZOOM - 0.001} />
            <CtrlButton label="Zoom out" icon={I.Minus} onClick={() => zoom(1 / 1.2)} disabled={view.s <= MIN_ZOOM + 0.001} />
            <CtrlButton label="Fit map to view" icon={I.Fit} onClick={fit} />
            <span className="border-t border-ink-100 py-1 text-center font-mono text-[10px] tabular-nums text-ink-500" aria-live="polite">
              <span className="sr-only">Zoom </span>
              {Math.round(view.s * 100)}%
            </span>
          </div>
        )}

        {drawerOpen && selectedNode && <Drawer node={selectedNode} model={model} wide={wide} onOpenItem={onOpenItem} onClose={() => setDrawerPref(false)} />}
        {inspector && !drawerOpen && (
          <p className="pointer-events-none absolute right-3 top-3 whitespace-nowrap rounded-full border border-ink-200/80 bg-white/90 px-3 py-1.5 text-[12px] text-ink-600 shadow-panel backdrop-blur">
            Tap a concept for details
          </p>
        )}
      </div>
      <MapLegend keyboardHint={inspector} />
    </div>
  );
}

const MINI_FILL = { known: "#69d8bd", mastered: "#14a789", in_progress: "#6e5bf5", available: "#6e5bf5", paused: "#f5a524" };

/** Small static rendering of a concept set (goal cards, login catalogue). */
export function MiniMap({ ids, stateOf = () => "locked", gapOf = () => false, dark = false, label, className }) {
  const cols = useMemo(() => levels(ids), [ids]);
  const R = Math.max(1, ...cols.map((c) => c.length));
  const pos = {};
  cols.forEach((col, li) => col.forEach((id, i) => (pos[id] = [10 + li * 44, 10 + (i + (R - col.length) / 2) * 24])));
  const w = 20 + (cols.length - 1) * 44;
  const h = 20 + (R - 1) * 24;
  const lockedFill = dark ? "#343a57" : "#d7dbe7";
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className={className} role="img" aria-label={label}>
      {ids.flatMap((to) =>
        prereqs(to)
          .filter((p) => pos[p])
          .map((p) => {
            const done = ["known", "mastered"].includes(stateOf(p));
            return (
              <line
                key={`${p}-${to}`}
                x1={pos[p][0]}
                y1={pos[p][1]}
                x2={pos[to][0]}
                y2={pos[to][1]}
                stroke={done ? "#33c2a3" : dark ? "rgb(255 255 255 / 0.18)" : "#d7dbe7"}
                strokeWidth="1.5"
              />
            );
          })
      )}
      {ids.map((id) => (
        <g key={id}>
          {gapOf(id) && <circle cx={pos[id][0]} cy={pos[id][1]} r="8.5" fill="none" stroke="#f5a524" strokeWidth="1.5" strokeDasharray="2 2" />}
          <circle cx={pos[id][0]} cy={pos[id][1]} r="5.5" fill={MINI_FILL[stateOf(id)] ?? lockedFill}>
            <title>{conceptName(id)}</title>
          </circle>
        </g>
      ))}
    </svg>
  );
}
