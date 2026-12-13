import "server-only";

import { asOfDate, getRealModule } from "./intelligence";
import { intelligenceRequest, normalizeArtist } from "./intelligence-api";
import { realId } from "./intelligence-http";
import { METRICS } from "../features/ai-studio/contracts";
import { SOURCES, chartScope } from "./music-charts/config";
import { categoryLabel, labelCategory } from "./music-charts/genres";
import { getScopeSummary } from "./music-charts/server";

export function artistId(value) {
  return typeof value === "string" && value.trim() === value && value.length > 0 && value.length <= 120 ? value : null;
}

export async function sharedLabCatalog(limit) {
  const { data } = await intelligenceRequest("/real/niche/catalog-summary", {}, { timeoutMs: 4000 });
  if (Array.isArray(data?.items)) return limit ? data.items.slice(0, limit) : data.items;
  const fallback = await intelligenceRequest("/real/niche/artists", { limit: limit ?? 50 }, { timeoutMs: 4000 });
  return (fallback.data?.items ?? []).map((row) => ({
    id: row.artist.artist_id, name: row.artist.name, genre: row.artist.genre ?? row.genres[0],
    country: row.artist.country, source: "real",
    dataMode: row.observed_days ? "real_public_interest" : "real_metadata",
    verifiedReleases: row.releases.length, listeners: row.visibility.unique_listeners,
    pageviewGrowth: row.observed_growth?.gain_daily_views ?? null,
  }));
}

export async function studioArtist(reference, { signal } = {}) {
  if (reference?.source !== "real" || !realId(reference.id)) return null;
  const asOf = asOfDate(reference.asOf);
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
      ...normalizeArtist(profile), genre: profile.artist.genre ?? niche?.genres[0], dataMode,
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

// Live chart genre trends for the campaign's target market, or the global mix when VYBE does not chart that market.
export async function studioTrends(country, signal) {
  signal?.throwIfAborted();
  const scope = chartScope(country?.toLowerCase(), "global");
  const summary = await getScopeSummary(scope);
  if (summary.status !== "available" || !summary.genres.items.length) return { trends: [], marketEvidence: null };
  const genres = summary.genres.items.slice(0, 12);
  const scored = summary.scoredSources ?? ["apple", "deezer"];
  const artists = (items) => items.slice(0, 5).map(({ artistName, leaderScore, growthScore, emergingScore, signals }) =>
    ({ name: artistName, leader_score: leaderScore, growth_score: growthScore, emerging_score: emergingScore, signals }));
  return {
    trends: genres.map(({ name }) => ({ name, related_genres: [name], markets: [summary.label], metrics: {} })),
    marketEvidence: {
      source: `${scored.map((id) => SOURCES[id]?.label ?? id).join(", ")} charts collected by VYBE`,
      scope: summary.scope, market: summary.label, as_of: summary.asOf, scoring_version: summary.scoringVersion,
      charts: summary.sources.filter((item) => item.fetchedAt && item.scored !== false).map(({ sourceLabel, regionLabel, status, fetchedAt }) =>
        ({ chart: `${sourceLabel} ${regionLabel}`, status, fetched_at: fetchedAt })),
      genres: genres.map(({ name, share, shareChange, artistCount }) =>
        ({ name, chart_weight_share_pct: share, share_change_pp: shareChange, artist_count: artistCount })),
      leaders: artists(summary.leaders),
      emerging: artists(summary.emerging),
      scope_note: "Observed chart positions. Genre shares are position-weighted VYBE genre categories from Apple Music song genres and Deezer album genres. Scores are VYBE heuristics, not forecasts.",
    },
  };
}

/**
 * Trends are VYBE genre categories, while the artist keeps its catalog genre. The genre joins the trend of its category,
 * so AI Studio's genre match uses the same categories as Trend Radar and chart fit.
 */
export function withArtistGenre(trends, genre) {
  const label = categoryLabel(labelCategory(genre));
  if (!label) return trends;
  return trends.map((trend) => trend.name === label && !trend.related_genres.includes(genre)
    ? { ...trend, related_genres: [...trend.related_genres, genre] } : trend);
}
