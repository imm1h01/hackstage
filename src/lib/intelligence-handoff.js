import { readSection, realId, syntheticId } from "./intelligence-http.js";

/** @typedef {import("./contracts/intelligence").ArtistIntelligence} ArtistIntelligence */
/** @typedef {{id: string, name: string, genre: string | null, country: string | null, dataMode: string,
 * provenance: {source: string} | null, breakout_score: number | null, dailyListeners: number | undefined, metrics: Record<string, number | null>}} SimulationSource */
/** @typedef {{id: string, dataMode: "synthetic", metric: "streams", datasetId: string, datasetRevision: string, asOf: string,
 * windowDays: number, provenance: ArtistIntelligence["provenance"], limitations: string[], sections: ArtistIntelligence["sections"]}} SyntheticEvidenceSource */
/** @typedef {{dataMode: "real_public_interest" | "real_metadata", evidence: Record<string, unknown>}} RealEvidenceSource */
const gameMetrics = ["momentum", "acceleration", "consistency", "platform_diversity", "audience_fit", "saturation_risk"];
/** @param {unknown} value */
const normalizedScore = (value) => typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 100;
export const gameAssumptions = "This scenario seeds its virtual audience from the latest observed simulated daily listeners. Platform diversity, audience fit and saturation risk use neutral game inputs (50/100).";

/** @param {{artist_id: string, name: string, genre: string | null, country: string | null} | undefined} identity
 * @param {{confirmed?: unknown, listeners?: unknown, signingCost?: unknown}} assumptions */
export function hypotheticalSimulationArtist(identity, assumptions) {
  const { confirmed, listeners, signingCost } = assumptions;
  if (!identity || !realId(identity.artist_id) || confirmed !== true
    || typeof listeners !== "number" || !Number.isSafeInteger(listeners) || listeners < 0 || listeners > 1e9
    || typeof signingCost !== "number" || !Number.isSafeInteger(signingCost) || signingCost < 0) return null;
  return {
    id: `scenario-${identity.artist_id}`, name: `${identity.name} (simulated)`,
    genre: identity.genre || "Unspecified", country: identity.country || "Unspecified",
    metrics: Object.fromEntries(gameMetrics.map((metric) => [metric, 50])),
    breakout_score: 50, monthly_listeners: listeners, signing_cost: signingCost,
    data_source: "fictional_demo",
  };
}

/** @param {SimulationSource | null} artist */
export function asSimulationArtist(artist) {
  if (!artist || artist.dataMode !== "synthetic" || !syntheticId(artist.id)
    || artist.provenance?.source !== "synthetic" || !artist.genre || !artist.country
    || artist.dailyListeners === undefined || !Number.isSafeInteger(artist.dailyListeners) || artist.dailyListeners < 0 || artist.dailyListeners > 1e9
    || artist.breakout_score === null || !normalizedScore(artist.breakout_score)
    || gameMetrics.slice(0, 3).some((metric) => !normalizedScore(artist.metrics[metric]))) return null;
  return {
    id: artist.id, name: artist.name, genre: artist.genre, country: artist.country,
    metrics: Object.fromEntries(gameMetrics.map((metric, index) => [metric, index < 3 ? artist.metrics[metric] : 50])),
    breakout_score: artist.breakout_score, monthly_listeners: artist.dailyListeners,
    signing_cost: 6000 + Math.round(120 * artist.breakout_score),
    data_source: "fictional_demo",
  };
}

/** @param {SyntheticEvidenceSource | RealEvidenceSource | null} artist */
export function studioEvidence(artist) {
  if (!artist?.dataMode) return null;
  if ("evidence" in artist) return artist.evidence;
  const { sections } = artist;
  const trend = readSection(sections.trend_dna);
  const breakout = readSection(sections.breakout);
  const lifecycle = readSection(sections.lifecycle);
  const recommendations = readSection(sections.recommendations);
  const market = readSection(sections.market);
  return {
    artistId: artist.id, datasetId: artist.datasetId, datasetRevision: artist.datasetRevision,
    dataMode: artist.dataMode, metric: artist.metric, asOf: artist.asOf, windowDays: artist.windowDays,
    provenance: artist.provenance, limitations: artist.limitations,
    observedActivity: readSection(sections.activity),
    observedTrend: trend?.features.filter((row) => row.score !== null).map(({ name, score, raw_value, raw_unit }) =>
      ({ name, score, raw_value, raw_unit })),
    breakout: breakout && { score: breakout.final_score, category: breakout.category, fragility: breakout.fragility, methodology: breakout.methodology_type },
    lifecycle: lifecycle && { state: lifecycle.current_state, confirmed: lifecycle.state_confirmation_date, drawdown: lifecycle.drawdown },
    observedRecommendationEvidence: recommendations?.observed_evidence,
    experimentalForecast: recommendations?.forecast_evidence,
    forecastUnavailableReason: recommendations?.forecast_unavailable_reason,
    actions: recommendations?.items.map(({ title, suggested_action, priority, urgency, rationale, related_risks }) =>
      ({ title, suggested_action, priority, urgency, rationale, related_risks })),
    risks: recommendations?.risks,
    assumptions: recommendations?.assumptions,
    market: market && { cohort: market.cohort, aggregateGrowth: market.aggregate_growth_pct, medianArtistGrowth: market.artist_growth_pct.median,
      opportunityScore: market.opportunity_score.final_score, signals: market.signals },
  };
}
