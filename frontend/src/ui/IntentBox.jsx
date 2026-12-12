// "Ask Adaptive AI" (M9b): one free-text box on a roadmap. The server proposes ONE action from a fixed list
// (open, test out, explain, change weekly hours, re-plan); nothing happens until the learner presses the button.
import { useState } from "react";
import { api } from "../api.js";
import { useLoad } from "../lib/hooks.js";
import { MAX_TEXT, afterConfirm, canAsk, confirmAction, examplesFor, understoodBy } from "../lib/intent.js";
import { InlineError } from "./feedback.jsx";
import * as I from "./icons.jsx";
import { Button, Card, Chip, Kicker, cx } from "./primitives.jsx";
import { WhyDrawer } from "./WhyDrawer.jsx";

function Examples({ items, onPick }) {
  return (
    <ul className="m-0 flex list-none flex-wrap gap-2 p-0" aria-label="Examples">
      {items.map((ex) => (
        <li key={ex}>
          <button
            type="button"
            onClick={() => onPick(ex)}
            className="cursor-pointer rounded-full bg-canvas-deep px-3 py-1.5 text-sm text-ink-soft hover:bg-sky hover:text-ink"
          >
            {ex}
          </button>
        </li>
      ))}
    </ul>
  );
}

export function IntentBox({ goalId, onOpenNode, onChanged }) {
  const [text, setText] = useState("");
  const [proposal, setProposal] = useState(null);
  const [done, setDone] = useState(null);
  const [why, setWhy] = useState(undefined); // undefined = closed; null = whole roadmap; number = a topic
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const { data: loaded } = useLoad(() => api.intentExamples(goalId), [goalId]);
  const examples = examplesFor(loaded);

  async function ask(value = text) {
    if (!canAsk(value)) return;
    setText(value);
    setBusy("ask");
    setError(null);
    setDone(null);
    try {
      setProposal(await api.intent(goalId, value.trim()));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  }

  async function confirm() {
    setBusy("confirm");
    setError(null);
    try {
      const next = afterConfirm(await api.confirmIntent(goalId, proposal.decision_id));
      setProposal(null);
      setText("");
      if (next.kind === "navigate") return onOpenNode?.(next.nodeId);
      if (next.kind === "why") setWhy(next.nodeId);
      if (next.message) setDone(next.message);
      if (next.kind === "replan" || next.kind === "hours") onChanged?.();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  }

  const act = proposal && confirmAction(proposal.action);
  const ActIcon = act ? I[act.icon] ?? I.Check : null;
  const unknown = proposal?.action === "unknown";
  return (
    <Card pad="md" className="flex flex-col gap-3" aria-label="Ask Adaptive AI">
      <Kicker>Ask Adaptive AI</Kicker>
      <form
        className="flex flex-col gap-2 sm:flex-row"
        onSubmit={(ev) => {
          ev.preventDefault();
          ask();
        }}
      >
        <label htmlFor="intent-text" className="sr-only">
          What do you need?
        </label>
        <input
          id="intent-text"
          value={text}
          maxLength={MAX_TEXT}
          onChange={(ev) => setText(ev.target.value)}
          placeholder="Tell Adaptive AI what you need…"
          className="h-12 min-w-0 flex-1 rounded-full border-[1.5px] border-ink bg-white px-5 text-ink placeholder:text-ink-ghost"
        />
        <Button type="submit" size="sm" icon={I.ArrowRight} loading={busy === "ask"} disabled={!canAsk(text) || Boolean(busy)}>
          Ask
        </Button>
      </form>
      {!proposal && !done && <Examples items={examples} onPick={ask} />}

      {proposal && (
        <div className={cx("flex flex-col gap-3 rounded-card p-4", unknown ? "bg-canvas-deep" : "bg-sky")} role="status">
          <p className="m-0 font-semibold text-ink">{proposal.confirm_text}</p>
          {proposal.note && <p className="m-0 text-sm text-ink-soft">{proposal.note}</p>}
          {unknown ? (
            <Examples items={examplesFor(proposal.examples, examples)} onPick={ask} />
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <Button size="sm" icon={ActIcon} loading={busy === "confirm"} disabled={Boolean(busy)} onClick={confirm}>
                {act.label}
              </Button>
              <Button size="sm" variant="ghost" disabled={Boolean(busy)} onClick={() => setProposal(null)}>
                Cancel
              </Button>
              <Chip size="sm" tone="outline">
                {understoodBy(proposal.source)}
              </Chip>
            </div>
          )}
        </div>
      )}
      {done && (
        <p className="m-0 flex items-center gap-2 text-sm text-ink-soft" role="status">
          <I.Check className="size-4 text-mastery-deep" />
          {done}
        </p>
      )}
      <InlineError error={error} />
      {why !== undefined && (
        <WhyDrawer goalId={goalId} nodeId={why ?? undefined} title={why ? "Why is this topic here?" : "Why is my roadmap like this?"} onClose={() => setWhy(undefined)} />
      )}
    </Card>
  );
}
