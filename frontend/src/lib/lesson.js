// Lesson loading: a live lesson can take a while (the backend caps generation at 90s), so say so after a few
// seconds and give up after a bound that is safely above the backend's. Retrying is safe: the endpoint is a GET and
// a finished live lesson is cached server-side.
export const SLOW_AFTER_MS = 4000;
export const LESSON_TIMEOUT_MS = 120000;

export class LessonTimeoutError extends Error {
  constructor() {
    super("The lesson is taking longer than expected. Trying again is safe: once it's generated, it opens straight away.");
    this.name = "TimeoutError";
  }
}

/**
 * Call send(signal) once. onSlow() fires if no answer within slowAfterMs; after timeoutMs the request is aborted and the
 * promise rejects with LessonTimeoutError. Returns {promise, cancel}; cancel() aborts quietly (for unmounts).
 */
export function loadWithDeadline(
  send,
  { slowAfterMs = SLOW_AFTER_MS, timeoutMs = LESSON_TIMEOUT_MS, onSlow = () => {}, setTimer = setTimeout, clearTimer = clearTimeout } = {}
) {
  const ctrl = new AbortController();
  let timedOut = false;
  const slow = setTimer(onSlow, slowAfterMs);
  const limit = setTimer(() => {
    timedOut = true;
    ctrl.abort();
  }, timeoutMs);
  const done = () => {
    clearTimer(slow);
    clearTimer(limit);
  };
  const promise = Promise.resolve()
    .then(() => send(ctrl.signal))
    .then(
      (data) => {
        done();
        if (timedOut) throw new LessonTimeoutError();
        return data;
      },
      (e) => {
        done();
        throw timedOut ? new LessonTimeoutError() : e;
      }
    );
  return {
    promise,
    cancel: () => {
      done();
      ctrl.abort();
    },
  };
}
