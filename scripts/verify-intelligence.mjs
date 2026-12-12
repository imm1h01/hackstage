import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { readFile } from "node:fs/promises";
import { chartPoints, publicInterestPredictions, syntheticPredictions } from "../src/lib/forecast-chart.js";
import { asSimulationArtist, studioEvidence } from "../src/lib/intelligence-handoff.js";
import { intelligenceUrl, readPages, requestIntelligence } from "../src/lib/intelligence-http.js";
import { makeHandoff } from "../src/lib/lab-transfer.js";
import { createStudio } from "../src/features/ai-studio/index.js";

const backend = new URL("../vybe-intelligence/", import.meta.url);
const base = process.env.INTELLIGENCE_API_URL;
const request = (path, query) => requestIntelligence(path, query, { base, timeoutMs: 60000 });
async function get(path, query) {
  const result = await request(path, query);
  assert.equal(result.status, "ready", `${path} · ${result.reason ?? ""}`);
  return result.data;
}

const expected = JSON.parse(await readFile(new URL("integration/openapi.json", backend), "utf8"));
const contractUrl = new URL("/openapi.json", intelligenceUrl("/health", {}, base));
const response = await fetch(contractUrl, { signal: AbortSignal.timeout(10000) });
assert(response.ok);
assert.deepEqual(await response.json(), expected);
assert.equal((await get("/health")).status, "ok");
const overview = await get("/catalog/overview");
assert.equal(overview.dataset.artist_count, 120);
console.log("Health, OpenAPI and overview", Object.keys(expected.paths).length, overview.dataset.artist_count);

const catalog = await readPages(request, "/artists", {}, 50);
assert.equal(catalog.data.items.length, overview.dataset.artist_count);
const [summary, jazz, predictive] = await Promise.all([
  get("/catalog/overview", { include: ["breakout", "market", "lifecycle"] }),
  get("/market/genres/Jazz"),
  get("/rankings/predictive-breakout", { horizon_days: 14, limit: 3 }),
]);
assert.equal(summary.breakout.data[0].artist.artist_id, "vybe-076");
assert.equal(summary.market.data[0].cohort, "Jazz");
assert(summary.lifecycle.data.rising > 0);
assert.equal(predictive.horizon_days, 14);
assert(jazz.item.aggregate_growth_pct < 0 && jazz.item.artist_growth_pct.median > 0);
assert.equal((await get("/artists", { genre: "Jazz", limit: 180 })).total, jazz.item.artist_count);
const [radarHistory, radarLifecycle, jazzSearch] = await Promise.all([
  get("/market/trends", { genre: "Jazz", window_days: 90 }),
  get("/lifecycle/summary", { genre: "Jazz", limit: 1 }),
  get("/artists", { q: "Juno", genre: "Jazz", limit: 180 }),
]);
assert.equal(radarHistory.points.length, 90);
assert(radarHistory.points.every(({ observed_streams }) => observed_streams >= 0));
assert.equal(Object.values(radarLifecycle.counts).reduce((sum, count) => sum + count, 0), jazz.item.artist_count);
assert(jazzSearch.items.every((item) => item.genre === "Jazz" && item.name.includes("Juno")));
console.log("Catalog pagination, predictive ranking and Jazz discovery", catalog.data.items.length, jazz.item.artist_count);

const id = "vybe-076";
const bundle = await get(`/artists/${id}/intelligence`, { include: ["activity", "trend_dna", "breakout", "lifecycle", "recommendations", "market"] });
const [history, forecast, similar, viral, decline] = await Promise.all([
  get(`/artists/${id}/history`, { limit: 180, end_date: bundle.as_of }),
  get(`/artists/${id}/forecast`, { as_of: bundle.as_of, horizon_days: 14, interval_level: 80 }),
  get(`/artists/${id}/similar`, { limit: 3, mode: "hybrid" }),
  get("/artists/vybe-012/recommendations"),
  get("/artists/vybe-016/intelligence", { include: ["lifecycle", "forecast", "recommendations"] }),
]);
const chart = chartPoints(history.items, syntheticPredictions(forecast), { cutoff: bundle.as_of, metric: "streams", provenance: history.provenance });
assert(chart.some((point) => point.actual !== null));
assert.equal(chart.filter((point) => point.predicted !== null && point.lowerBound !== null).length, 14);
for (const horizon of [7, 30]) {
  const alternate = await get(`/artists/${id}/forecast`, { as_of: bundle.as_of, horizon_days: horizon, interval_level: 95 });
  assert.equal(syntheticPredictions(alternate).length, horizon);
  assert.equal(alternate.prediction_intervals.nominal_level, 95);
}
assert(viral.risks.length);
assert.equal(decline.sections.lifecycle.data.current_state, "declining");
assert(decline.sections.forecast.data.forecast_summary.expected_growth_pct > 0);
const other = similar.items[0].artist.artist.artist_id;
assert((await get(`/artists/${id}/similarity/${other}`)).comparable_features.length);
assert((await get("/similarity/map")).explained_variance_ratio.length);
assert((await get("/artists/compare", { artist_ids: [id, other] })).artists[0].features.length);
console.log("Synthetic artist, forecast, comparative evidence and recommendations", bundle.artist.name, forecast.model_id, other);

const artist = {
  ...bundle.artist, id, dataMode: "synthetic", metric: "streams", datasetId: bundle.dataset_id, datasetRevision: bundle.dataset_revision,
  asOf: bundle.as_of, windowDays: bundle.window_days, breakout_score: bundle.sections.breakout.data.final_score,
  provenance: bundle.provenance, sections: bundle.sections, limitations: bundle.limitations,
  dailyListeners: history.items.at(-1).listeners,
  metrics: Object.fromEntries(bundle.sections.trend_dna.data.features.map(({ name, score }) => [name, score])),
};
const studio = createStudio({ provider: null });
const brief = {
  artist_ref: { id, source: "discover", asOf: bundle.as_of }, artist, synthetic: true,
  campaign: { objective: "Launch a single", budget: 1200, currency: "EUR", duration_days: 14 },
  source_evidence: studioEvidence(artist),
};
const strategy = await studio.generateCampaignStrategy(brief);
assert.equal(strategy.data.artist_analysis.source.intelligence.datasetRevision, bundle.dataset_revision);
const handoff = makeHandoff(strategy.data, brief);
assert.equal(handoff.artist_ref.id, id);
console.log("Studio strategy and handoff", strategy.meta.generation_mode, id, handoff.plan.weeks);

const token = process.env.LABEL_SIMULATOR_TOKEN;
if (token && process.env.VYBE_VERIFY_SIMULATOR === "1") {
  const simulator = (process.env.LABEL_SIMULATOR_API_URL || "http://127.0.0.1:8001").replace(/\/+$/, "");
  const player = randomBytes(32).toString("hex");
  async function game(path, body) {
    const result = await fetch(simulator + path, {
      method: body ? "POST" : "GET",
      headers: { "X-Vybe-Gateway": token, "X-Vybe-Player": player, "Content-Type": "application/json" },
      body: body && JSON.stringify(body), signal: AbortSignal.timeout(10000),
    });
    const data = await result.json();
    assert(result.ok, JSON.stringify(data));
    return data;
  }
  assert.equal((await game("/")).status, "online");
  assert.equal((await game("/api/label/sign-intelligence", asSimulationArtist(artist))).label.signed_artists[0].id, id);
  const scheduled = await game("/api/campaigns/schedule", {
    ...handoff.plan, artist_id: id, seed: 42, objective: handoff.objective, concept: handoff.concept,
  });
  assert(scheduled.label.active_campaigns.some((item) => item.artist_id === id));
  console.log("Simulator signed the selected artist and scheduled the transferred plan", id);
}

const roster = JSON.parse(await readFile(new URL("benchmarks/real_artists_100.json", backend), "utf8")).artists;
for (const cohort of ["mainstream", "niche"]) {
  const target = roster.find((item) => item.cohort === cohort);
  const search = await get("/real/artists/search", { q: target.artist_name, live: false, limit: 12 });
  assert(search.items.some((item) => item.artist.artist_id === target.artist_id));
  const path = `/real/artists/${target.artist_id}`;
  const profile = await get(path);
  const views = await get(path + "/public-interest", { limit: 180 });
  const trend = await get(path + "/public-interest/intelligence", { as_of: views.as_of });
  const prediction = await get(path + "/public-interest/forecast", { as_of: views.as_of, horizon_days: 14 });
  const realChart = chartPoints(views.items, publicInterestPredictions(prediction), {
    cutoff: views.as_of, metric: "public_interest_views", provenance: views.provenance,
  });
  assert.equal(trend.metric, "public_interest_views");
  assert.equal(realChart.filter((point) => point.predicted !== null).length, 14);
  assert(realChart.every((point) => point.lowerBound === null));
  assert.equal(asSimulationArtist({ id: target.artist_id, dataMode: "real_public_interest", dailyListeners: 100 }), null);
  const realCoverage = await get("/real/dataset/coverage", { limit: 1 });
  if (realCoverage.dataset.status === "not_configured") assert.equal(profile.capabilities.history.status, "unavailable");
  console.log("Real artist", cohort, target.artist_name, target.artist_id, views.provenance.observed_days, prediction.model, profile.capabilities.history.status);
}

if (process.env.VYBE_VERIFY_WIKIDATA === "1") {
  const live = await get("/real/artists/search", { q: "Shakira", live: true, limit: 3 });
  console.log("Live Wikidata search", live.provider_status, live.items.length);
}

if (process.env.VYBE_FRONTEND_URL) {
  const site = new URL(process.env.VYBE_FRONTEND_URL);
  const load = (path, method = "GET", headers) => fetch(new URL(path, site), {
    method, headers, redirect: "manual", signal: AbortSignal.timeout(10000),
  });
  for (const path of ["/", "/autentificare"]) {
    assert.equal((await load(path)).status, 200, path);
  }
  for (const [path, mode] of [["/inregistrare", "register"], ["/parola-uitata", "reset"]]) {
    const result = await load(path);
    assert.equal(result.status, 307, path);
    const location = new URL(result.headers.get("location"), site);
    assert.equal(location.pathname, "/autentificare", path);
    assert.equal(location.searchParams.get("mode"), mode, path);
  }
  for (const path of ["/dashboard", "/discover", "/discover/vybe-076", "/radar", "/rankings", "/compare",
    "/forecast", "/market", "/recommendations", "/lab", "/studio", "/label", "/recruitment?artist=vybe-076", "/cont"]) {
    const result = await load(path);
    assert.equal(result.status, 307, path);
    const location = new URL(result.headers.get("location"), site);
    assert.equal(location.pathname, "/autentificare", path);
    if (path.startsWith("/recruitment?")) assert.equal(location.searchParams.get("next"), path);
  }
  for (const [path, method] of [["/api/intelligence/real-search?q=Shakira", "GET"], ["/api/simulator", "GET"], ["/api/profile/privacy", "GET"],
    ["/api/ai-studio/campaign", "POST"]]) {
    assert.equal((await load(path, method)).status, 401, path);
  }
  assert.equal((await load("/api/session", "POST", { origin: site.origin })).status, 401);
  assert.equal((await load("/api/session", "POST")).status, 403);
  console.log("Public views, protected navigation, same-origin session gate and four protected routes verified");
}
