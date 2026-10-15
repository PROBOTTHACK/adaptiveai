// Assessment submission: at most one request in flight, a bounded wait, never an automatic retry,
// and an honest classification of the outcome. The server grades and decides; this only reports what is known.
export const SUBMIT_TIMEOUT_MS = 20000;

export class TimeoutError extends Error {
  constructor() {
    super("The server didn't answer in time.");
    this.name = "TimeoutError";
  }
}

/** Map a failed submit to what we actually know about the attempt. */
export function classifySubmitError(e) {
  if (e?.status === 409 && /already submitted/i.test(e.message)) return { kind: "already_graded" };
  if (e?.status === 409) return { kind: "stale", message: e.message };
  if (e?.status && e.status < 500) return { kind: "rejected", status: e.status, message: e.message };
  // Timeout, dropped connection or 5xx: the server may or may not have graded it.
  return { kind: "uncertain", reason: e?.name === "TimeoutError" ? "timeout" : e?.status ? "server" : "network" };
}

/**
 * Returns submit(send): calls send(signal) once, aborts after timeoutMs and resolves to
 * {kind: "graded", result} or a classified failure (never rejects). A call while one is in flight
 * returns the same promise; after a graded result no further request is ever sent.
 */
export function createSubmitter({ timeoutMs = SUBMIT_TIMEOUT_MS, setTimer = setTimeout, clearTimer = clearTimeout } = {}) {
  let inFlight = null;
  let graded = null;
  return function submit(send) {
    if (graded) return Promise.resolve(graded);
    if (inFlight) return inFlight;
    const ctrl = new AbortController();
    let timedOut = false;
    const timer = setTimer(() => {
      timedOut = true;
      ctrl.abort();
    }, timeoutMs);
    inFlight = Promise.resolve()
      .then(() => send(ctrl.signal))
      .then((result) => (graded = { kind: "graded", result }))
      .catch((e) => classifySubmitError(timedOut ? new TimeoutError() : e))
      .finally(() => {
        clearTimer(timer);
        inFlight = null;
      });
    return inFlight;
  };
}
