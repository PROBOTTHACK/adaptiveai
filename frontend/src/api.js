// Single API module (SPEC section 8). All calls go to /api (the Vite proxy in development, the API itself in a deploy).
// Sign-in is an HttpOnly session cookie set by the server; `session` only remembers who is shown (never a secret).
const BASE = "/api";

export const session = {
  get: () => JSON.parse(localStorage.getItem("user") || "null"),
  set: (u) => localStorage.setItem("user", JSON.stringify(u)),
  clear: () => localStorage.removeItem("user"),
};

/** How long a GET waits before retrying a 503 (the server's database was busy with a background build). */
export const busyRetry = { waitMs: 2000, tries: 2 };
const pause = (ms) => new Promise((r) => setTimeout(r, ms));

async function request(path, { method = "GET", body, signal } = {}) {
  const headers = { "Content-Type": "application/json" };
  const credentials = "same-origin";
  let res = await fetch(BASE + path, { method, headers, credentials, body: body && JSON.stringify(body), signal });
  for (let i = 0; method === "GET" && res.status === 503 && i < busyRetry.tries; i++) {
    await pause(busyRetry.waitMs);
    res = await fetch(BASE + path, { method, headers, credentials, signal });
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const d = data?.detail;
    const msg = typeof d === "string" ? d : Array.isArray(d) ? d.map((e) => e.msg).join("; ") : res.statusText;
    const err = new Error(msg || `HTTP ${res.status}`);
    err.status = res.status;
    throw err;
  }
  return data;
}

export const pdfUrl = (publicId) => `${BASE}/certificates/${publicId}/pdf`;
/** The server's absolute link when PUBLIC_BASE_URL is configured, else this app's own origin (local development). */
export const verifyUrl = (cert) =>
  /^https?:\/\//.test(cert.verify_url ?? "") ? cert.verify_url : `${window.location.origin}/verify/${encodeURIComponent(cert.public_id)}`;

export const api = {
  register: (email, password, name) => request("/auth/register", { method: "POST", body: { email, password, name } }),
  signIn: (email, password) => request("/auth/login", { method: "POST", body: { email, password } }),
  signOut: () => request("/auth/logout", { method: "POST" }),
  me: () => request("/auth/me"),
  clusters: () => request("/clusters"),
  goals: () => request("/goals"),
  createGoal: (cluster_id, deadline, weekly_hours, profile = {}) =>
    request("/goals", { method: "POST", body: { cluster_id, deadline, weekly_hours, profile } }),
  /** Free-text roadmap goal: body from lib/roadmap.js roadmapBody. Returns {goal, job}; the roadmap builds in the background. */
  createRoadmapGoal: (body) => request("/goals", { method: "POST", body }),
  curriculum: (goalId) => request(`/goals/${goalId}/curriculum`),
  rebuildCurriculum: (goalId) => request(`/goals/${goalId}/curriculum/rebuild`, { method: "POST" }),
  job: (jobId) => request(`/jobs/${jobId}`),
  /** Roadmap topics (M6). kind: "diagnostic" | "gate". start -> {attempt_id, questions} or {status: "preparing", job_id}. */
  node: (nodeId) => request(`/nodes/${nodeId}`),
  startNodeTest: (nodeId, kind) => request(`/nodes/${nodeId}/${kind}/start`, { method: "POST" }),
  submitNodeTest: (nodeId, kind, body, { signal } = {}) => request(`/nodes/${nodeId}/${kind}/submit`, { method: "POST", body, signal }),
  learnNode: (nodeId) => request(`/nodes/${nodeId}/learn`, { method: "POST" }),
  completeNode: (nodeId) => request(`/nodes/${nodeId}/complete`, { method: "POST" }),
  syllabus: (nodeId) => request(`/nodes/${nodeId}/syllabus`),
  remedial: (id) => request(`/remedial/${id}`),
  monitor: (goalId) => request(`/goals/${goalId}/monitor`),
  /** "Why?" drawer (M9a): decisions + submitted tests, newest first; nodeId optional. */
  decisions: (goalId, nodeId) => request(`/goals/${goalId}/decisions${nodeId ? `?node=${nodeId}` : ""}`),
  /** AI usage dashboard (M9a). */
  usage: (days = 7, goalId, scope = "mine") => request(`/usage?days=${days}&scope=${scope}${goalId ? `&goal=${goalId}` : ""}`),
  intentExamples: (goalId) => request(`/goals/${goalId}/intent/examples`),
  intent: (goalId, text) => request(`/goals/${goalId}/intent`, { method: "POST", body: { text } }),
  confirmIntent: (goalId, decisionId) => request(`/goals/${goalId}/intent/${decisionId}/confirm`, { method: "POST" }),
  acceptReplan: (goalId, decisionId) => request(`/goals/${goalId}/replan/accept`, { method: "POST", body: { decision_id: decisionId } }),
  dismissReplan: (goalId, decisionId) => request(`/goals/${goalId}/replan/dismiss`, { method: "POST", body: { decision_id: decisionId } }),
  remedialRead: (id) => request(`/remedial/${id}/lesson/complete`, { method: "POST" }),
  remedialStart: (id) => request(`/remedial/${id}/test/start`, { method: "POST" }),
  remedialSubmit: (id, body, { signal } = {}) => request(`/remedial/${id}/test/submit`, { method: "POST", body, signal }),
  nodeLesson: (nodeId, key) => request(`/nodes/${nodeId}/lessons/${encodeURIComponent(key)}`),
  completeLesson: (nodeId, key, minutes) =>
    request(`/nodes/${nodeId}/lessons/${encodeURIComponent(key)}/complete`, { method: "POST", body: { minutes_spent: minutes } }),
  submitDiagnostic: (goalId, answers) => request(`/goals/${goalId}/diagnostic`, { method: "POST", body: { answers } }),
  path: (goalId) => request(`/goals/${goalId}/path`),
  module: (itemId, { signal } = {}) => request(`/items/${itemId}/module`, { signal }),
  startTest: (itemId) => request(`/items/${itemId}/test/start`, { method: "POST" }),
  submitTest: (itemId, attempt_id, answers, { signal } = {}) =>
    request(`/items/${itemId}/test/submit`, { method: "POST", body: { attempt_id, answers }, signal }),
  verify: (publicId) => request(`/verify/${publicId}`),
};
