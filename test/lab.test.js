import assert from "node:assert/strict";
import test from "node:test";
import { makeHandoff, planTotal, readHandoff } from "../src/lib/lab-transfer.js";

test("Studio maps supported channels to whole euros and refuses unsafe handoffs", () => {
  const strategy = {
    identity: { name: "Rollout", main_objective: "Launch single" },
    creative_direction: { concept: "Studio sessions" },
    budget: { currency: "EUR", allocations: [
      { channel: "organic_social", percentage: 33 }, { channel: "short_form_content", percentage: 33 },
      { channel: "live_activations", percentage: 34 },
    ] },
  };
  const brief = { artist_ref: { id: "a", source: "discover" }, campaign: { budget: 101, duration_days: 8 } };
  const handoff = makeHandoff(strategy, brief);
  assert.equal(handoff.plan.weeks, 2);
  assert.equal(handoff.plan.social_media, 67);
  assert.equal(handoff.plan.live_events, 34);
  assert.equal(planTotal(handoff.plan), 101);
  assert.deepEqual(readHandoff(JSON.stringify(handoff)), handoff);
  const real = { ...brief, artist_ref: { id: "vybe-real-wd-Q42", source: "real" } };
  assert.deepEqual(readHandoff(JSON.stringify(makeHandoff(strategy, real))).artist_ref, real.artist_ref);
  assert.throws(() => makeHandoff(strategy, { ...brief, artist_ref: { ...real.artist_ref, source: "discover" } }), /artist reference/);
  assert.equal(readHandoff(JSON.stringify({ ...handoff, plan: { ...handoff.plan, social_media: -1 } })), null);
  assert.throws(() => makeHandoff(strategy, { ...brief, campaign: { budget: 100001, duration_days: 8 } }), /whole-euro/);
  assert.throws(() => makeHandoff(strategy, { ...brief, campaign: { budget: 100, duration_days: 85 } }), /84 days/);
  const unsupported = structuredClone(strategy);
  unsupported.budget.allocations[0].channel = "press_pr";
  assert.throws(() => makeHandoff(unsupported, brief), /does not support/);
});
