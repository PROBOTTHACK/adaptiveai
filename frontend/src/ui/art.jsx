// Decorative illustrations (all aria-hidden). Colours come from design tokens via fill-*/stroke-* classes.
import { cx } from "./primitives.jsx";

const ART = "h-auto w-[min(440px,100%)] animate-pop";

function DiagnoseArt() {
  return (
    <svg
      viewBox="0 0 320 260"
      className={cx(ART, "fill-none stroke-ink")}
      strokeWidth="3"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <rect x="80" y="40" width="150" height="190" rx="18" className="fill-white" />
      <rect x="122" y="26" width="66" height="28" rx="8" className="fill-ink" />
      <rect x="104" y="80" width="24" height="24" rx="6" className="fill-white" />
      <path d="m109 92 5 5 10-11M142 92h64" />
      <rect x="104" y="124" width="24" height="24" rx="6" className="fill-white" />
      <path d="m109 136 5 5 10-11M142 136h50" />
      <rect x="104" y="168" width="24" height="24" rx="6" className="fill-peach" />
      <path d="M142 180h58" />
      <circle cx="238" cy="182" r="34" className="fill-white" />
      <path d="M262 206 290 234" strokeWidth="10" />
      <path d="M226 182h24M238 170v24" />
      <path d="M40 70l6 6M46 70l-6 6M270 60h12M276 54v12" strokeWidth="2.5" />
      <circle cx="52" cy="200" r="5" />
    </svg>
  );
}

function BranchArt() {
  return (
    <svg viewBox="0 0 320 260" className={cx(ART, "fill-none")} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M150 262V170c0-40-50-50-70-130" className="stroke-ink" strokeWidth="34" />
      <path d="M150 170c0-40 50-50 90-100" className="stroke-ink" strokeWidth="34" />
      <path d="M150 262V170c0-40-50-50-70-130" className="stroke-white" strokeWidth="3" strokeDasharray="10 12" />
      <path d="M150 170c0-40 50-50 90-100" className="animate-flow stroke-detour" strokeWidth="4" strokeDasharray="10 12" />
      <circle cx="80" cy="40" r="16" className="fill-white stroke-ink" strokeWidth="3" />
      <path d="m73 40 5 5 9-10" className="stroke-ink" strokeWidth="3" />
      <circle cx="240" cy="70" r="20" className="fill-detour stroke-ink" strokeWidth="3" />
      <path d="M240 60v12M240 80h.01" className="stroke-ink" strokeWidth="3.5" />
      <path d="M262 236V160" className="stroke-ink" strokeWidth="4" />
      <rect x="226" y="140" width="74" height="30" rx="6" className="fill-butter stroke-ink" strokeWidth="3" />
      <path d="M240 155h40M272 148l8 7-8 7" className="stroke-ink" strokeWidth="3" />
      <path d="M40 120l6 6M46 120l-6 6M280 30h12M286 24v12" className="stroke-ink" strokeWidth="2.5" />
    </svg>
  );
}

/** Rosette badge with ribbons; used on the last onboarding slide and the certificate. */
export function BadgeArt({ className = "size-[110px]" }) {
  return (
    <svg
      viewBox="0 0 120 120"
      className={cx("animate-pop fill-none stroke-ink", className)}
      strokeWidth="3"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M42 64 32 112l18-8 10 14 6-48" className="fill-accent" />
      <path d="M78 64l10 48-18-8-10 14-6-48" className="fill-detour" />
      <circle cx="60" cy="50" r="38" className="fill-butter" />
      <path d="m60 30 6 12 13 2-9 9 2 13-12-6-12 6 2-13-9-9 13-2z" className="fill-white" />
    </svg>
  );
}

function ProveArt() {
  return (
    <svg
      viewBox="0 0 320 260"
      className={cx(ART, "fill-none stroke-ink")}
      strokeWidth="3"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M126 120 104 236l30-16 18 26 14-92" className="fill-accent" />
      <path d="M194 120l22 116-30-16-18 26-14-92" className="fill-detour" />
      <circle cx="160" cy="106" r="66" className="fill-white" />
      <circle cx="160" cy="106" r="48" className="fill-butter" />
      <path d="m160 78 9 18 20 3-14 14 3 20-18-9-18 9 3-20-14-14 20-3z" className="fill-white" />
      <rect x="40" y="50" width="14" height="14" rx="3" className="fill-sky" transform="rotate(20 47 57)" />
      <rect x="262" y="40" width="14" height="14" rx="3" className="fill-mint" transform="rotate(-15 269 47)" />
      <circle cx="270" cy="170" r="8" className="fill-lilac" />
      <circle cx="54" cy="176" r="6" className="fill-peach" />
      <path d="M70 110h12M76 104v12M240 110l8 8M248 110l-8 8" strokeWidth="2.5" />
    </svg>
  );
}

export const ONBOARDING_ART = [DiagnoseArt, BranchArt, ProveArt];

/** Small network with a looping detour, drawn on the dark "Up next" card. */
export function JourneyArt({ className }) {
  return (
    <svg viewBox="0 0 280 110" className={cx("h-auto fill-none opacity-95", className)} strokeLinecap="round" strokeWidth="2.5" aria-hidden="true">
      <path d="M10 20 H90 L150 20 H210 L270 50" className="stroke-ink-line" />
      <path d="M10 60 L70 45 L130 60 H190 L270 50" className="stroke-ink-line" />
      <path d="M70 45 L130 20 M130 60 L190 20" className="stroke-mastery-bright" />
      <path d="M150 60 C 170 100, 220 100, 230 76 C 236 62, 210 58, 190 60" className="animate-flow stroke-detour" strokeDasharray="6 6" />
      <g className="stroke-none">
        <circle cx="10" cy="20" r="8" className="fill-accent" />
        <circle cx="10" cy="60" r="7" className="fill-ink-line" />
        <circle cx="70" cy="45" r="8" className="fill-mastery-bright" />
        <circle cx="130" cy="20" r="7" className="fill-ink-line" />
        <circle cx="130" cy="60" r="8" className="fill-mastery-bright" />
        <circle cx="190" cy="20" r="8" className="fill-mastery-bright" />
        <circle cx="190" cy="60" r="7" className="fill-ink-line" />
        <circle cx="270" cy="50" r="8" className="fill-ink-line" />
        <circle cx="226" cy="88" r="7" className="fill-detour" />
      </g>
    </svg>
  );
}

/** Paused road with a detour loop, shown when a refresher opens. */
export function DetourArt({ className }) {
  return (
    <svg viewBox="0 0 200 140" className={cx("h-auto fill-none", className)} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M20 120 C 20 70, 100 80, 100 20" className="stroke-ink-line" strokeWidth="20" />
      <path d="M20 120 C 20 70, 100 80, 100 20" className="stroke-white" strokeWidth="2" strokeDasharray="6 8" />
      <path
        d="M60 86 C 120 100, 180 90, 170 40 C 160 10, 120 20, 100 20"
        className="animate-flow stroke-detour"
        strokeWidth="4"
        strokeDasharray="9 7"
      />
      <circle cx="100" cy="20" r="14" className="fill-detour stroke-white" strokeWidth="3" />
      <rect x="94" y="13" width="4" height="14" rx="1" className="fill-ink" />
      <rect x="102" y="13" width="4" height="14" rx="1" className="fill-ink" />
      <circle cx="172" cy="56" r="12" className="fill-peach stroke-white" strokeWidth="3" />
      <circle cx="20" cy="120" r="10" className="fill-white" />
    </svg>
  );
}

const CONFETTI = [
  "left-[8%] top-[14%] size-[18px] rounded bg-sky rotate-[20deg]",
  "right-[10%] top-[10%] size-[22px] rounded-full bg-peach",
  "left-[14%] bottom-[18%] size-3.5 rounded-full bg-mint",
  "right-[14%] bottom-[22%] size-5 rounded bg-butter -rotate-[18deg]",
  "left-[24%] top-[6%] size-3 rounded-[3px] bg-lilac rotate-[40deg]",
];

/** Scattered pastel shapes for celebratory cards; the parent must be `relative overflow-hidden`. */
export function Confetti() {
  return CONFETTI.map((c) => <span key={c} aria-hidden="true" className={cx("absolute", c)} />);
}
