// Learning atlas page: the "Up next" strip and the full map / route for one goal.
import { useMemo } from "react";
import { api } from "../api.js";
import { buildModel } from "../lib/graph.js";
import { plural } from "../lib/format.js";
import { useDocumentTitle, useLoad } from "../lib/hooks.js";
import { progress, skipped } from "../lib/stats.js";
import { ErrorState, Loading, Skeleton } from "../ui/kit.jsx";
import { Page } from "../ui/Shell.jsx";
import { AtlasSection } from "./Atlas.jsx";
import { UpNextStrip } from "./NextUp.jsx";

export default function PathView({ goalId, onOpenItem, onCredentials }) {
  const { data: path, error, reload } = useLoad(() => api.path(goalId), [goalId]);
  const model = useMemo(() => (path ? buildModel(path) : null), [path]);
  useDocumentTitle(path ? `Atlas · ${path.goal.cluster_name} · Adaptive AI` : "Atlas · Adaptive AI");
  if (error)
    return (
      <Page>
        <ErrorState error={error} onRetry={reload} title="Couldn't load this goal" />
      </Page>
    );
  if (!model)
    return (
      <Loading label="Loading the atlas">
        <Page gap="gap-4">
          <Skeleton className="h-12 w-80" />
          <Skeleton className="h-16 rounded-[26px]" />
          <Skeleton className="h-[640px] rounded-panel" />
        </Page>
      </Loading>
    );
  const p = progress(model);
  const stats = [`${p.done}/${p.total} done`, `${skipped(model).n} tested out`, plural(model.branches.length, "detour")];
  return (
    <Page gap="gap-4">
      <AtlasSection model={model} title="Learning atlas" as="h1" size="lg" onOpenItem={onOpenItem} onCredentials={onCredentials}>
        <UpNextStrip model={model} stats={stats} onOpenItem={onOpenItem} onCredentials={onCredentials} />
      </AtlasSection>
    </Page>
  );
}
