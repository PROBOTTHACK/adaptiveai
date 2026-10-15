// Single API module (SPEC section 8). All calls go through the Vite /api proxy.
const BASE = "/api";

export const session = {
  get: () => JSON.parse(localStorage.getItem("user") || "null"),
  set: (u) => localStorage.setItem("user", JSON.stringify(u)),
  clear: () => localStorage.removeItem("user"),
};

async function request(path, { method = "GET", body, signal } = {}) {
  const user = session.get();
  const headers = { "Content-Type": "application/json" };
  if (user) headers["X-User-Id"] = String(user.user_id);
  const res = await fetch(BASE + path, { method, headers, body: body && JSON.stringify(body), signal });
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
export const verifyUrl = (publicId) => `${window.location.origin}/verify/${publicId}`;

export const api = {
  login: (name) => request("/login", { method: "POST", body: { name } }),
  clusters: () => request("/clusters"),
  goals: () => request("/goals"),
  createGoal: (cluster_id, deadline, weekly_hours) =>
    request("/goals", { method: "POST", body: { cluster_id, deadline, weekly_hours } }),
  submitDiagnostic: (goalId, answers) => request(`/goals/${goalId}/diagnostic`, { method: "POST", body: { answers } }),
  path: (goalId) => request(`/goals/${goalId}/path`),
  module: (itemId) => request(`/items/${itemId}/module`),
  startTest: (itemId) => request(`/items/${itemId}/test/start`, { method: "POST" }),
  submitTest: (itemId, attempt_id, answers, { signal } = {}) =>
    request(`/items/${itemId}/test/submit`, { method: "POST", body: { attempt_id, answers }, signal }),
  verify: (publicId) => request(`/verify/${publicId}`),
};
