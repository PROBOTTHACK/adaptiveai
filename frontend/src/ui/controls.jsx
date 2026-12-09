// Controls: tab toggle, text field, zoom stack, keyboard hint.
import { useId } from "react";
import * as I from "./icons.jsx";
import { cx } from "./primitives.jsx";

/** Accessible tab switcher (roving tabindex, arrow keys). Panels use id `${base}-panel`. */
export function ToggleGroup({ value, onChange, options, label, base }) {
  const auto = useId();
  const id = base ?? auto;
  function onKeyDown(e) {
    const i = options.findIndex((o) => o.value === value);
    const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const o = options[(i + step + options.length) % options.length];
    onChange(o.value);
    document.getElementById(`${id}-tab-${o.value}`)?.focus();
  }
  return (
    <div role="tablist" aria-label={label} onKeyDown={onKeyDown} className="inline-flex gap-1 rounded-[26px] bg-canvas-deep p-[5px]">
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button
            key={o.value}
            id={`${id}-tab-${o.value}`}
            type="button"
            role="tab"
            aria-selected={on}
            aria-controls={`${id}-panel`}
            tabIndex={on ? 0 : -1}
            onClick={() => onChange(o.value)}
            className={cx(
              "inline-flex h-11 cursor-pointer items-center gap-2 rounded-full px-4 font-bold text-ink transition-[background-color,box-shadow] duration-150",
              on ? "bg-white shadow-tab" : "hover:bg-white/50"
            )}
          >
            {o.icon && <o.icon />}
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

/** Pill-shaped labelled input. Extra props go to the <input>. */
export function TextField({ label, hint, mono = false, className, inputClassName, ...props }) {
  const id = useId();
  return (
    <div className={cx("flex flex-col gap-2", className)}>
      <label htmlFor={id} className="text-sm font-bold">
        {label}
      </label>
      <input
        id={id}
        className={cx(
          "h-14 w-full rounded-full border-[1.5px] border-ink bg-white px-5 text-[17px] text-ink placeholder:text-ink-ghost",
          mono && "font-mono text-base",
          inputClassName
        )}
        {...props}
      />
      {hint && <div className="text-sm text-ink-faint">{hint}</div>}
    </div>
  );
}

/** Multi-line TextField (rounded box). Extra props go to the <textarea>. */
export function TextArea({ label, hint, className, rows = 3, ...props }) {
  const id = useId();
  return (
    <div className={cx("flex flex-col gap-2", className)}>
      <label htmlFor={id} className="text-sm font-bold">
        {label}
      </label>
      <textarea
        id={id}
        rows={rows}
        className="w-full resize-y rounded-[24px] border-[1.5px] border-ink bg-white px-5 py-4 text-[17px] text-ink placeholder:text-ink-ghost"
        {...props}
      />
      {hint && <div className="text-sm text-ink-faint">{hint}</div>}
    </div>
  );
}

/** TextField's look for a native <select> of {value, label} options. Extra props go to the <select>. */
export function SelectField({ label, options, className, ...props }) {
  const id = useId();
  return (
    <div className={cx("flex flex-col gap-2", className)}>
      <label htmlFor={id} className="text-sm font-bold">
        {label}
      </label>
      <select id={id} className="h-14 w-full cursor-pointer rounded-full border-[1.5px] border-ink bg-white px-5 text-[17px] text-ink" {...props}>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </div>
  );
}

function ZoomButton({ label, icon: Icon, onClick, disabled }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={onClick}
      className="grid size-11 cursor-pointer place-items-center border-t border-canvas-deep bg-white text-ink first:border-t-0 disabled:cursor-not-allowed disabled:text-locked-line"
    >
      <Icon />
    </button>
  );
}

/** Zoom in / out / fit stack with the current scale. Marked data-no-pan so the map doesn't start a drag. */
export function ZoomControls({ scale, onIn, onOut, onFit, canIn = true, canOut = true, className }) {
  return (
    <div data-no-pan className={cx("flex flex-col overflow-hidden rounded-2xl border-[1.5px] border-line bg-white shadow-float", className)}>
      <ZoomButton label="Zoom in" icon={I.Plus} onClick={onIn} disabled={!canIn} />
      <ZoomButton label="Zoom out" icon={I.Minus} onClick={onOut} disabled={!canOut} />
      <ZoomButton label="Fit map to view" icon={I.Fit} onClick={onFit} />
      <span aria-live="polite" className="grid h-7 place-items-center border-t border-canvas-deep font-mono text-[11px] tabular-nums text-ink-faint">
        <span className="sr-only">Zoom </span>
        {Math.round(scale * 100)}%
      </span>
    </div>
  );
}

export function Kbd({ children }) {
  return <kbd className="rounded-md border border-line bg-white px-1.5 py-0.5 font-mono text-[11px] text-ink-muted shadow-node">{children}</kbd>;
}
