// Credentials: formal certificate card, actions (PDF, copy verify link), the credentials page and the public verify page.
import { useContext, useId, useMemo } from "react";
import { api, pdfUrl, verifyUrl } from "../api.js";
import { CLUSTERS, buildModel, conceptName, isDone } from "../lib/graph.js";
import { fmtDate } from "../lib/format.js";
import { AppContext, useCopy, useDocumentTitle, useLoad } from "../lib/hooks.js";
import * as I from "../ui/icons.jsx";
import { Logo } from "../ui/Shell.jsx";
import { Button, EmptyState, ErrorState, Eyebrow, Loading, Meter, Panel, Pill, Skeleton } from "../ui/kit.jsx";

function rosette(cx, cy, R, a, n, phase, squash) {
  let d = "";
  for (let i = 0; i <= 360; i++) {
    const t = (i / 360) * Math.PI * 2;
    const r = R + a * Math.sin(n * t + phase);
    d += `${i ? "L" : "M"}${(cx + r * Math.cos(t)).toFixed(1)},${(cy + r * Math.sin(t) * squash).toFixed(1)}`;
  }
  return `${d}Z`;
}
const GUILLOCHE = [
  ...Array.from({ length: 9 }, (_, k) => rosette(300, 200, 250 - k * 6, 16, 11, k * 0.5, 0.7)),
  ...Array.from({ length: 6 }, (_, k) => rosette(300, 200, 120 - k * 5, 10, 8, k * 0.7, 0.9)),
];

function Guilloche({ className }) {
  return (
    <svg viewBox="0 0 600 400" preserveAspectRatio="xMidYMid slice" className={className} aria-hidden="true">
      {GUILLOCHE.map((d, i) => (
        <path key={i} d={d} fill="none" stroke="currentColor" strokeWidth="0.8" />
      ))}
    </svg>
  );
}

function Seal({ className }) {
  const id = useId().replace(/[^a-zA-Z0-9]/g, "");
  const points = Array.from({ length: 48 }, (_, i) => {
    const r = i % 2 ? 44 : 48;
    const t = (i / 48) * Math.PI * 2;
    return `${(50 + r * Math.cos(t)).toFixed(2)},${(50 + r * Math.sin(t)).toFixed(2)}`;
  }).join(" ");
  return (
    <svg viewBox="0 0 100 100" className={className} aria-hidden="true">
      <polygon points={points} fill="#4936bb" />
      <circle cx="50" cy="50" r="38" fill="none" stroke="#ada1ff" strokeWidth="0.8" />
      <path id={`${id}-ring`} d="M50,50 m-31,0 a31,31 0 1,1 62,0 a31,31 0 1,1 -62,0" fill="none" />
      <text fontSize="7.2" fontFamily="JetBrains Mono, ui-monospace, monospace" letterSpacing="2.2" fill="#e7e3ff">
        <textPath href={`#${id}-ring`}>ADAPTIVEAI · VERIFIED MASTERY ·</textPath>
      </text>
      <circle cx="50" cy="50" r="20" fill="#fbfaf6" />
      <path d="M41,50.5 L47.5,57 L60,43.5" fill="none" stroke="#4936bb" strokeWidth="3.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function CredentialCard({ cert, holder }) {
  const concepts = CLUSTERS[cert.cluster_id]?.concepts ?? [];
  return (
    <article
      aria-label={`Certificate of mastery: ${cert.cluster_name}, issued to ${holder} on ${fmtDate(cert.issued_at, "long")}`}
      className="relative rounded-[28px] bg-[#fbfaf6] p-2 shadow-lift ring-1 ring-ink-200"
    >
      <div className="rounded-[22px] border border-ink-900/80 p-1">
        <div className="relative overflow-hidden rounded-[18px] border border-ink-900/20 px-6 py-10 text-center sm:px-12 sm:py-12">
          <Guilloche className="pointer-events-none absolute inset-0 h-full w-full text-signal-700/[0.08]" />
          <div className="relative">
            <Logo onInk={false} className="justify-center" />
            <p className="mt-6 font-mono text-[10px] uppercase tracking-[0.35em] text-ink-500">Certificate of mastery</p>
            <p className="mt-6 font-display italic text-ink-500">This certifies that</p>
            <p className="mt-2 break-words font-display text-4xl text-ink-950 sm:text-5xl">{holder}</p>
            <p className="mt-4 font-display italic text-ink-500">has demonstrated mastery of every concept in</p>
            <p className="mt-2 font-display text-2xl text-signal-700 sm:text-3xl">{cert.cluster_name}</p>
            <ul className="mt-5 flex flex-wrap justify-center gap-1.5">
              {concepts.map((c) => (
                <li key={c}>
                  <Pill>{conceptName(c)}</Pill>
                </li>
              ))}
            </ul>
            <div className="mt-10 grid items-end gap-6 sm:grid-cols-3">
              <div className="sm:text-left">
                <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-ink-400">Issued</p>
                <p className="mt-1 font-display text-ink-900">{fmtDate(cert.issued_at, "long")}</p>
              </div>
              <Seal className="mx-auto size-24" />
              <div className="sm:text-right">
                <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-ink-400">Credential ID</p>
                <p className="mt-1 break-all font-mono text-[13px] text-ink-900">{cert.public_id}</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </article>
  );
}

export function CredentialActions({ cert, showVerify = true }) {
  const [copied, copy] = useCopy();
  const link = verifyUrl(cert.public_id);
  return (
    <div className="flex flex-wrap items-center gap-3">
      <Button as="a" href={pdfUrl(cert.public_id)} target="_blank" rel="noreferrer" icon={I.External}>
        View PDF
      </Button>
      <Button variant="secondary" icon={copied === link ? I.Check : I.Copy} onClick={() => copy(link)}>
        {copied === link ? "Link copied" : "Copy verify link"}
      </Button>
      {showVerify && (
        <Button as="a" variant="ghost" href={link} target="_blank" rel="noreferrer" icon={I.Shield}>
          Open verification page
        </Button>
      )}
      <span className="sr-only" aria-live="polite">
        {copied === link ? "Verification link copied to clipboard" : copied === "error" ? "Couldn't copy. Select the link manually." : ""}
      </span>
      {copied === "error" && <span className="break-all font-mono text-[12px] text-ink-600">{link}</span>}
    </div>
  );
}

/** Logged-in credentials page: earned certificates plus real progress toward each started goal's cluster. */
export function Credentials({ goals, onOpenGoal }) {
  const { user } = useContext(AppContext);
  const started = (goals ?? []).filter((g) => g.diagnostic_done);
  const ids = started.map((g) => g.id).join(",");
  const paths = useLoad(() => Promise.all(started.map((g) => api.path(g.id))), [ids]);
  const models = useMemo(() => (paths.data ? paths.data.map(buildModel) : []), [paths.data]);
  useDocumentTitle("Credentials · AdaptiveAI");
  const certs = paths.data?.[0]?.certificates ?? [];

  return (
    <div className="animate-rise space-y-8">
      <header>
        <Eyebrow>Credentials</Eyebrow>
        <h1 className="mt-1 font-display text-3xl tracking-tight text-ink-950 sm:text-[2.6rem]">Your certificates</h1>
        <p className="mt-2 max-w-2xl text-[14px] text-ink-500">
          Issued automatically when every concept in a goal's cluster is mastered. Each one has a public verification link.
        </p>
      </header>
      {goals === null || (started.length > 0 && paths.loading) ? (
        <Loading label="Loading credentials">
          <Skeleton className="h-96 rounded-[28px]" />
        </Loading>
      ) : paths.error ? (
        <ErrorState error={paths.error} onRetry={paths.reload} title="Couldn't load your credentials" />
      ) : (
        <>
          {certs.length === 0 ? (
            <EmptyState icon={I.Award} title="No certificates yet">
              Master every concept in a goal and its certificate appears here, ready to share.
            </EmptyState>
          ) : (
            <div className="space-y-10">
              {certs.map((c) => (
                <div key={c.public_id} className="space-y-4">
                  <CredentialCard cert={c} holder={user?.name} />
                  <CredentialActions cert={c} />
                </div>
              ))}
            </div>
          )}
          {models.some((m) => !m.path.certificates.some((c) => c.cluster_id === m.path.goal.cluster_id)) && (
            <Panel className="p-6">
              <Eyebrow>Working towards</Eyebrow>
              <ul className="mt-4 divide-y divide-ink-100">
                {models
                  .filter((m) => !m.path.certificates.some((c) => c.cluster_id === m.path.goal.cluster_id))
                  .map((m) => {
                    const cl = CLUSTERS[m.path.goal.cluster_id];
                    const done = cl.concepts.filter((c) => isDone(m.nodes[c]?.state)).length;
                    return (
                      <li key={m.path.goal.id} className="flex flex-wrap items-center gap-4 py-4">
                        <div className="min-w-0 flex-1">
                          <p className="font-medium text-ink-900">{cl.name}</p>
                          <p className="text-[12px] text-ink-500">
                            {done} of {cl.concepts.length} concepts mastered
                          </p>
                          <Meter className="mt-2 max-w-sm" value={done / cl.concepts.length} label={`${cl.name} progress`} />
                        </div>
                        <Button variant="secondary" size="sm" iconRight={I.ArrowRight} onClick={() => onOpenGoal(m.path.goal.id)}>
                          Open goal
                        </Button>
                      </li>
                    );
                  })}
              </ul>
            </Panel>
          )}
        </>
      )}
    </div>
  );
}

/** Public verification page at /verify/<public_id>. */
export function Verify({ publicId }) {
  const { data, error, reload } = useLoad(() => api.verify(publicId), [publicId]);
  useDocumentTitle(data?.valid ? `Verified: ${data.cluster_name} · AdaptiveAI` : "Verify a credential · AdaptiveAI");
  return (
    <div className="min-h-screen bg-paper text-ink-800">
      <header className="mx-auto flex max-w-4xl items-center justify-between px-4 py-6 sm:px-6">
        <Logo onInk={false} />
        <span className="flex items-center gap-1.5 text-[12px] text-ink-500">
          <I.Shield className="size-4" />
          Credential verification
        </span>
      </header>
      <main id="main" className="mx-auto max-w-4xl px-4 pb-16 sm:px-6">
        {error ? (
          <ErrorState error={error} onRetry={reload} title="Couldn't check this credential" />
        ) : !data ? (
          <Loading label="Checking credential" className="space-y-4">
            <Skeleton className="h-20 rounded-2xl" />
            <Skeleton className="h-96 rounded-[28px]" />
          </Loading>
        ) : data.valid ? (
          <div className="animate-rise space-y-6">
            <section role="status" className="flex items-start gap-4 rounded-2xl border border-mastery-200 bg-[linear-gradient(100deg,var(--color-mastery-50),#fff_75%)] p-5 shadow-panel">
              <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-mastery-500 text-white">
                <I.Shield className="size-5" />
              </span>
              <div>
                <p className="font-semibold text-ink-900">Verified credential</p>
                <p className="mt-0.5 text-[14px] text-ink-600">
                  Issued by AdaptiveAI to <strong className="font-semibold">{data.holder}</strong> for {data.cluster_name} on {fmtDate(data.issued_at, "long")}. It
                  matches our records.
                </p>
              </div>
            </section>
            <CredentialCard cert={data} holder={data.holder} />
            <Panel className="p-6">
              <dl className="grid gap-4 text-[14px] sm:grid-cols-2">
                {[
                  ["Holder", data.holder],
                  ["Credential", `${data.cluster_name} · certificate of mastery`],
                  ["Issued", fmtDate(data.issued_at, "long")],
                  ["Credential ID", data.public_id],
                ].map(([k, v]) => (
                  <div key={k}>
                    <dt className="text-[12px] text-ink-500">{k}</dt>
                    <dd className="mt-0.5 break-all font-medium text-ink-900">{v}</dd>
                  </div>
                ))}
              </dl>
              <div className="mt-6">
                <CredentialActions cert={data} showVerify={false} />
              </div>
            </Panel>
          </div>
        ) : (
          <Panel className="animate-rise p-8 text-center sm:p-12">
            <span className="mx-auto grid size-16 place-items-center rounded-full bg-danger-50 text-danger-600">
              <I.X className="size-8" />
            </span>
            <h1 className="mt-5 font-display text-3xl text-ink-950">No credential found</h1>
            <p className="mx-auto mt-2 max-w-md text-[15px] text-ink-600">
              Nothing matches ID <span className="break-all font-mono text-[13px] text-ink-900">{publicId}</span>. Check the link, or ask the holder to share it
              again.
            </p>
          </Panel>
        )}
      </main>
    </div>
  );
}
