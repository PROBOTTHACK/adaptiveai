// Side panel for the concept selected on the atlas: status, why, what it requires and unlocks, and the next action.
import { GOAL_ID } from "../lib/atlas.js";
import { STATIC_GRAPH } from "../lib/graph.js";
import * as I from "../ui/icons.jsx";
import { Button, Callout, ConceptRow, Heading, IconDisc, Kicker, STATUS, StatusChip, conceptLook, cx } from "../ui/kit.jsx";
import { GOAL, actionFor, goalView, narrative, nodeView } from "./atlasView.js";

const IDLE_CTA = { mastered: "Already mastered", known: "Known from diagnostic", locked: "Locked · finish prerequisites" };

function RelationList({ title, ids, model, empty, onSelect }) {
  return (
    <div className="flex flex-col gap-2">
      <Kicker>{title}</Kicker>
      {ids.length === 0 ? (
        <p className="m-0 text-ink-faint">{empty}</p>
      ) : (
        ids.map((id) => {
          const v = id === GOAL_ID ? goalView(model) : nodeView(model.nodes[id], model);
          return (
            <ConceptRow
              key={id}
              dot={STATUS[v.kind].dot}
              title={id === GOAL_ID ? GOAL.name : (model.graph ?? STATIC_GRAPH).name(id)}
              meta={STATUS[v.kind].label}
              onClick={() => onSelect(id)}
            />
          );
        })
      )}
    </div>
  );
}

export function ConceptPanel({ id, model, lastRow, onSelect, onOpenItem, onCredentials }) {
  const g = model.graph ?? STATIC_GRAPH;
  const isGoal = id === GOAL_ID;
  const node = model.nodes[id];
  const v = isGoal ? goalView(model) : nodeView(node, model);
  const look = isGoal ? { icon: I.FinishFlag, fill: "bg-butter" } : conceptLook(id);
  const action = isGoal ? null : actionFor(node, model);
  const note = isGoal ? null : node.gap ? `“${node.gap.branch.parentItem.title}” waits while you close this gap.` : null;
  let cta;
  if (action)
    cta = (
      <Button block variant={action.detour ? "detour" : "accent"} arrow onClick={() => onOpenItem(action.itemId)}>
        {action.label}
      </Button>
    );
  else if (isGoal && v.cert)
    cta = (
      <Button block arrow onClick={onCredentials}>
        View certificate
      </Button>
    );
  else
    cta = (
      <Button block variant="muted" disabled>
        {isGoal ? "Locked · finish every stop" : (IDLE_CTA[node.state] ?? "Waiting for its refresher")}
      </Button>
    );
  return (
    <aside
      aria-label="Selected concept"
      className="flex min-w-0 flex-[1_1_300px] flex-col overflow-hidden rounded-panel border-[1.5px] border-line bg-white"
    >
      <div className="flex flex-col gap-2.5 border-b-[1.5px] border-canvas-deep px-6 pb-[18px] pt-[22px]">
        <Kicker>Selected concept</Kicker>
        <div className="flex items-center gap-3">
          <IconDisc icon={look.icon} size="panel" square className={cx(look.fill, "text-ink")} />
          <div className="min-w-0">
            <Heading size="sm">{isGoal ? GOAL.name : node.name}</Heading>
            <p className="m-0 text-sm font-medium text-ink-faint">{isGoal ? GOAL.group : g.group(id)}</p>
          </div>
        </div>
      </div>
      <div className="flex flex-1 flex-col gap-[18px] px-6 py-[18px]">
        <div className="self-start">
          <StatusChip status={v.kind} label={isGoal ? (v.cert ? "Certificate issued" : "Locked") : undefined} />
        </div>
        <p className="m-0 text-pretty text-ink-soft">
          {isGoal
            ? v.cert
              ? "Every concept in this goal is mastered. The certificate has a public ID anyone can verify."
              : "A certificate with a public ID that anyone can verify, issued when every concept in this goal is mastered."
            : narrative(node)}
        </p>
        {note && (
          <Callout tone="detour" icon={I.Branch}>
            {note}
          </Callout>
        )}
        <RelationList
          title="Requires"
          ids={isGoal ? lastRow : g.prereqs(id).filter((p) => model.nodes[p])}
          model={model}
          empty="No prerequisites"
          onSelect={onSelect}
        />
        {!isGoal && (
          <RelationList
            title="Unlocks"
            ids={g.unlocks(id, model.targets).length ? g.unlocks(id, model.targets) : lastRow.includes(id) ? [GOAL_ID] : []}
            model={model}
            empty="End of the path"
            onSelect={onSelect}
          />
        )}
      </div>
      {onOpenItem && <div className="px-[18px] pb-[18px] pt-3.5">{cta}</div>}
    </aside>
  );
}
