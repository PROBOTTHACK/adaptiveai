// One visual vocabulary for every learning state. Map nodes, route stops, chips, dots and the legend all read from here,
// so a state looks the same everywhere. Keys match item statuses / model node states (lib/graph.js) plus two view kinds:
// `current` (the module to resume) and `detour` (a concept whose refresher is open).
import * as I from "./icons.jsx";

export const STATUS = {
  current: {
    label: "Up next",
    chip: "accent",
    dot: "bg-accent",
    disc: "bg-accent text-white",
    glyph: I.Play,
    surface: "border-2 border-ink bg-white shadow-current",
    sub: "text-accent",
  },
  available: {
    label: "Unlocked",
    chip: "accent",
    dot: "bg-accent",
    disc: "bg-ink text-white",
    glyph: I.ArrowRight,
    surface: "border-2 border-ink bg-white shadow-node",
    sub: "text-ink-soft",
  },
  in_progress: {
    label: "In progress",
    chip: "accent",
    dot: "bg-accent",
    disc: "bg-accent text-white",
    glyph: I.Play,
    surface: "border-2 border-ink bg-white shadow-node",
    sub: "text-accent",
  },
  mastered: {
    label: "Mastered",
    chip: "mastery",
    dot: "bg-mastery",
    disc: "bg-mint text-mastery-deep",
    glyph: I.Check,
    surface: "border-[1.5px] border-line bg-white shadow-node",
    sub: "text-mastery-deep",
  },
  passed: {
    label: "Passed",
    chip: "mastery",
    dot: "bg-mastery",
    disc: "bg-mint text-mastery-deep",
    glyph: I.Check,
    surface: "border-[1.5px] border-line bg-white shadow-node",
    sub: "text-mastery-deep",
  },
  known: {
    label: "Known · tested out",
    chip: "known",
    dot: "bg-known",
    disc: "bg-known-soft text-known-deep",
    glyph: I.Skip,
    surface: "border-[1.5px] border-line bg-white shadow-node",
    sub: "text-ink-faint",
  },
  paused: {
    label: "Paused",
    chip: "detourSoft",
    dot: "bg-detour",
    disc: "bg-detour text-ink",
    glyph: I.Pause,
    surface: "border-2 border-detour bg-detour-soft",
    sub: "text-detour-deep",
  },
  detour: {
    label: "Refresher in progress",
    chip: "detourSoft",
    dot: "bg-detour",
    disc: "bg-peach text-ink",
    glyph: I.Wrench,
    surface: "border-2 border-dashed border-detour bg-detour-wash shadow-detour",
    sub: "text-detour-deep",
  },
  locked: {
    label: "Locked",
    chip: "locked",
    dot: "bg-locked-line",
    disc: "bg-locked text-ink-faint",
    glyph: I.Lock,
    surface: "border-[1.5px] border-line bg-locked-wash",
    sub: "text-ink-faint",
  },
};

export const statusOf = (key) => STATUS[key] ?? STATUS.locked;

/** Connector styles for the atlas (edge kinds from lib/graph.js buildModel) and its legend. */
export const EDGE = {
  done: { stroke: "stroke-mastery", fill: "fill-mastery", width: 3, label: "Prerequisite met" },
  open: { stroke: "stroke-accent", fill: "fill-accent", width: 3, label: "Route ahead" },
  pending: { stroke: "stroke-locked-line", fill: "fill-locked-line", width: 2.5, dash: "6 7", label: "Not yet reachable" },
  remediation: { stroke: "stroke-detour", fill: "fill-detour", width: 3.5, dash: "9 7", flow: true, label: "Detour route" },
  merged: { stroke: "stroke-detour", fill: "fill-detour", width: 3.5, label: "Merged back" },
};
