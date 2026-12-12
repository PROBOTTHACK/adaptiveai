// Onboarding: three slides explaining the idea, with sign-in (email + password) or account creation on the last one.
import { useState } from "react";
import { api } from "../api.js";
import { useDocumentTitle } from "../lib/hooks.js";
import { ONBOARDING_ART } from "../ui/art.jsx";
import * as I from "../ui/icons.jsx";
import { Button, Chip, Heading, InlineError, TextField, cx } from "../ui/kit.jsx";
import { Logo } from "../ui/Shell.jsx";

const SLIDES = [
  {
    kicker: "Diagnose",
    title: "Start where you actually are.",
    body: "One quick question per concept. Anything you already know gets skipped, so you never sit through it again.",
    tone: "bg-butter",
  },
  {
    kicker: "Branch",
    title: "Stuck? Your path takes a detour.",
    body: "When a quiz exposes a weak prerequisite, Adaptive AI pauses the module and opens a short refresher. Pass it and you merge straight back.",
    tone: "bg-peach",
  },
  {
    kicker: "Prove it",
    title: "Finish the map, earn the badge.",
    body: "Master every concept for a certificate with a public ID anyone can verify.",
    tone: "bg-sky",
  },
];

export function Onboarding({ onLogin, onVerify }) {
  const [slide, setSlide] = useState(0);
  const [mode, setMode] = useState("create"); // create | signin
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  useDocumentTitle("Welcome · Adaptive AI");
  const s = SLIDES[slide];
  const Art = ONBOARDING_ART[slide];
  const last = slide === SLIDES.length - 1;

  async function submit(e) {
    e.preventDefault();
    if (!last) return setSlide(slide + 1);
    setBusy(true);
    setError(null);
    try {
      onLogin(mode === "create" ? await api.register(email.trim(), password, name.trim()) : await api.signIn(email.trim(), password));
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <div className="box-border flex min-h-screen flex-col gap-5 p-[clamp(16px,3vw,32px)]">
      <header className="flex items-center justify-between gap-3">
        <Logo />
        <div className="flex items-center gap-2">
          <Button size="sm" variant="outline" onClick={onVerify}>
            Verify a certificate
          </Button>
          {!last && (
            <Button size="sm" variant="ghost" onClick={() => setSlide(SLIDES.length - 1)}>
              Skip
            </Button>
          )}
        </div>
      </header>
      <main id="main" className="flex flex-1 flex-wrap items-stretch gap-[clamp(20px,3vw,40px)]">
        <div
          className={cx(
            "relative box-border flex min-h-[380px] flex-[1_1_440px] items-center justify-center overflow-hidden rounded-hero p-8",
            s.tone
          )}
        >
          <span aria-hidden="true" className="absolute -right-10 -top-[60px] size-[220px] rounded-full bg-white/45" />
          <span aria-hidden="true" className="absolute -left-[30px] bottom-[30px] size-[120px] rounded-full bg-white/35" />
          <div key={slide} className="relative flex w-full justify-center">
            <Art />
          </div>
        </div>
        <form
          onSubmit={submit}
          noValidate
          className="flex flex-[1_1_380px] flex-col justify-between gap-8 px-[clamp(4px,2vw,24px)] py-[clamp(8px,2vw,24px)]"
        >
          <div key={slide} className="flex max-w-[520px] animate-rise flex-col gap-[18px]">
            <Chip size="lg" className="self-start">
              <span className="font-mono">0{slide + 1}</span>
              {s.kicker}
            </Chip>
            <Heading as="h1" size="hero">
              {s.title}
            </Heading>
            <p className="m-0 max-w-[440px] text-pretty text-lg text-ink-muted">{s.body}</p>
            {last && (
              <div className="mt-2 flex max-w-[400px] flex-col gap-3">
                {mode === "create" && (
                  <TextField
                    label="What should we call you?"
                    value={name}
                    maxLength={80}
                    autoComplete="name"
                    autoFocus
                    placeholder="e.g. Ada"
                    onChange={(e) => setName(e.target.value)}
                  />
                )}
                <TextField
                  label="Email"
                  type="email"
                  value={email}
                  maxLength={254}
                  autoComplete="email"
                  autoFocus={mode === "signin"}
                  placeholder="you@example.com"
                  onChange={(e) => setEmail(e.target.value)}
                />
                <TextField
                  label="Password"
                  type="password"
                  value={password}
                  maxLength={128}
                  autoComplete={mode === "create" ? "new-password" : "current-password"}
                  onChange={(e) => setPassword(e.target.value)}
                  hint={mode === "create" ? "At least 8 characters." : undefined}
                />
                <InlineError error={error} />
                <p className="m-0 text-sm text-ink-soft">
                  {mode === "create" ? "Already have an account? " : "New here? "}
                  <button
                    type="button"
                    className="cursor-pointer border-0 bg-transparent p-0 font-semibold text-ink underline"
                    onClick={() => {
                      setMode(mode === "create" ? "signin" : "create");
                      setError(null);
                    }}
                  >
                    {mode === "create" ? "Sign in" : "Create an account"}
                  </button>
                </p>
              </div>
            )}
          </div>
          <div className="flex items-center justify-between gap-4">
            <div aria-hidden="true" className="flex items-center gap-1.5">
              {SLIDES.map((_, i) => (
                <span
                  key={i}
                  className={cx("h-2 rounded-full transition-[width] duration-200", i === slide ? "w-7 bg-ink" : "w-2 bg-track-strong")}
                />
              ))}
            </div>
            {last ? (
              <Button
                type="submit"
                size="hero"
                iconRight={I.ArrowRight}
                loading={busy}
                disabled={!email.trim() || password.length < 8 || (mode === "create" && !name.trim())}
              >
                {mode === "create" ? "Start learning" : "Sign in"}
              </Button>
            ) : (
              <Button type="submit" size="hero" round icon={I.ArrowRight} aria-label="Next" />
            )}
          </div>
        </form>
      </main>
    </div>
  );
}
