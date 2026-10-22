// Content blocks: code sample with copy, concept row (status dot + name + state), numbered steps.
import { useCopy } from "../lib/hooks.js";
import * as I from "./icons.jsx";
import { Dot, IconDisc, cx } from "./primitives.jsx";

/** Dark code window with traffic-light dots, a caption and a copy button. */
export function CodeBlock({ code, caption }) {
  const [copied, copy] = useCopy();
  return (
    <figure className="m-0 overflow-hidden rounded-[18px] bg-ink-raised">
      <figcaption className="flex items-center gap-1.5 border-b border-ink-edge px-3.5 py-2.5">
        <Dot size="md" className="bg-detour" />
        <Dot size="md" className="bg-sun" />
        <Dot size="md" className="bg-mastery-bright" />
        <span className="ml-2 min-w-0 flex-1 truncate font-mono text-xs text-ink-ghost">{caption}</span>
        <button
          type="button"
          onClick={() => copy(code)}
          className="inline-flex cursor-pointer items-center gap-1.5 rounded-full px-2.5 py-1 font-mono text-xs text-ink-ghost hover:bg-white/10 hover:text-white"
        >
          {copied === code ? <I.Check className="size-3.5" /> : <I.Copy className="size-3.5" />}
          {copied === code ? "Copied" : copied === "error" ? "Copy failed" : "Copy"}
        </button>
      </figcaption>
      <pre className="m-0 overflow-x-auto px-[18px] py-4 font-mono text-[13.5px] leading-[1.7] text-ink-code">
        <code>{code}</code>
      </pre>
      <span className="sr-only" aria-live="polite">
        {copied === code ? "Code copied to clipboard" : ""}
      </span>
    </figure>
  );
}

/** One concept in a list: status dot, name, state label. With `onClick` it is a button. */
export function ConceptRow({ dot, title, meta, current = false, onClick }) {
  const Tag = onClick ? "button" : "div";
  return (
    <Tag
      {...(onClick ? { type: "button", onClick } : {})}
      className={cx(
        "flex min-h-11 w-full items-center gap-2.5 rounded-[14px] px-3 py-2 text-left",
        current ? "bg-accent-ring" : "bg-canvas",
        onClick && "cursor-pointer hover:bg-canvas-deep"
      )}
    >
      <Dot size="md" className={dot} />
      <span className="flex-1 text-[15px] font-semibold">{title}</span>
      <span className="text-[13px] font-semibold text-ink-faint">{meta}</span>
    </Tag>
  );
}

const NUMBER = { outline: ["step", "border-2 border-ink text-xs"], solid: ["num", "bg-ink text-white"] };

/** Step / section number in a disc: `outline` (lists) or `solid` (section headings). */
export function NumberBadge({ n, tone = "outline", className }) {
  const [size, look] = NUMBER[tone];
  return (
    <IconDisc size={size} className={cx(look, className)}>
      {n}
    </IconDisc>
  );
}

/** Numbered list with outlined number badges. */
export function Steps({ items }) {
  return (
    <ol className="m-0 flex list-none flex-col gap-2.5 p-0">
      {items.map((s, i) => (
        <li key={i} className="flex items-start gap-2.5">
          <NumberBadge n={i + 1} className="mt-0.5" />
          <span className="text-ink-soft">{s}</span>
        </li>
      ))}
    </ol>
  );
}
