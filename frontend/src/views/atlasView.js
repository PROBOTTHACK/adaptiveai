// Atlas view model: how a concept node (or the certificate goal) reads on the map and in the side panel.
// Keys of `kind` are ui/status.js STATUS keys. Display only; the backend decides every state.
import { ACTIONABLE, actionInBranch, conceptName, prereqs, unlocks } from "../lib/graph.js";
import { pct } from "../lib/format.js";

export const GOAL = { name: "Certificate", group: "Path goal" };

/** Visual kind of a concept node (a key of ui/status.js STATUS) and its one-line status. */
export function nodeView(node, model) {
  const isResume = model.resume?.concept_id === node.id;
  if (node.gap) return { kind: "detour", sub: `Refresher · depth ${node.gap.depth}`, isResume };
  if (node.state === "paused") return { kind: "paused", sub: "Paused · on detour", isResume };
  if (ACTIONABLE.includes(node.state)) {
    const merged = node.item?.branches.some((b) => b.status === "resolved");
    const sub = merged ? "Merged back · retake" : node.state === "in_progress" ? "Continue here" : "Up next";
    return { kind: isResume ? "current" : node.state, sub, isResume };
  }
  if (node.state === "mastered") {
    const conf = model.path.mastery[node.id]?.confidence;
    return { kind: "mastered", sub: node.remediated ? "Mastered · after a detour" : conf != null ? `Mastered · ${pct(conf)}` : "Mastered", isResume };
  }
  if (node.state === "known") return { kind: "known", sub: "Known · skipped", isResume };
  return { kind: "locked", sub: "Locked", isResume };
}

export function goalView(model) {
  const cert = model.path.certificates.find((c) => c.cluster_id === model.path.goal.cluster_id);
  return cert ? { kind: "mastered", sub: "Unlocked", cert } : { kind: "locked", sub: "Finish every stop", cert: null };
}

export function describeNode(node, model) {
  const parts = [node.name, nodeView(node, model).sub];
  if (model.resume?.concept_id === node.id) parts.push("your current module");
  const req = prereqs(node.id)
    .filter((p) => model.nodes[p])
    .map(conceptName);
  if (req.length) parts.push(`requires ${req.join(", ")}`);
  const un = unlocks(node.id, model.targets).map(conceptName);
  if (un.length) parts.push(`unlocks ${un.join(", ")}`);
  return parts.join(". ");
}

export function narrative(node) {
  if (node.state === "paused")
    return "Paused: an assessment found a prerequisite gap. Finish the refresher and this module resumes where you left off.";
  if (node.gap)
    return `A recent assessment found a gap here. Pass this refresher (depth ${node.gap.depth}) and “${node.gap.branch.parentItem.title}” resumes.`;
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
    if (target) return { label: "Take the detour", itemId: target.id, detour: true };
  }
  return null;
}
