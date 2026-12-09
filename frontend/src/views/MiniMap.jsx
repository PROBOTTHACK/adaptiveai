// Small static rendering of a concept set on a dark tile (goal cards, track picker).
import { useMemo } from "react";
import { STATIC_GRAPH } from "../lib/graph.js";

const MINI_FILL = { known: "fill-known", mastered: "fill-mastery", in_progress: "fill-accent", available: "fill-accent", paused: "fill-detour" };

/** `graph`: the goal's graph object (lib/graph.js); the MERN catalog when omitted. */
export function MiniMap({ ids, graph = STATIC_GRAPH, stateOf = () => "locked", gapOf = () => false, label, className }) {
  const cols = useMemo(() => graph.levels(ids), [ids, graph]);
  const R = Math.max(1, ...cols.map((c) => c.length));
  const pos = {};
  cols.forEach((col, li) => col.forEach((id, i) => (pos[id] = [10 + li * 44, 10 + (i + (R - col.length) / 2) * 24])));
  const w = 20 + (cols.length - 1) * 44;
  const h = 20 + (R - 1) * 24;
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className={className} role="img" aria-label={label}>
      {ids.flatMap((to) =>
        graph
          .prereqs(to)
          .filter((p) => pos[p])
          .map((p) => (
            <line
              key={`${p}-${to}`}
              x1={pos[p][0]}
              y1={pos[p][1]}
              x2={pos[to][0]}
              y2={pos[to][1]}
              className={["known", "mastered"].includes(stateOf(p)) ? "stroke-mastery-bright" : "stroke-white/20"}
              strokeWidth="1.5"
            />
          ))
      )}
      {ids.map((id) => (
        <g key={id}>
          {gapOf(id) && (
            <circle cx={pos[id][0]} cy={pos[id][1]} r="8.5" className="fill-none stroke-detour" strokeWidth="1.5" strokeDasharray="2 2" />
          )}
          <circle cx={pos[id][0]} cy={pos[id][1]} r="5.5" className={MINI_FILL[stateOf(id)] ?? "fill-ink-line"}>
            <title>{graph.name(id)}</title>
          </circle>
        </g>
      ))}
    </svg>
  );
}
