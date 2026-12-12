// Certificates: the certificate card and its actions (PDF, copy link, verify), the learner's certificate page
// (earned certificates or the locked state with progress) and the verify page (public at /verify/<id>, or in-app).
import { useContext, useMemo, useState } from "react";
import { api, pdfUrl, verifyUrl } from "../api.js";
import { CLUSTERS, buildModel, conceptName, goalCertificate } from "../lib/graph.js";
import { progress } from "../lib/stats.js";
import { fmtDate, plural } from "../lib/format.js";
import { AppContext, useCopy, useDocumentTitle, useLoad } from "../lib/hooks.js";
import { BadgeArt, Confetti } from "../ui/art.jsx";
import * as I from "../ui/icons.jsx";
import { Button, Card, Chip, ErrorState, Heading, IconDisc, Loading, Meter, Skeleton, TextField } from "../ui/kit.jsx";
import { Logo, Page } from "../ui/Shell.jsx";

/** A roadmap certificate (M8c) names its role; a MERN one lists its cluster's concepts. */
const isRoadmapCert = (cert) => cert.cluster_id?.startsWith("roadmap:");

export function CertificateCard({ cert, holder }) {
  const concepts = CLUSTERS[cert.cluster_id]?.concepts ?? [];
  return (
    <Card
      as="article"
      tone="outline"
      radius="hero"
      pad="none"
      aria-label={`Certificate of completion: ${cert.cluster_name}, issued to ${holder} on ${fmtDate(cert.issued_at, "long")}`}
      className="relative flex flex-col items-center gap-4 overflow-hidden p-[clamp(28px,5vw,60px)] text-center"
    >
      <Confetti />
      <BadgeArt />
      <p className="m-0 text-[13px] font-extrabold uppercase tracking-[0.16em]">Certificate of completion</p>
      <Heading as="p" size="hero" className="break-words">
        {holder}
      </Heading>
      <p className="m-0 max-w-[500px] text-pretty text-[17px] text-ink-soft">
        {isRoadmapCert(cert) ? (
          <>
            finished the <strong>{cert.cluster_name}</strong> roadmap: every core topic passed or tested out.
          </>
        ) : (
          <>
            finished the <strong>{cert.cluster_name}</strong> path: {plural(concepts.length, "concept")} mastered.
          </>
        )}
      </p>
      <ul className="m-0 flex list-none flex-wrap justify-center gap-1.5 p-0">
        {concepts.map((c) => (
          <li key={c}>
            <Chip size="sm" tone="locked">
              {conceptName(c)}
            </Chip>
          </li>
        ))}
      </ul>
      <div className="mt-2 flex flex-wrap justify-center gap-2.5">
        <Chip tone="sky" size="xl">
          Issued {fmtDate(cert.issued_at)}
        </Chip>
        <Chip tone="lilac" size="xl" mono>
          {cert.public_id}
        </Chip>
      </div>
    </Card>
  );
}

/** PDF, copy verify link, open verify page. `onVerify(id)` opens the in-app page; without it the public link opens. */
export function CertificateActions({ cert, onVerify, showVerify = true }) {
  const [copied, copy] = useCopy();
  const link = verifyUrl(cert);
  return (
    <div className="flex flex-wrap justify-center gap-2.5">
      <Button as="a" href={pdfUrl(cert.public_id)} target="_blank" rel="noreferrer" icon={I.Download}>
        Download PDF
      </Button>
      <Button variant="outline" icon={copied === link ? I.Check : I.Copy} onClick={() => copy(link)}>
        {copied === link ? "Link copied!" : "Copy verify link"}
      </Button>
      {showVerify &&
        (onVerify ? (
          <Button variant="outline" onClick={() => onVerify(cert.public_id)}>
            Open verify page
          </Button>
        ) : (
          <Button as="a" variant="outline" href={link} target="_blank" rel="noreferrer">
            Open verify page
          </Button>
        ))}
      <span className="sr-only" aria-live="polite">
        {copied === link ? "Verification link copied to clipboard" : copied === "error" ? "Couldn't copy. Select the link manually." : ""}
      </span>
      {copied === "error" && <span className="w-full break-all text-center font-mono text-xs text-ink-muted">{link}</span>}
    </div>
  );
}

/** No certificate yet: progress toward the closest goal. */
function LockedCertificate({ model, onOpenGoal }) {
  const p = model ? progress(model) : null;
  const name = model?.path.goal.cluster_name;
  return (
    <Card tone="butter" radius="hero" pad="none" className="flex flex-col items-center gap-3.5 p-[clamp(28px,5vw,60px)] text-center">
      <IconDisc icon={I.Lock} size="xxl" className="border-2 border-ink bg-white text-ink" />
      <Heading as="h1" size="lg">
        Your certificate waits at the end of the map
      </Heading>
      <p className="m-0 max-w-[440px] text-ink-soft">Clear every stop on your atlas to get a certificate with a public ID anyone can verify.</p>
      {p && (
        <>
          <Meter className="mt-1.5 w-full max-w-[360px]" size="lg" tone="ink" track="bg-ink-wash" value={p.ratio} label={`${name} progress`} />
          <p className="m-0 font-bold">
            {p.done} of {plural(p.total, model.kind === "roadmap" ? "topic" : "concept")} in {name}
          </p>
          <Button className="mt-1.5" onClick={() => onOpenGoal(model.path.goal.id)}>
            Back to my map
          </Button>
        </>
      )}
    </Card>
  );
}

/** Logged-in certificate page: earned certificates plus real progress toward each started goal's cluster. */
export function Credentials({ goals, onOpenGoal, onVerify }) {
  const { user } = useContext(AppContext);
  const started = (goals ?? []).filter((g) => g.diagnostic_done || (g.kind === "roadmap" && g.curriculum_status === "ready"));
  const ids = started.map((g) => g.id).join(",");
  const paths = useLoad(() => Promise.all(started.map((g) => api.path(g.id))), [ids]);
  const models = useMemo(() => (paths.data ? paths.data.map(buildModel) : []), [paths.data]);
  useDocumentTitle("Certificate · Adaptive AI");
  const certs = paths.data?.[0]?.certificates ?? [];
  const pending = models.filter((m) => !goalCertificate(m.path));

  if (goals === null || (started.length > 0 && paths.loading))
    return (
      <Loading label="Loading certificates">
        <Page width="medium">
          <Skeleton className="h-[480px] rounded-hero" />
        </Page>
      </Loading>
    );
  if (paths.error)
    return (
      <Page width="medium">
        <ErrorState error={paths.error} onRetry={paths.reload} title="Couldn't load your certificates" />
      </Page>
    );
  return (
    <Page width="medium" gap="gap-[18px]">
      {certs.length === 0 ? (
        <LockedCertificate model={pending[0]} onOpenGoal={onOpenGoal} />
      ) : (
        certs.map((c) => (
          <section key={c.public_id} aria-label={`${c.cluster_name} certificate`} className="flex flex-col gap-[18px]">
            <CertificateCard cert={c} holder={user?.name} />
            <CertificateActions cert={c} onVerify={onVerify} />
          </section>
        ))
      )}
      {(certs.length > 0 ? pending : pending.slice(1)).length > 0 && (
        <Card as="section" aria-labelledby="working-towards" className="flex flex-col gap-3">
          <Heading id="working-towards" size="xs">
            Working towards
          </Heading>
          {(certs.length > 0 ? pending : pending.slice(1)).map((m) => {
            const p = progress(m);
            const name = m.path.goal.cluster_name;
            return (
              <div key={m.path.goal.id} className="flex flex-wrap items-center gap-4 rounded-[18px] bg-canvas px-4 py-3">
                <div className="min-w-0 flex-1">
                  <p className="m-0 font-bold">{name}</p>
                  <p className="m-0 text-[13px] text-ink-faint">
                    {p.done} of {plural(p.total, m.kind === "roadmap" ? "topic" : "concept")} done
                  </p>
                  <Meter className="mt-2 max-w-sm" value={p.ratio} label={`${name} progress`} />
                </div>
                <Button size="sm" variant="outline" arrow onClick={() => onOpenGoal(m.path.goal.id)}>
                  Open map
                </Button>
              </div>
            );
          })}
        </Card>
      )}
    </Page>
  );
}

/** Certificate IDs are 16 lowercase hex characters (backend: uuid4().hex[:16]). */
const ID_PATTERN = /^[0-9a-f]{16}$/;

function VerifyResult({ publicId }) {
  // A malformed ID can't exist, so it is answered locally instead of sending an arbitrary path to the API.
  const { data, error, reload } = useLoad(() => (ID_PATTERN.test(publicId) ? api.verify(publicId) : Promise.resolve({ valid: false })), [publicId]);
  if (error) return <ErrorState error={error} onRetry={reload} title="Couldn't check this certificate" />;
  if (!data)
    return (
      <Loading label="Checking certificate">
        <Skeleton className="h-48 rounded-card" />
      </Loading>
    );
  if (!data.valid)
    return (
      <Card role="status" tone="peach" radius="card" pad="none" className="flex items-start gap-3 px-[22px] py-5">
        <IconDisc size="md" className="bg-ink text-white">
          ?
        </IconDisc>
        <div>
          <p className="m-0 font-extrabold">No certificate found</p>
          <p className="m-0 text-sm text-ink-soft">
            Nothing matches <span className="break-all font-mono">{publicId}</span>. Check for typos: IDs are 16 characters of 0–9 and a–f. A learner
            must finish the path before an ID exists.
          </p>
        </div>
      </Card>
    );
  const rows = [
    ["Learner", data.holder],
    ["Path", isRoadmapCert(data) ? `${data.cluster_name} roadmap` : `${data.cluster_name} · ${plural(CLUSTERS[data.cluster_id]?.concepts.length ?? 0, "concept")}`],
    ["Issued", fmtDate(data.issued_at, "long")],
    ["ID", data.public_id],
  ];
  return (
    <Card role="status" tone="outline" radius="card" className="flex animate-pop flex-col gap-3.5">
      <div className="flex items-center gap-3">
        <IconDisc icon={I.Check} size="md" className="bg-accent text-white" />
        <Heading as="p" size="sm">
          Valid certificate
        </Heading>
      </div>
      <dl className="m-0 grid grid-cols-[max-content_1fr] gap-x-5 gap-y-2">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-ink-faint">{k}</dt>
            <dd className={k === "ID" ? "m-0 break-all font-mono font-bold" : "m-0 font-bold"}>{v}</dd>
          </div>
        ))}
      </dl>
      <CertificateActions cert={data} showVerify={false} />
    </Card>
  );
}

/** Verify by ID. `standalone` adds its own header for the public, signed-out page. */
export function VerifyPage({ initialId = "", standalone = false, onBack }) {
  const [input, setInput] = useState(initialId);
  const [query, setQuery] = useState(initialId.trim().toLowerCase());
  useDocumentTitle("Verify a certificate · Adaptive AI");
  const submit = (e) => {
    e.preventDefault();
    setQuery(input.trim().toLowerCase());
  };
  const body = (
    <Page width="slim" gap="gap-[18px]">
      <Card as="form" onSubmit={submit} tone="sky" radius="hero" pad="none" className="flex flex-col gap-4 p-[clamp(22px,4vw,36px)]">
        <p className="m-0 font-bold text-ink-soft">Public page · no sign-in</p>
        <Heading as="h1" size="lg">
          Verify a certificate
        </Heading>
        <div className="flex flex-wrap items-end gap-2.5">
          <TextField
            className="flex-[1_1_240px]"
            label="Certificate ID"
            mono
            value={input}
            autoComplete="off"
            spellCheck={false}
            placeholder="e.g. 3f9a1c27b84e5d60"
            onChange={(e) => setInput(e.target.value)}
          />
          <Button type="submit" disabled={!input.trim()}>
            Verify
          </Button>
        </div>
      </Card>
      {query && <VerifyResult key={query} publicId={query} />}
      {onBack && (
        <Button variant="outline" size="md" className="self-start" onClick={onBack}>
          Back
        </Button>
      )}
    </Page>
  );
  if (!standalone) return body;
  return (
    <div className="box-border flex min-h-screen flex-col gap-5 p-[clamp(16px,3vw,32px)]">
      <header className="flex items-center justify-between gap-3">
        <Logo />
        <span className="flex items-center gap-1.5 text-sm font-semibold text-ink-faint">
          <I.Shield className="size-4" />
          Certificate verification
        </span>
      </header>
      <main id="main">{body}</main>
    </div>
  );
}
