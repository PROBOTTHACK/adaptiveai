// Learner Monitor view model (M8b).
import assert from "node:assert/strict";
import { test } from "node:test";
import { actionLabel, engagementText, heat, paceBadge, paceLine, replanText } from "./monitor.js";

test("pace badge and line", () => {
  assert.equal(paceBadge({ status: "behind" }).tone, "detour");
  assert.equal(paceBadge(undefined).label, "On track");
  assert.equal(paceLine({ done_hours: 12.04, planned_hours: 30, behind_days: 8 }), "12 of 30 planned hours done · behind for 8 days");
  assert.equal(paceLine({ done_hours: 0, planned_hours: 0, behind_days: 0 }), "Just getting started");
  assert.equal(paceLine({ done_hours: 1, planned_hours: 2, behind_days: 1 }), "1 of 2 planned hours done · behind for 1 day");
});

test("heat, engagement, actions", () => {
  assert.equal(heat(0.6).level, "high");
  assert.equal(heat(0.3).level, "medium");
  assert.equal(heat(0.1).label, "Fine");
  assert.equal(engagementText(3 / 7), "Active 3 of the last 7 days");
  assert.equal(actionLabel("drop_optional"), "Suggestion: drop optional topics");
  assert.equal(actionLabel("none"), "");
  assert.equal(actionLabel("weird"), "");
});

test("re-plan summary", () => {
  assert.equal(
    replanText({ dropped: ["CSS basics"], fits: true, ends_week: 14 }),
    "Drop 1 optional topic (CSS basics) and finish by week 14, within your deadline. Core topics and your progress stay."
  );
  assert.match(replanText({ dropped: ["A", "B"], fits: false, ends_week: 20, deadline_week: 14 }), /2 optional topics .*still needs more time/);
  assert.equal(replanText(null), "");
});
