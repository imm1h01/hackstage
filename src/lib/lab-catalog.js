import "server-only";

import bundledArtists from "../../services/label-simulator/data/artists.json";
import { adaptSyntheticProfile, asOfDate, getCatalog, getRealModule, syntheticProfile } from "./intelligence";
import { intelligenceRequest, normalizeArtist, normalizeTrends } from "./intelligence-api";
import { realId, syntheticId } from "./intelligence-http";
import { simulatorRequest } from "./label-simulator";
import { METRICS } from "../features/ai-studio/contracts";

const simulatorDemoArtists = bundledArtists.map((artist) => ({ ...artist, data_source: "fictional_demo" }));

export function artistId(value) {
  return typeof value === "string" && value.trim() === value && value.length > 0 && value.length <= 120 ? value : null;
}

export async function simulatorCatalog(uid) {
  return simulatorRequest(uid, "/api/artists");
}

export async function sharedLabCatalog(uid) {
  const [discovery, label] = await Promise.allSettled([getCatalog(), simulatorCatalog(uid)]);
  const combined = [];
  const seen = new Set();
  for (const [source, artists] of [
    ["discover", discovery.status === "fulfilled" ? discovery.value.artists : []],
    ["label", label.status === "fulfilled" ? label.value : simulatorDemoArtists],
  ]) {
    for (const artist of artists) {
      if (!artistId(artist.id) || !artist.genre || seen.has(artist.id)) continue;
      seen.add(artist.id);
      combined.push({ ...artist, source, synthetic: source === "discover" ? artist.synthetic === true
        : label.status === "rejected" || artist.data_source === "fictional_demo" });
    }
  }
  return combined;
}

export async function studioArtist(uid, reference, { signal } = {}) {
  if (!artistId(reference?.id)) return null;
  const asOf = asOfDate(reference.asOf);
  if (reference.source === "discover") {
    if (!syntheticId(reference.id)) return null;
    const result = await syntheticProfile(reference.id, {
      as_of: asOf, include: ["activity", "trend_dna", "breakout", "lifecycle", "recommendations", "market"],
    }, { signal });
    return result.data ? adaptSyntheticProfile(result.data) : null;
  }
  if (reference.source === "real" && realId(reference.id)) {
    const profile = (await getRealModule(reference.id, "", {}, { signal })).data;
    if (!profile) return null;
    const hasInterest = profile.capabilities.public_interest_views?.status === "available";
    const [interest, forecast, listening, nicheResult] = await Promise.all([
      hasInterest ? getRealModule(reference.id, "public-interest/intelligence", { as_of: asOf }, { signal }) : null,
      hasInterest ? getRealModule(reference.id, "public-interest/forecast", { as_of: asOf, horizon_days: 14 }, { signal }) : null,
      getRealModule(reference.id, "listening", {}, { signal }),
      intelligenceRequest(`/real/niche/artists/${encodeURIComponent(reference.id)}`, {}, { signal }),
    ]);
    const data = interest?.data?.availability.status === "available" ? interest.data : null;
    const niche = nicheResult.data;
    const community = listening.data?.availability.status === "available" ? listening.data
      : niche?.visibility.measured_at && {
        ...niche.visibility, artist_mbid: profile.artist.provider_ids.musicbrainz,
        retrieved_at: niche.visibility.measured_at,
      };
    const dataMode = data ? "real_public_interest" : "real_metadata";
    return {
      ...normalizeArtist(profile), dataMode,
      evidence: {
        artistId: reference.id, dataMode, metric: data?.metric ?? null, asOf: data?.as_of,
        datasetId: profile.dataset_id, datasetRevision: data?.provenance?.revision ?? profile.revision,
        provenance: data?.provenance ?? { source: profile.artist.identity_source },
        providerIds: profile.artist.provider_ids, capabilities: profile.capabilities,
        identity: { name: profile.artist.name, type: profile.artist.artist_type, disambiguation: profile.artist.disambiguation },
        undergroundCatalog: niche && {
          area: niche.area, region: niche.region, genres: niche.genres, verifiedReleases: niche.releases,
          visibilityTier: niche.visibility.tier, visibilityMethodology: niche.visibility.methodology,
          source: niche.acquisition_source, updatedAt: niche.updated_at,
        },
        windowDays: data?.window_days,
        observedTrend: data && { momentum_pct: data.momentum_pct,
          acceleration_pct_of_median_per_day: data.acceleration_pct_of_median_per_day,
          consistency: data.consistency, observed_view_days: data.observed_view_days, anomalies: data.anomalies },
        pageviewForecast: forecast?.data?.points.length && forecast.data.as_of === data?.as_of ? {
          horizonDays: forecast.data.horizon_days, model: forecast.data.model, points: forecast.data.points,
          scope: "Experimental Wikipedia pageview forecast without a prediction interval. It does not predict listening.",
        } : null,
        communityListening: community && {
          artist_mbid: community.artist_mbid, source: community.source, retrieved_at: community.retrieved_at,
          total_listens: community.total_listens, unique_listeners: community.unique_listeners,
          scope: "Cumulative ListenBrainz community counts at retrieval. No daily listening history supplied.",
        },
        limitations: data?.limitations ?? ["Historical public-interest observations are unavailable for this brief."],
      },
    };
  }
  if (reference.source !== "label") return null;
  const catalog = await simulatorCatalog(uid).catch(() => simulatorDemoArtists);
  const artist = catalog.find(({ id }) => id === reference.id);
  return artist ? { ...artist, synthetic: artist.data_source === "fictional_demo" } : null;
}

const normalizedScore = (value) => Number.isFinite(value) && value >= 0 && value <= 100;

export function asStudioArtist(artist) {
  return {
    id: artist.id, name: artist.name, genre: artist.genre ?? "Undocumented genre", country: artist.country || null,
    breakout_score: normalizedScore(artist.breakout_score) ? artist.breakout_score : null,
    metrics: Object.fromEntries(METRICS.filter((metric) => normalizedScore(artist.metrics?.[metric])).map((metric) => [metric, artist.metrics[metric]])),
    history: (artist.trend_history ?? []).filter(({ value }) => normalizedScore(value)).slice(-24)
      .map(({ date, value }) => ({ date, metrics: { momentum: value } })),
  };
}

export async function studioTrends(asOf, signal) {
  const response = await intelligenceRequest("/market/genres", { as_of: asOf }, { signal });
  const trends = normalizeTrends(response.data);
  return trends.slice(0, 20).map((trend) => ({
    name: trend.name, lifecycle: trend.stage || null, related_genres: [trend.genre],
    metrics: Object.fromEntries(METRICS.filter((metric) => normalizedScore(trend[metric])).map((metric) => [metric, trend[metric]])),
    synthetic: true,
  }));
}

export async function simulationSource(id, cutoff) {
  if (!syntheticId(id)) return null;
  const result = await syntheticProfile(id, { as_of: asOfDate(cutoff) });
  if (!result.data) return null;
  const artist = adaptSyntheticProfile(result.data);
  const outcome = await intelligenceRequest(`/artists/${encodeURIComponent(id)}/history`, { end_date: artist.asOf, limit: 180 });
  if (outcome.data?.provenance.dataset_id !== artist.datasetId) return null;
  const last = outcome.data.items.findLast((point) => point.date <= artist.asOf && Number.isSafeInteger(point.listeners));
  return { ...artist, dailyListeners: last?.listeners, listenerDate: last?.date };
}
