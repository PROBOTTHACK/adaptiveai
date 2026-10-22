// Map / Route section shared by the dashboard and the atlas page: header with the view toggle, optional content
// between header and body (the "Up next" strip), and "On map" jumps from the route back to a selected concept.
import { useEffect, useState } from "react";
import { plural } from "../lib/format.js";
import { scrollToId } from "../lib/hooks.js";
import * as I from "../ui/icons.jsx";
import { Heading, ToggleGroup } from "../ui/kit.jsx";
import { KnowledgeMap } from "./KnowledgeMap.jsx";
import { RouteView } from "./RouteView.jsx";

const VIEWS = [
  { value: "map", label: "Map", icon: I.MapNodes },
  { value: "route", label: "Route", icon: I.RouteList },
];

export function AtlasSection({ model, title, as = "h2", size = "section", highlightItemId, onOpenItem, onCredentials, children }) {
  const [tab, setTab] = useState(highlightItemId ? "route" : "map");
  const [focus, setFocus] = useState({ key: 0, id: null });
  useEffect(() => {
    if (highlightItemId) setTab("route");
  }, [highlightItemId]);
  const showOnMap = (conceptId) => {
    setTab("map");
    setFocus((f) => ({ key: f.key + 1, id: conceptId }));
    requestAnimationFrame(() => scrollToId("learning-path"));
  };
  return (
    <section id="learning-path" aria-labelledby="learning-path-title" className="flex scroll-mt-4 flex-col gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3.5">
        <div className="flex min-w-0 flex-wrap items-baseline gap-x-3.5 gap-y-1.5">
          <Heading as={as} id="learning-path-title" size={size}>
            {title}
          </Heading>
          <p className="m-0 text-pretty text-[15px] text-ink-faint">
            {plural(model.targets.length, "concept")} · prerequisites flow down into what they unlock · detours branch off and merge back
          </p>
        </div>
        <ToggleGroup base="atlas" label="Path view" value={tab} onChange={setTab} options={VIEWS} />
      </div>
      {children}
      <div role="tabpanel" id="atlas-panel" aria-labelledby={`atlas-tab-${tab}`} className="flex flex-col">
        {tab === "map" ? (
          <KnowledgeMap key={focus.key} model={model} initialSelected={focus.id} onOpenItem={onOpenItem} onCredentials={onCredentials} />
        ) : (
          <RouteView model={model} onOpenItem={onOpenItem} onShowOnMap={showOnMap} highlightItemId={highlightItemId} />
        )}
      </div>
    </section>
  );
}
