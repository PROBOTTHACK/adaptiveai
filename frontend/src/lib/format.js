export const pct = (x) => `${Math.round(x * 100)}%`;
export const hours = (h) => `${Math.round(h * 10) / 10} h`;
export const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

const day = (iso) => new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);

export const fmtDate = (iso, style = "medium") =>
  day(iso).toLocaleDateString(
    undefined,
    style === "long"
      ? { day: "numeric", month: "long", year: "numeric" }
      : style === "short"
        ? { day: "numeric", month: "short" }
        : { day: "numeric", month: "short", year: "numeric" }
  );

export function daysUntil(iso) {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  return Math.round((day(iso) - today) / 86400000);
}

export const daysLabel = (n) =>
  n > 1 ? `${n} days left` : n === 1 ? "1 day left" : n === 0 ? "due today" : `${-n} days overdue`;
