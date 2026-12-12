import { artistPath, readPages, readSection, realId } from "./intelligence-http.js";
import {
  intelligenceRequest, normalizeArtist, normalizeRankings, normalizeTrends,
} from "./intelligence-api.js";

export { demoMode } from "./intelligence-api.js";
export { readSection } from "./intelligence-http.js";
export const DEFAULT_HORIZON = 14;

export function horizonDays(value) {
  return ["7", "14", "30"].includes(value) ? Number(value) : DEFAULT_HORIZON;
}

export function asOfDate(value) {
  return typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : undefined;
}

const paged = (path, query, limit) => readPages(intelligenceRequest, path, query, limit);

export async function getArtists(filters = {}) {
  const result = await paged("/artists", filters, 180);
  return (result.data?.items ?? []).map((row) => normalizeArtist({ artist: row, provenance: result.data.provenance })).filter(Boolean);
}

export async function getCatalog(filters = {}) {
  const { genre, country, q } = filters;
  const [roster, breakout, features, definitions, lifecycle] = await Promise.all([
    paged("/artists", filters, 180),
    paged("/rankings/breakout", { genre, country }, 50),
    paged("/features/summary", { genre, market: country }, 50),
    intelligenceRequest("/features/definitions"),
    intelligenceRequest("/lifecycle/summary", { genre, country, limit: 50 }, { timeoutMs: 40000 }),
  ]);
  const datasetId = roster.data?.provenance.dataset_id;
  const sameDataset = (result) => Boolean(datasetId) && result.data?.provenance?.dataset_id === datasetId;
  const scores = new Map((sameDataset(breakout) ? breakout.data.items : []).map((row) => [row.artist.artist_id, row.score]));
  const featureScores = new Map((sameDataset(features) ? features.data.items : []).map((row) => [row.artist_id,
    Object.fromEntries(row.features.filter(({ name }) => ["momentum", "acceleration", "consistency"].includes(name))
      .map(({ name, score }) => [name, score]))]));
  const stageRows = ["recently_rising", "recently_accelerating", "detected_viral", "confirmed_recoveries", "deteriorating"]
      .flatMap((key) => sameDataset(lifecycle) ? lifecycle.data[key] ?? [] : []);
  const stages = new Map(stageRows.map((row) => [row.artist.artist_id, row.state]));
  const artists = (roster.data?.items ?? []).map((artist) => ({
    ...normalizeArtist({ artist, provenance: roster.data.provenance }),
    breakout_score: scores.get(artist.artist_id) ?? null,
    trend_stage: stages.get(artist.artist_id),
    metrics: featureScores.get(artist.artist_id) ?? {},
  }));
  return { artists, status: roster.status, reason: roster.reason, filtered: Boolean(q || genre || country),
    definitions: definitions.data, rankingsAvailable: sameDataset(breakout) && sameDataset(features) };
}

export async function getRankings(predictive) {
  const queries = [
    ["breakout", intelligenceRequest("/rankings/breakout", { limit: 20 })],
    ["momentum", intelligenceRequest("/rankings/momentum", { limit: 20 })],
  ];
  if (predictive) queries.push(["predictive", intelligenceRequest("/rankings/predictive-breakout", { horizon_days: 14, limit: 20 })]);
  return Object.fromEntries(await Promise.all(queries.map(async ([key, request]) => {
    const result = await request;
    return [key, { ...result, rows: normalizeRankings(result.data) }];
  })));
}

export const getOverview = () => intelligenceRequest("/catalog/overview");

/** @returns {Promise<import("./contracts/intelligence").CatalogOverview | undefined>} */
export async function overviewSections(asOf, include) {
  return (await intelligenceRequest("/catalog/overview", { as_of: asOf, include, limit: 4 }, { timeoutMs: 40000 })).data;
}

export const getCapabilities = () => intelligenceRequest("/system/capabilities");

export async function getTrends() {
  const list = await intelligenceRequest("/market/genres");
  const trends = normalizeTrends(list.data);
  const details = await Promise.all(trends.map(({ genre }) => Promise.all([
    intelligenceRequest("/market/trends", { genre, as_of: list.data.as_of, window_days: 90 }),
    intelligenceRequest("/lifecycle/summary", { genre, as_of: list.data.as_of, limit: 1 }, { timeoutMs: 40000 }),
  ])));
  const datasetId = list.data?.provenance.dataset_id;
  return { status: list.status, trends: trends.map((trend, index) => ({
    ...trend, synthetic: true,
    history: (details[index][0].data?.provenance.dataset_id === datasetId ? details[index][0].data.points : [])
      .map((point) => ({ date: point.date, value: point.observed_streams })),
    lifecycle: details[index][1].data?.provenance.dataset_id === datasetId ? details[index][1].data.counts : null,
  })) };
}

export const syntheticProfile = (id, query, options) => intelligenceRequest(artistPath(id, "intelligence"), query, options);

/** @param {import("./contracts/intelligence").ArtistIntelligence} bundle */
export function adaptSyntheticProfile(bundle) {
  const artist = normalizeArtist(bundle);
  const dna = readSection(bundle.sections.trend_dna);
  const breakout = readSection(bundle.sections.breakout);
  const lifecycle = readSection(bundle.sections.lifecycle);
  return {
    ...artist, dataMode: "synthetic", metric: "streams",
    datasetId: bundle.dataset_id, datasetRevision: bundle.dataset_revision,
    asOf: bundle.as_of, windowDays: bundle.window_days, forecastHorizon: bundle.forecast_horizon_days,
    intervalLevel: bundle.interval_level, provenance: bundle.provenance,
    breakout_score: breakout?.final_score ?? null, trend_stage: lifecycle?.current_state,
    metrics: Object.fromEntries((dna?.features ?? []).map(({ name, score }) => [name, score])),
    sections: bundle.sections, limitations: bundle.limitations,
  };
}

export async function getCompare(ids) {
  const result = await intelligenceRequest("/artists/compare", { artist_ids: ids });
  return { ...result, rows: (result.data?.artists ?? []).map((row) => ({
    ...normalizeArtist({ ...row, as_of: result.data.as_of, window_days: result.data.window_days }),
    metrics: Object.fromEntries(row.features.map(({ name, score }) => [name, score])),
  })) };
}

export async function getMarket(genre) {
  const [genres, trends, opportunities, countries, detail] = await Promise.all([
    intelligenceRequest("/market/genres"), intelligenceRequest("/market/trends", { genre }),
    intelligenceRequest("/market/opportunities"), intelligenceRequest("/market/countries"),
    genre ? intelligenceRequest(`/market/genres/${encodeURIComponent(genre)}`) : null,
  ]);
  return { genres, trends, opportunities, countries, detail };
}

export const getArtistModule = (id, section, query, options) => intelligenceRequest(artistPath(id, section), query, options);

export const getSyntheticHistory = (id, asOf) => paged(artistPath(id, "history"), { end_date: asOf }, 180);

/** @returns {Promise<import("./contracts/intelligence").RealProfile | undefined>} */
export async function getRealProfile(id) {
  return realId(id) ? (await intelligenceRequest(artistPath(id, "", true))).data : undefined;
}

export const getRealModule = (id, section, query, options) => intelligenceRequest(artistPath(id, section, true), query, options);

export function getRealHistory(id, mode, asOf, offset = 0) {
  return getRealModule(id, mode === "real_streaming" ? "history" : "public-interest", { as_of: asOf, limit: 180, offset });
}
