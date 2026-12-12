import assert from "node:assert/strict";
import test from "node:test";
import { artistPath, intelligenceUrl, readPages, requestIntelligence, retryDelay, realId, syntheticId } from "../src/lib/intelligence-http.js";
import { chartPoints, chartSegments, publicInterestPredictions, realStreamingPredictions, syntheticPredictions } from "../src/lib/forecast-chart.js";
import { asSimulationArtist, hypotheticalSimulationArtist, studioEvidence } from "../src/lib/intelligence-handoff.js";
import { makeHandoff } from "../src/lib/lab-transfer.js";
import { createStudio } from "../src/features/ai-studio/index.js";
import { selectedArtistHref } from "../src/lib/intelligence-values.js";

test("a real artist scenario requires explicit fictional inputs", () => {
  const identity = { artist_id: "vybe-real-mb-aeeeaab072624eefaa80198c98b2ba95",
    name: "Artist", genre: null, country: "RO", public_interest_views: 9000 };
  assert.equal(hypotheticalSimulationArtist(identity, { listeners: 40, signingCost: 100 }), null);
  const scenario = hypotheticalSimulationArtist(identity, { confirmed: true, listeners: 40, signingCost: 100 });
  assert.equal(scenario.monthly_listeners, 40);
  assert.equal(scenario.signing_cost, 100);
  assert.match(scenario.name, /simulated/);
  assert.match(scenario.id, /^scenario-/);
  assert.equal(scenario.data_source, "fictional_demo");
});

test("service URL and repeated includes preserve encoded identifiers and false flags", () => {
  const url = intelligenceUrl(artistPath("a/b ?"), { include: ["activity", "breakout"], live: false, offset: 0 });
  assert.equal(url.origin, "http://127.0.0.1:8000");
  assert.equal(url.pathname, "/api/v1/intelligence/artists/a%2Fb%20%3F");
  assert.deepEqual(url.searchParams.getAll("include"), ["activity", "breakout"]);
  assert.equal(url.searchParams.get("live"), "false");
  assert.equal(url.searchParams.get("offset"), "0");
  assert.equal(intelligenceUrl("/health", {}, " https://service.test/sub/ ").pathname, "/sub/health");
  assert.throws(() => intelligenceUrl("/health", {}, "https://user:pass@service.test"));
});

test("pagination follows response stride and rejects mixed dataset revisions", async () => {
  const queried = [];
  const request = async (_path, { offset }) => {
    queried.push(offset);
    return { status: "ready", data: { total: 3, limit: 2, provenance: { revision: "a" }, items: offset ? [3] : [1, 2] } };
  };
  const result = await readPages(request, "/artists", {}, 20);
  assert.deepEqual(queried, [0, 2]);
  assert.deepEqual(result.data.items, [1, 2, 3]);
  const changed = await readPages(async (path, params) => {
    const reply = await request(path, params);
    if (params.offset) reply.data.provenance.revision = "b";
    return reply;
  }, "/artists", {}, 20);
  assert.equal(changed.status, "error");
  assert.equal(changed.data, undefined);
});

test("forecast retry respects a bounded Retry-After and retries overload once", async (t) => {
  const now = Date.parse("2026-12-12T12:00:00Z");
  assert.equal(retryDelay("2", now), 2000);
  assert.equal(retryDelay("Sat, 12 Dec 2026 12:00:03 GMT", now), 3000);
  assert.equal(retryDelay("4", now), null);
  const fetcher = t.mock.method(globalThis, "fetch", async () => new Response(null, { status: 503, headers: { "Retry-After": "0" } }));
  const result = await requestIntelligence("/forecast", {}, { forecast: true });
  assert.equal(result.code, 503);
  assert.equal(fetcher.mock.callCount(), 2);
});

test("cancellation prevents a second request during forecast retry", async (t) => {
  const controller = new AbortController();
  const fetcher = t.mock.method(globalThis, "fetch", async () => {
    setTimeout(() => controller.abort(), 5);
    return new Response(null, { status: 503, headers: { "Retry-After": "2" } });
  });
  await assert.rejects(requestIntelligence("/forecast", {}, { signal: controller.signal, forecast: true }), { name: "AbortError" });
  assert.equal(fetcher.mock.callCount(), 1);
});

test("chart adapters isolate metrics, sort dates and preserve nulls and zero", () => {
  const cutoff = "2026-12-03";
  const response = { metric: "public_interest_views", availability: { status: "available" },
    points: [{ date: "2026-12-04", value: 7 }, { date: "2026-12-03", value: 123 }] };
  assert.deepEqual(syntheticPredictions(response), []);
  assert.deepEqual(realStreamingPredictions(response), []);
  const points = chartPoints([
    { date: "2026-12-03", public_interest_views: 2 },
    { date: "2026-12-01", public_interest_views: 0 },
    { date: "2026-12-02", public_interest_views: null, streams: 100 },
  ], publicInterestPredictions(response), { cutoff, metric: "public_interest_views", provenance: "Wikimedia" });
  assert.deepEqual(points.map(({ actual, predicted, lowerBound }) => [actual, predicted, lowerBound]),
    [[0, null, null], [null, null, null], [2, null, null], [null, 7, null]]);
  assert.equal(chartSegments(points, "actual").length, 2);
});

const realArtistId = "vybe-real-29034778a3dd5ffc89f6fa62ecaea152";

test("workspace links preserve the artist and cutoff across compatible modules", () => {
  const synthetic = { artistId: "vybe-076", dataMode: "synthetic", asOf: "2025-06-29", forecastHorizon: 7, intervalLevel: 95 };
  assert.equal(selectedArtistHref("/studio", synthetic), "/studio?artist=vybe-076&asOf=2025-06-29");
  assert.equal(selectedArtistHref("/label", synthetic), "/label?artist=vybe-076&asOf=2025-06-29");
  assert.equal(selectedArtistHref("/forecast", synthetic), "/forecast?artist=vybe-076&asOf=2025-06-29&horizon=7&interval=95");
  const real = { artistId: realArtistId, dataMode: "real_public_interest", asOf: "2026-12-11" };
  assert.equal(selectedArtistHref("/label", real), "/label");
  assert.equal(selectedArtistHref("/forecast", real), `/discover/${realArtistId}?mode=real_public_interest&horizon=14&asOf=2026-12-11`);
});

test("an explicit synthetic game scenario needs actual supported inputs and rejects pageviews", () => {
  const source = { id: "vybe-076", name: "Juno Flintlight", genre: "Electronic", country: "JP", dataMode: "synthetic",
    provenance: { source: "synthetic" }, dailyListeners: 321, breakout_score: 59,
    metrics: { momentum: 56, acceleration: 62, consistency: 0 } };
  assert.equal(syntheticId(source.id), true);
  assert.equal(realId(realArtistId), true);
  assert.equal(syntheticId(realArtistId), false);
  const artist = asSimulationArtist(source);
  assert.equal(artist.monthly_listeners, 321);
  assert.equal(artist.metrics.consistency, 0);
  assert.equal(artist.metrics.audience_fit, 50);
  assert.equal(asSimulationArtist({ ...source, dailyListeners: null }), null);
  assert.equal(asSimulationArtist({ ...source, id: realArtistId, dataMode: "real_public_interest" }), null);
  assert.throws(() => makeHandoff({}, { artist_ref: { id: realArtistId, source: "real" } }));
});

test("Studio evidence retains observed and forecast context through partial responses", async () => {
  const observed = [{ metric: "momentum", value: 15 }];
  const experimental = { predicted_growth_pct: 65 };
  const evidence = studioEvidence({ id: "vybe-016", dataMode: "synthetic", metric: "streams", datasetRevision: "r1",
    sections: {
      activity: { status: "available", data: { observed_streams: 320 } },
      breakout: { status: "insufficient_data", data: { final_score: 10 } },
      recommendations: { status: "available", data: { items: [], observed_evidence: observed, forecast_evidence: experimental } },
    } });
  assert.equal(evidence.breakout, null);
  assert.deepEqual(evidence.observedRecommendationEvidence, observed);
  assert.deepEqual(evidence.experimentalForecast, experimental);
  const studio = createStudio({ provider: null });
  const result = await studio.generateCampaignStrategy({
    artist: { name: "Test artist", genre: "Electronic", id: "vybe-016" }, synthetic: true,
    campaign: { objective: "Launch a single", budget: 1200, currency: "EUR", duration_days: 14 },
    source_evidence: evidence,
  });
  assert.equal(result.meta.generation_mode, "fallback");
  assert.equal(result.data.artist_analysis.source.intelligence.datasetRevision, "r1");
});
