// Per-concept icon and pastel, so a concept is recognisable on the atlas, the diagnostic summary and the lesson.
import * as I from "./icons.jsx";

const LOOK = {
  html_basics: { icon: I.Markup, fill: "bg-sky" },
  css_basics: { icon: I.Brush, fill: "bg-peach" },
  js_basics: { icon: I.Braces, fill: "bg-lilac" },
  js_functions: { icon: I.Parens, fill: "bg-lilac" },
  js_async: { icon: I.Hourglass, fill: "bg-butter" },
  js_fetch: { icon: I.Cloud, fill: "bg-sky" },
  react_basics: { icon: I.Markup, fill: "bg-mint" },
  react_hooks: { icon: I.Toggle, fill: "bg-peach" },
  react_data_fetching: { icon: I.Database, fill: "bg-butter" },
};
const FALLBACK = { icon: I.Book, fill: "bg-canvas-deep" };

export const conceptLook = (id) => LOOK[id] ?? FALLBACK;

/** Rotating pastel backgrounds for question cards, matching the order of the mockup. */
const PASTELS = ["bg-butter", "bg-sky", "bg-peach", "bg-mint", "bg-lilac"];
export const pastelAt = (i) => PASTELS[i % PASTELS.length];
