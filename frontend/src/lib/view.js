/** Next app view. `name` is applied last: callers pass `{ ...view, result }`, whose own `name` must not win. */
export const nextView = (name, extra = {}) => ({ ...extra, name });
