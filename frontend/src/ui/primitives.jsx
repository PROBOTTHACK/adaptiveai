// Design-system primitives: button, card, heading, kicker, chip, dot, icon disc, sticker.
// Views compose these and never restyle a button, chip or card by hand; add a variant here instead.
import * as I from "./icons.jsx";
import { statusOf } from "./status.js";

export const cx = (...c) => c.filter(Boolean).join(" ");

const BUTTON_SIZE = {
  sm: { box: "h-11 gap-2 px-4 text-[15px]", withDisc: "pr-1.5", disc: "size-8", balance: "pl-8" },
  md: { box: "h-12 gap-2.5 px-5", withDisc: "pr-1.5", disc: "size-9", balance: "pl-9" },
  lg: { box: "h-14 gap-3 px-6", withDisc: "pr-2", disc: "size-10", balance: "pl-10" },
  xl: { box: "h-[60px] gap-3 px-6 text-[17px]", withDisc: "pr-2", disc: "size-11", balance: "pl-11" },
  hero: { box: "h-16 gap-2.5 px-6 text-[17px]", withDisc: "pr-2", disc: "size-12", balance: "pl-12" },
};
const BUTTON_VARIANT = {
  primary: { box: "lift bg-ink text-white", disc: "bg-white text-ink" },
  accent: { box: "lift bg-accent text-white", disc: "bg-white text-accent" },
  detour: { box: "lift bg-detour text-ink", disc: "bg-ink text-white" },
  light: { box: "lift bg-white text-ink", disc: "bg-butter text-ink" },
  outline: { box: "border-2 border-ink bg-transparent text-ink hover:bg-ink/5", disc: "bg-ink text-white" },
  outlineLight: { box: "border-2 border-white bg-transparent text-white hover:bg-white/10", disc: "bg-white text-ink" },
  ghost: { box: "bg-transparent text-ink-faint hover:text-ink", disc: "bg-ink text-white" },
  muted: { box: "bg-canvas-deep text-ink-muted", disc: "bg-white text-ink" },
};
const DISC_GLYPH = { arrow: I.ArrowRight, play: I.Play };

/**
 * The one button. `icon` / `iconRight` are plain glyphs; `arrow` adds the trailing round disc ("arrow" or "play") and
 * `disc` overrides its colours. `round` makes an icon-only circle (give it an aria-label). On a `block` button the disc
 * sits in the right corner and the label stays centred.
 * Renders an <a> with `as="a"`. `loading` shows a spinner and blocks clicks.
 */
export function Button({
  as: Tag = "button",
  variant = "primary",
  size = "lg",
  icon: Icon,
  iconRight: IconRight,
  arrow,
  disc,
  loading = false,
  block = false,
  round = false,
  className,
  children,
  disabled,
  ...props
}) {
  const s = BUTTON_SIZE[size];
  const v = BUTTON_VARIANT[variant];
  const Glyph = arrow && DISC_GLYPH[arrow === true ? "arrow" : arrow];
  const extra = Tag === "button" ? { type: "button", disabled: disabled || loading } : {};
  return (
    <Tag
      {...extra}
      aria-busy={loading || undefined}
      className={cx(
        "inline-flex shrink-0 cursor-pointer select-none items-center justify-center whitespace-nowrap rounded-full font-bold transition-colors duration-150",
        "disabled:cursor-not-allowed disabled:opacity-40",
        s.box,
        Glyph && s.withDisc,
        round && "aspect-square px-0",
        v.box,
        block && "w-full",
        className
      )}
      {...props}
    >
      {loading ? (
        <span aria-hidden="true" className="size-4 animate-spin rounded-full border-2 border-current border-r-transparent" />
      ) : (
        Icon && <Icon />
      )}
      {block && Glyph ? <span className={cx("flex-1 text-center", s.balance)}>{children}</span> : children}
      {IconRight && !loading && <IconRight />}
      {Glyph && (
        <span aria-hidden="true" className={cx("grid shrink-0 place-items-center rounded-full", s.disc, disc ?? v.disc)}>
          <Glyph className={arrow === "play" ? "size-3.5" : "size-[18px]"} />
        </span>
      )}
    </Tag>
  );
}

const CARD_TONE = {
  surface: "border-[1.5px] border-line bg-white",
  outline: "border-2 border-ink bg-white",
  ink: "bg-ink text-white",
  canvas: "bg-canvas",
  butter: "bg-butter",
  sky: "bg-sky",
  peach: "bg-peach",
  mint: "bg-mint",
  lilac: "bg-lilac",
  detour: "border-[1.5px] border-dashed border-detour bg-detour-soft",
  detourWash: "border-[1.5px] border-dashed border-detour-edge bg-detour-wash",
};
const CARD_RADIUS = { tile: "rounded-tile", card: "rounded-card", panel: "rounded-panel", hero: "rounded-hero" };
const CARD_PAD = { none: "", sm: "p-4", md: "p-6", lg: "p-[clamp(22px,4vw,40px)]" };

/** Every surface: white bordered panels, dark heroes, pastel tiles. */
export function Card({ as: Tag = "div", tone = "surface", radius = "panel", pad = "md", className, children, ...props }) {
  return (
    <Tag className={cx(CARD_TONE[tone], CARD_RADIUS[radius], CARD_PAD[pad], className)} {...props}>
      {children}
    </Tag>
  );
}

const HEADING = {
  hero: "text-[clamp(40px,5vw,64px)] font-extrabold leading-[1.02] tracking-[-0.03em]",
  xl: "text-[clamp(34px,4.4vw,56px)] font-extrabold leading-none tracking-[-0.03em]",
  lg: "text-[clamp(30px,4vw,46px)] font-extrabold leading-[1.05] tracking-[-0.03em]",
  section: "text-[clamp(26px,2.6vw,34px)] font-extrabold leading-[1.1] tracking-[-0.02em]",
  md: "text-[clamp(24px,3vw,34px)] font-bold leading-[1.2] tracking-[-0.02em]",
  sm: "text-[clamp(22px,2.4vw,26px)] font-extrabold leading-[1.15] tracking-[-0.02em]",
  xs: "text-[19px] font-bold leading-snug",
  xxs: "text-[17px] font-bold leading-snug",
};

export function Heading({ as: Tag = "h2", size = "md", className, children, ...props }) {
  return (
    <Tag className={cx("m-0 text-balance font-display", HEADING[size], className)} {...props}>
      {children}
    </Tag>
  );
}

const KICKER_TONE = {
  faint: "text-ink-faint",
  soft: "text-ink-soft",
  ink: "text-ink",
  onInk: "text-accent-light",
  onInkDetour: "text-detour-light",
  mastery: "text-mastery-deep",
  detour: "text-detour-ink",
};

const KICKER_SIZE = { sm: "text-xs font-bold", md: "text-[13px] font-extrabold" };

/** Small uppercase label above a heading. */
export function Kicker({ as: Tag = "p", tone = "faint", size = "sm", className, children }) {
  return <Tag className={cx("m-0 uppercase tracking-[0.14em]", KICKER_SIZE[size], KICKER_TONE[tone], className)}>{children}</Tag>;
}

const CHIP_TONE = {
  outline: "border-[1.5px] border-ink bg-white text-ink",
  glass: "bg-white/75 text-ink",
  ink: "bg-ink text-white",
  accent: "bg-accent-ring text-ink",
  mastery: "bg-mastery-soft text-mastery-deep",
  detour: "bg-detour text-ink",
  detourSoft: "bg-detour-pill text-detour-text",
  known: "bg-known-soft text-known-text",
  locked: "bg-canvas-deep text-ink-muted",
  butter: "bg-butter text-ink",
  sky: "bg-sky text-ink",
  peach: "bg-peach text-ink",
  mint: "bg-mint text-ink",
  lilac: "bg-lilac text-ink",
};
const CHIP_SIZE = {
  sm: "h-[26px] gap-1.5 px-2.5 text-xs",
  md: "h-[30px] gap-1.5 px-3 text-[13px]",
  lg: "h-9 gap-2 px-3.5 text-sm",
  xl: "h-10 gap-2 px-4 text-sm",
};

/** Rounded label. `dot` is a colour class for a leading status dot. */
export function Chip({ tone = "outline", size = "md", icon: Icon, dot, mono = false, className, children }) {
  return (
    <span
      className={cx(
        "inline-flex shrink-0 items-center whitespace-nowrap rounded-full font-bold",
        CHIP_TONE[tone],
        CHIP_SIZE[size],
        mono && "font-mono font-medium",
        className
      )}
    >
      {dot && <Dot className={dot} />}
      {Icon && <Icon className="size-3.5" />}
      {children}
    </span>
  );
}

/** Chip for a learning state (see ui/status.js). */
export function StatusChip({ status, label, size }) {
  const s = statusOf(status);
  return (
    <Chip tone={s.chip} size={size} dot={s.dot}>
      {label ?? s.label}
    </Chip>
  );
}

const DOT_SIZE = { sm: "size-2", md: "size-2.5", lg: "size-[22px]" };

export function Dot({ size = "sm", className }) {
  return <span aria-hidden="true" className={cx("inline-block shrink-0 rounded-full", DOT_SIZE[size], className)} />;
}

const DISC_SIZE = {
  xs: ["size-[22px]", "size-3"],
  step: ["size-[26px]", "size-3"],
  sm: ["size-8", "size-4"],
  num: ["size-9", "size-4"],
  md: ["size-10", "size-5"],
  lg: ["size-[46px]", "size-5"],
  panel: ["size-12", "size-6"],
  xl: ["size-[52px]", "size-[22px]"],
  xxl: ["size-[72px]", "size-[30px]"],
};

/** Round (or rounded-square) badge holding an icon or a short label such as a step number. */
export function IconDisc({ icon: Icon, size = "md", square = false, className, children, ...props }) {
  const [box, glyph] = DISC_SIZE[size];
  return (
    <span
      aria-hidden={props["aria-label"] ? undefined : "true"}
      className={cx("grid shrink-0 place-items-center font-display font-extrabold", square ? "rounded-2xl" : "rounded-full", box, className)}
      {...props}
    >
      {Icon ? <Icon className={glyph} /> : children}
    </span>
  );
}

/** Tilted label pinned onto the atlas ("Gap found!", "Merged back"). Position with `style`. */
export function Sticker({ className, style, children }) {
  return (
    <span
      aria-hidden="true"
      className={cx(
        "pointer-events-none absolute z-[3] -translate-x-1/2 -translate-y-1/2 -rotate-[4deg] whitespace-nowrap rounded-xl border-2 border-ink px-2.5 py-1 font-display text-[13px] font-extrabold",
        className
      )}
      style={style}
    >
      {children}
    </span>
  );
}
