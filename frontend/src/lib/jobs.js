// Background jobs (M4): poll GET /jobs/{id} until done or failed, and the build checklist. No imports.

export const POLL_MS = 2000;
export const BUILD_TIMEOUT_MS = 180000; // the backend's live budgets are 15 + 60 s; leave room for a busy server

export const BUILD_STAGES = [
  { key: "reading", label: "Reading your goal" },
  { key: "researching", label: "Researching the role" },
  { key: "designing", label: "Choosing the topics" },
  { key: "checking", label: "Checking the plan against your time" },
  { key: "scheduling", label: "Scheduling your weeks" },
];

export class JobFailedError extends Error {
  constructor(job) {
    super(job?.error || "The build failed. Try again.");
    this.name = "JobFailedError";
    this.job = job;
  }
}

export class JobTimeoutError extends Error {
  constructor() {
    super("This is taking longer than expected. You can leave this page: the build keeps running, and the roadmap appears here when it's ready.");
    this.name = "JobTimeoutError";
  }
}

/**
 * Poll fetchJob() every intervalMs. onProgress(job) gets every answer. Resolves with the job when it is done; rejects with
 * JobFailedError (job.error is learner-safe), JobTimeoutError after timeoutMs, or the fetch error. Returns {promise, cancel}.
 */
export function pollJob(
  fetchJob,
  { intervalMs = POLL_MS, timeoutMs = BUILD_TIMEOUT_MS, onProgress = () => {}, setTimer = setTimeout, clearTimer = clearTimeout, now = Date.now } = {}
) {
  let stopped = false;
  let timer = null;
  const started = now();
  const promise = new Promise((resolve, reject) => {
    const settle = (fn, value) => {
      stopped = true;
      fn(value);
    };
    const tick = async () => {
      timer = null;
      if (stopped) return;
      let job;
      try {
        job = await fetchJob();
      } catch (e) {
        if (!stopped) settle(reject, e);
        return;
      }
      if (stopped) return;
      onProgress(job);
      if (job.status === "done") settle(resolve, job);
      else if (job.status === "failed") settle(reject, new JobFailedError(job));
      else if (now() - started >= timeoutMs) settle(reject, new JobTimeoutError());
      else timer = setTimer(tick, intervalMs);
    };
    tick();
  });
  return {
    promise,
    cancel: () => {
      stopped = true;
      if (timer !== null) clearTimer(timer);
    },
  };
}

/** The checklist: each stage done / active / pending from a job's progress {done, of} and status. */
export function stageList(job) {
  const done = job?.progress?.done ?? 0;
  return BUILD_STAGES.map((s, i) => ({
    ...s,
    state: job?.status === "done" || i < done - 1 ? "done" : i === done - 1 ? "active" : "pending",
  }));
}

/** 0..1 for the progress meter. */
export function jobRatio(job) {
  if (job?.status === "done") return 1;
  const { done = 0, of = BUILD_STAGES.length } = job?.progress ?? {};
  return of > 0 ? Math.min(1, Math.max(0, (done - 0.5) / of)) : 0;
}
