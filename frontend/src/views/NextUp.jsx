// "Up next": the one action the learner should take now, as the dashboard's dark hero and the atlas page's strip.
import { STATIC_GRAPH, goalCertificate, resumeReason } from "../lib/graph.js";
import { hours } from "../lib/format.js";
import { TEST_SIZE } from "../lib/rules.js";
import { JourneyArt } from "../ui/art.jsx";
import { Button, Card, Chip, Heading, Kicker, cx } from "../ui/kit.jsx";

const stopNo = (item) => String(item.position + 1).padStart(2, "0");

/** What to show and do next, derived from the path model. */
export function nextUp(model) {
  const { resume, path } = model;
  if (!resume) {
    const cert = goalCertificate(path);
    return {
      tone: "done",
      kicker: "Path complete",
      title: cert ? "Your certificate is ready" : `You've finished ${path.goal.cluster_name}`,
      sub: cert ? "Every stop on the atlas is done. Share the public ID so anyone can verify it." : "Every module on this path is passed.",
      cta: cert ? "View certificate" : null,
      certificate: !!cert,
    };
  }
  const facts = [
    [model.kind === "roadmap" ? "Topic" : "Concept", (model.graph ?? STATIC_GRAPH).name(resume.concept_id)],
    ...(model.perItemHours != null ? [["Estimated effort", `≈ ${hours(model.perItemHours)}`]] : []),
    ["Assessment", model.kind === "roadmap" && resume.status === "available" ? "Test out, or start learning" : `Up to ${TEST_SIZE} questions`],
  ];
  if (resume.lane)
    return {
      tone: "detour",
      kicker: `Detour · ${resume.lane.parentItem.title} paused`,
      title: resume.title,
      sub: resumeReason(model, resume),
      cta: resume.status === "in_progress" ? "Continue the detour" : "Take the detour",
      itemId: resume.id,
      facts,
    };
  const merged = resume.branches.some((b) => b.status === "resolved");
  return {
    tone: merged ? "merged" : "main",
    kicker: `${merged ? "Merged back" : resume.status === "in_progress" ? "Resume" : "Up next"} · stop ${stopNo(resume)}`,
    title: resume.title,
    sub: resumeReason(model, resume),
    cta: resume.status === "in_progress" ? "Continue learning" : "Start module",
    itemId: resume.id,
    facts,
  };
}

const HERO = {
  main: { kicker: "onInk", disc: "bg-butter text-ink" },
  merged: { kicker: "onInk", disc: "bg-mint text-ink" },
  detour: { kicker: "onInkDetour", disc: "bg-detour text-ink" },
  done: { kicker: "onInk", disc: "bg-mint text-ink" },
};

function run(next, onOpenItem, onCredentials) {
  return next.certificate ? onCredentials : () => onOpenItem(next.itemId);
}

/** Dark hero card for the dashboard. */
export function UpNextHero({ model, onOpenItem, onCredentials }) {
  const next = nextUp(model);
  const h = HERO[next.tone];
  return (
    <Card
      as="section"
      aria-labelledby="up-next-title"
      tone="ink"
      radius="hero"
      pad="none"
      className="relative box-border flex min-h-[420px] min-w-0 flex-col justify-between gap-7 overflow-hidden p-[clamp(24px,3.5vw,40px)]"
    >
      <span
        aria-hidden="true"
        className={cx("absolute -right-20 -top-20 size-80 rounded-full opacity-35 blur-[60px]", next.tone === "detour" ? "bg-detour" : "bg-accent")}
      />
      <JourneyArt className="absolute right-[clamp(16px,4vw,48px)] top-9 w-[min(280px,40%)]" />
      <div className="relative flex max-w-[560px] flex-col gap-3.5">
        <Kicker tone={h.kicker} size="md">
          {next.kicker}
        </Kicker>
        <Heading id="up-next-title" size="xl">
          {next.title}
        </Heading>
        <p className="m-0 max-w-[460px] text-pretty text-[17px] text-ink-mist">{next.sub}</p>
      </div>
      <div className="relative flex flex-wrap items-center gap-x-9 gap-y-5">
        {next.cta && (
          <Button variant="light" size="xl" arrow disc={h.disc} onClick={run(next, onOpenItem, onCredentials)}>
            {next.cta}
          </Button>
        )}
        {next.facts && (
          <dl className="m-0 flex flex-wrap gap-x-8 gap-y-4">
            {next.facts.map(([k, v]) => (
              <div key={k}>
                <dt className="text-sm text-ink-ghost">{k}</dt>
                <dd className="m-0 font-bold">{v}</dd>
              </div>
            ))}
          </dl>
        )}
      </div>
    </Card>
  );
}

const STRIP = {
  main: { box: "bg-butter", dot: "bg-ink" },
  merged: { box: "bg-sky", dot: "bg-accent" },
  detour: { box: "bg-peach", dot: "bg-detour" },
  done: { box: "bg-mint", dot: "bg-ink" },
};

/** Compact pastel strip above the atlas. `stats` are short chip labels. */
export function UpNextStrip({ model, stats, onOpenItem, onCredentials }) {
  const next = nextUp(model);
  const s = STRIP[next.tone];
  return (
    <div className={cx("flex flex-wrap items-center justify-between gap-3 rounded-[26px] py-3 pl-5 pr-3", s.box)}>
      <div className="flex min-w-0 flex-wrap items-center gap-x-3.5 gap-y-2">
        <Chip tone="glass" dot={s.dot}>
          {next.kicker}
        </Chip>
        <span className="font-display text-[19px] font-bold">{next.title}</span>
      </div>
      <div className="flex flex-wrap items-center gap-2.5">
        {stats.map((label) => (
          <Chip key={label} tone="glass" size="lg">
            {label}
          </Chip>
        ))}
        {next.cta && (
          <Button size="md" arrow="play" onClick={run(next, onOpenItem, onCredentials)}>
            {next.cta}
          </Button>
        )}
      </div>
    </div>
  );
}
