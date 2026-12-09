// Learning Atlas: the goal's real prerequisite graph as a pannable/zoomable top-to-bottom journey ending in the
// certificate, beside the selected concept's panel (ConceptPanel.jsx). States come from GET /path + the concept graph
// (atlasView.js), positions from lib/atlas.js (deterministic, viewport-independent), colours from ui/status.js.
import { useCallback, useContext, useEffect, useId, useMemo, useRef, useState } from "react";
import { GOAL_ID, atlasLayout, fitTransform, revealTransform, routeEdges, withGoal, zoomAt } from "../lib/atlas.js";
import { STATIC_GRAPH } from "../lib/graph.js";
import { AppContext, useSize } from "../lib/hooks.js";
import * as I from "../ui/icons.jsx";
import { Dot, EDGE, IconDisc, STATUS, Sticker, ZoomControls, cx } from "../ui/kit.jsx";
import { GOAL, describeNode, goalView, nodeView } from "./atlasView.js";
import { ConceptPanel } from "./ConceptPanel.jsx";

const MIN_ZOOM = 0.35;
const MAX_ZOOM = 1.6;

const LEGEND_NODES = [
  ["current", "Current"],
  ["mastered", "Mastered"],
  ["known", "Known (diagnostic)"],
  ["paused", "Paused"],
  ["detour", "Gap · refresher"],
  ["locked", "Locked"],
];

export function MapLegend({ keyboardHint = true }) {
  return (
    <div className="flex flex-col gap-2 px-1.5 py-1">
      <ul aria-label="Map legend" className="m-0 flex list-none flex-wrap items-center gap-x-5 gap-y-2.5 p-0 text-sm font-semibold text-ink-soft">
        {LEGEND_NODES.map(([k, label]) => (
          <li key={k} className="flex items-center gap-2">
            {k === "detour" ? (
              <span aria-hidden="true" className="h-[18px] w-[26px] rounded-md border-2 border-dashed border-detour" />
            ) : (
              <Dot size="lg" className={STATUS[k].dot} />
            )}
            {label}
          </li>
        ))}
        {Object.entries(EDGE).map(([k, s]) => (
          <li key={k} className="flex items-center gap-2">
            <svg width="26" height="8" aria-hidden="true">
              <line x1="0" y1="4" x2="26" y2="4" className={s.stroke} strokeWidth="3" strokeDasharray={s.dash} />
            </svg>
            {s.label}
          </li>
        ))}
      </ul>
      {keyboardHint && (
        <p className="m-0 text-xs text-ink-faint">
          Drag to pan · pinch or Ctrl + scroll to zoom · Tab into the map, arrow keys to move, Enter to select, + / − / 0 to zoom or fit.
        </p>
      )}
    </div>
  );
}

function AtlasNode({ id, p, title, view, selected, dim, initial, focusable, label, onSelect, onFocusNode, onHover }) {
  const s = STATUS[view.kind];
  const isGoal = id === GOAL_ID;
  return (
    <button
      type="button"
      data-node={id}
      tabIndex={focusable ? 0 : -1}
      aria-label={label}
      aria-pressed={selected}
      aria-current={view.isResume ? "step" : undefined}
      onClick={() => onSelect(id)}
      onMouseEnter={() => onHover(id)}
      onMouseLeave={() => onHover(null)}
      onFocus={() => onFocusNode(id)}
      onBlur={() => onHover(null)}
      className={cx(
        "lift absolute z-[2] box-border flex cursor-pointer items-center gap-3 rounded-[22px] px-3.5 text-left text-ink transition-opacity duration-200",
        s.surface,
        selected && "shadow-selected",
        dim && "opacity-35"
      )}
      style={{ left: p.x - p.w / 2, top: p.y, width: p.w, height: p.h }}
    >
      <IconDisc icon={isGoal ? I.FinishFlag : s.glyph} size="lg" className={isGoal && view.cert ? "bg-sun text-ink" : s.disc} />
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className={cx("text-[15px] font-bold leading-[1.2]", view.kind === "locked" && "text-ink-muted")}>{title}</span>
        <span className={cx("truncate text-[13px] font-semibold", s.sub)}>{view.sub}</span>
      </span>
      {view.isResume && (
        <span
          aria-hidden="true"
          className="absolute -right-2.5 -top-3 grid size-8 animate-bob place-items-center rounded-full border-[3px] border-white bg-sun font-display text-sm font-extrabold uppercase"
        >
          {initial}
        </span>
      )}
    </button>
  );
}

/** Pointer panning (one finger/mouse) and pinch zoom (two). Capture starts only after a real drag, so taps still click. */
function usePanZoom(setView, markTouched) {
  const pointers = useRef(new Map());
  const gesture = useRef(null);
  const suppressClick = useRef(false);
  const onPointerDown = (e) => {
    if ((e.pointerType === "mouse" && e.button !== 0) || e.target.closest("[data-no-pan]")) return;
    suppressClick.current = false;
    pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    gesture.current ??= { moved: false, origin: { x: e.clientX, y: e.clientY } };
  };
  const onPointerMove = (e) => {
    const prev = pointers.current.get(e.pointerId);
    const g = gesture.current;
    if (!prev || !g) return;
    const next = { x: e.clientX, y: e.clientY };
    if (!g.moved && pointers.current.size === 1 && Math.hypot(next.x - g.origin.x, next.y - g.origin.y) < 6) return;
    if (!e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.setPointerCapture(e.pointerId);
    g.moved = true;
    markTouched();
    if (pointers.current.size === 1) {
      setView((v) => v && { ...v, tx: v.tx + next.x - prev.x, ty: v.ty + next.y - prev.y });
    } else if (pointers.current.size === 2) {
      const [a0, b0] = [...pointers.current.values()];
      const other = [...pointers.current.entries()].find(([id]) => id !== e.pointerId)[1];
      const r = e.currentTarget.getBoundingClientRect();
      const d0 = Math.hypot(a0.x - b0.x, a0.y - b0.y) || 1;
      const d1 = Math.hypot(next.x - other.x, next.y - other.y) || 1;
      const m0 = [(a0.x + b0.x) / 2 - r.left, (a0.y + b0.y) / 2 - r.top];
      const m1 = [(next.x + other.x) / 2 - r.left, (next.y + other.y) / 2 - r.top];
      setView((v) => {
        if (!v) return v;
        const z = zoomAt(v, d1 / d0, m0[0], m0[1], { min: MIN_ZOOM, max: MAX_ZOOM });
        return { ...z, tx: z.tx + m1[0] - m0[0], ty: z.ty + m1[1] - m0[1] };
      });
    }
    pointers.current.set(e.pointerId, next);
  };
  const onPointerEnd = (e) => {
    pointers.current.delete(e.pointerId);
    if (gesture.current?.moved) suppressClick.current = true;
    if (pointers.current.size === 0) gesture.current = null;
  };
  const onClickCapture = (e) => {
    if (suppressClick.current) {
      suppressClick.current = false;
      e.stopPropagation();
      e.preventDefault();
    }
  };
  return { onPointerDown, onPointerMove, onPointerUp: onPointerEnd, onPointerCancel: onPointerEnd, onClickCapture };
}

export function KnowledgeMap({ model, onOpenItem, onCredentials, initialSelected, inspector = true, label = "Learning atlas", className }) {
  const { user } = useContext(AppContext);
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  const g = model.graph ?? STATIC_GRAPH;
  const base = useMemo(() => atlasLayout(model.targets, g.prereqs, g.name), [model.targets, g]);
  const { layout: L, edges: goalEdges } = useMemo(() => withGoal(base), [base]);
  const routes = useMemo(() => routeEdges(base, model.edges), [base, model.edges]);
  const lastRow = base.rows.at(-1) ?? [];
  const goal = goalView(model);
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
  const start = initialSelected && L.nodes[initialSelected] ? initialSelected : (model.resume?.concept_id ?? model.targets[0]);
  const [selected, setSelected] = useState(start);
  const [focusId, setFocusId] = useState(start);
  const [hover, setHover] = useState(null);
  const [view, setView] = useState(null);
  const [animate, setAnimate] = useState(false);
  const touched = useRef(false);
  const markTouched = useCallback(() => {
    touched.current = true;
    setAnimate(false);
  }, []);
  const pan = usePanZoom(setView, markTouched);

  // Initial view (and re-fit on resize until the learner moves the map): readable scale, focused on the current module.
  useEffect(() => {
    if (!size.w || !size.h || touched.current) return;
    const fit = fitTransform(L, size.w, size.h, { minScale: size.w >= 600 ? 0.74 : 0.6 });
    setView(L.nodes[start] ? revealTransform(fit, L.nodes[start], size.w, size.h, { margin: 72 }) : fit);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [size.w, size.h, L]);
  // Ctrl/⌘ + wheel (and trackpad pinch) zooms; a plain wheel keeps scrolling the page.
  useEffect(() => {
    const el = viewportEl.current;
    if (!el) return undefined;
    const onWheel = (e) => {
      if (!(e.ctrlKey || e.metaKey)) return;
      e.preventDefault();
      const r = el.getBoundingClientRect();
      markTouched();
      setView((v) => v && zoomAt(v, Math.exp(-e.deltaY * 0.0025), e.clientX - r.left, e.clientY - r.top, { min: MIN_ZOOM, max: MAX_ZOOM }));
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [markTouched]);

  const apply = (next) => {
    touched.current = true;
    setAnimate(true);
    setView(next);
  };
  const zoom = (f) => view && apply(zoomAt(view, f, size.w / 2, size.h / 2, { min: MIN_ZOOM, max: MAX_ZOOM }));
  const fit = () => apply(fitTransform(L, size.w, size.h, { minScale: MIN_ZOOM }));
  const reveal = (id) => {
    if (!view || !L.nodes[id]) return;
    const next = revealTransform(view, L.nodes[id], size.w, size.h, { margin: 72 });
    if (next.tx !== view.tx || next.ty !== view.ty) apply(next);
  };
  const select = (id) => {
    setSelected(id);
    setFocusId(id);
    reveal(id);
  };

  function onKeyDown(e) {
    if (e.target.closest("[data-no-pan]")) return;
    if (e.key === "+" || e.key === "=") return e.preventDefault(), zoom(1.2);
    if (e.key === "-" || e.key === "_") return e.preventDefault(), zoom(1 / 1.2);
    if (e.key === "0") return e.preventDefault(), fit();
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
    else if (e.key === "End") target = GOAL_ID;
    else return;
    e.preventDefault();
    if (!target) return;
    setFocusId(target);
    groupRef.current?.querySelector(`[data-node="${target}"]`)?.focus({ preventScroll: true });
  }

  // Hover/focus tracing: the concept, its whole prerequisite chain and what it directly unlocks.
  const lit = useMemo(() => {
    if (!hover || hover === GOAL_ID) return null;
    const anc = g.ancestors(hover, model.targets);
    anc.add(hover);
    return { anc, un: new Set(g.unlocks(hover, model.targets)) };
  }, [hover, model.targets, g]);
  const nodeLit = (id) => !lit || lit.anc.has(id) || lit.un.has(id);
  const edgeLit = (e) => !lit || (lit.anc.has(e.from) && lit.anc.has(e.to)) || (e.from === hover && lit.un.has(e.to));

  // One sticker per parent for refresher routes and merges (several gaps can feed one parent).
  const stickers = useMemo(() => {
    const groups = {};
    for (const e of model.edges) {
      if (e.kind !== "remediation" && e.kind !== "merged") continue;
      const c = routes[`${e.from}->${e.to}`].chip;
      (groups[`${e.to}:${e.kind}`] ||= { kind: e.kind, to: e.to, from: [], xs: [], y: c.y }).xs.push(c.x);
      groups[`${e.to}:${e.kind}`].from.push(e.from);
    }
    return Object.values(groups).map((g) => ({ ...g, x: g.xs.reduce((a, b) => a + b, 0) / g.xs.length }));
  }, [model.edges, routes]);

  const goalEdgeKind = goal.cert ? "done" : "pending";
  const nodes = [...model.targets, GOAL_ID];
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-stretch gap-4">
        <div
          className={cx(
            "relative min-w-0 flex-[999_1_560px] overflow-hidden rounded-panel border-[1.5px] border-line bg-paper bg-[radial-gradient(var(--color-grid)_1.2px,transparent_1.2px)] bg-[size:20px_20px]",
            className ?? "h-[min(880px,80dvh)] min-h-[460px]"
          )}
        >
          <div
            ref={setViewport}
            {...pan}
            onKeyDown={onKeyDown}
            onScroll={(e) => {
              // Focus can scroll an overflow:hidden box; the transform owns positioning, so undo it.
              e.currentTarget.scrollTop = 0;
              e.currentTarget.scrollLeft = 0;
            }}
            className="absolute inset-0 cursor-grab touch-none select-none overflow-hidden active:cursor-grabbing"
          >
            {view && (
              <div
                ref={groupRef}
                role="group"
                aria-label={`${label}: ${model.targets.length} concepts, prerequisites above what they unlock, the certificate at the end. Arrow keys move between concepts, Enter selects, plus and minus zoom, 0 fits.`}
                className={cx("absolute left-0 top-0 origin-top-left", animate && "transition-transform duration-300 ease-out")}
                style={{ width: L.width, height: L.height, transform: `translate(${view.tx}px, ${view.ty}px) scale(${view.s})` }}
                onTransitionEnd={(e) => e.target === e.currentTarget && setAnimate(false)}
              >
                <svg
                  width={L.width}
                  height={L.height}
                  className="absolute inset-0 overflow-visible"
                  fill="none"
                  strokeLinecap="round"
                  aria-hidden="true"
                >
                  <defs>
                    {Object.entries(EDGE).map(([k, s]) => (
                      <marker
                        key={k}
                        id={`${uid}-${k}`}
                        viewBox="0 0 10 10"
                        refX="8.5"
                        refY="5"
                        markerWidth="5"
                        markerHeight="5"
                        orient="auto-start-reverse"
                      >
                        <path d="M0,0.5 L10,5 L0,9.5 z" className={s.fill} />
                      </marker>
                    ))}
                  </defs>
                  {model.edges.map((e) => {
                    const s = EDGE[e.kind];
                    const d = routes[`${e.from}->${e.to}`].d;
                    return (
                      <g key={`${e.from}-${e.to}`} className="transition-opacity duration-200" opacity={edgeLit(e) ? 1 : 0.18}>
                        {(e.kind === "remediation" || e.kind === "merged") && (
                          <path d={d} className="stroke-detour" strokeOpacity="0.16" strokeWidth="10" />
                        )}
                        <path
                          d={d}
                          className={cx(s.stroke, s.flow && "animate-flow")}
                          strokeWidth={s.width}
                          strokeDasharray={s.dash}
                          markerEnd={`url(#${uid}-${e.kind})`}
                        />
                      </g>
                    );
                  })}
                  {goalEdges.map((e) => (
                    <path
                      key={`${e.from}-goal`}
                      d={e.d}
                      className={EDGE[goalEdgeKind].stroke}
                      strokeWidth={EDGE[goalEdgeKind].width}
                      strokeDasharray={EDGE[goalEdgeKind].dash}
                      markerEnd={`url(#${uid}-${goalEdgeKind})`}
                      opacity={lit ? 0.18 : 1}
                    />
                  ))}
                </svg>
                {stickers.map((c) => (
                  <Sticker key={`${c.to}:${c.kind}`} className={c.kind === "remediation" ? "bg-detour" : "bg-mint"} style={{ left: c.x, top: c.y }}>
                    {c.kind === "remediation" ? "Gap found!" : "Merged back"}
                  </Sticker>
                ))}
                {nodes.map((id) => {
                  const isGoal = id === GOAL_ID;
                  const v = isGoal ? { ...goal, isResume: false } : nodeView(model.nodes[id], model);
                  return (
                    <AtlasNode
                      key={id}
                      id={id}
                      p={L.nodes[id]}
                      title={isGoal ? GOAL.name : model.nodes[id].name}
                      view={v}
                      selected={inspector && selected === id}
                      dim={!isGoal && !nodeLit(id)}
                      initial={user?.name?.[0]}
                      focusable={focusId === id}
                      label={isGoal ? `${GOAL.name}, ${goal.sub}` : describeNode(model.nodes[id], model)}
                      onSelect={inspector ? select : () => {}}
                      onHover={setHover}
                      onFocusNode={(nid) => {
                        setFocusId(nid);
                        setHover(nid);
                        reveal(nid);
                      }}
                    />
                  );
                })}
              </div>
            )}
          </div>
          {view && (
            <ZoomControls
              className="absolute left-3.5 top-3.5 z-[6]"
              scale={view.s}
              onIn={() => zoom(1.2)}
              onOut={() => zoom(1 / 1.2)}
              onFit={fit}
              canIn={view.s < MAX_ZOOM - 0.001}
              canOut={view.s > MIN_ZOOM + 0.001}
            />
          )}
        </div>
        {inspector && (
          <ConceptPanel id={selected} model={model} lastRow={lastRow} onSelect={select} onOpenItem={onOpenItem} onCredentials={onCredentials} />
        )}
      </div>
      <MapLegend keyboardHint={inspector} />
    </div>
  );
}
