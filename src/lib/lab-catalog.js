import "server-only";

import { getRealModule } from "./intelligence";
import { intelligenceRequest, normalizeArtist } from "./intelligence-api";
import { realId } from "./intelligence-http";
import { METRICS } from "../features/ai-studio/contracts";
import { chartScope } from "./music-charts/config";
import { categoryLabel, labelCategory } from "./music-charts/genres";
import { getScopeSummary } from "./music-charts/server";

export function artistId(value) {
  return typeof value === "string" && value.trim() === value && value.length > 0 && value.length <= 120 ? value : null;
}

/** Eligible underground artists for the Lab tools: genres, followers, local niche score and releases. */
export async function sharedLabCatalog(limit, country = null) {
  const { data } = await intelligenceRequest("/real/niche/catalog-summary", {}, { timeoutMs: 4000 });
  if (Array.isArray(data?.items)) {
    // A label signs only artists from its own market.
    const items = country ? data.items.filter((item) => item.country === country) : data.items;
    return (limit ? items.slice(0, limit) : items).map(({ id, name, genre, genres, country, verifiedReleases, followers, localNiche, localReferenceFallback, latestRelease }) =>
      ({ id, name, genre, genres, country, source: "real", dataMode: "real_metadata", verifiedReleases, followers,
        localNiche: localReferenceFallback ? null : localNiche, latestRelease }));
  }
  const fallback = await intelligenceRequest("/real/niche/artists", { limit: limit ?? 50, ...(country ? { country } : {}) }, { timeoutMs: 4000 });
  return (fallback.data?.items ?? []).map((row) => ({
    id: row.artist.artist_id, name: row.artist.name, genre: row.artist.genre ?? row.genres[0], genres: row.genres,
    country: row.artist.country, source: "real", dataMode: "real_metadata",
    verifiedReleases: row.releases.filter((release) => release.music_verified).length,
    followers: row.local_visibility?.followers ?? null,
    localNiche: row.local_visibility?.reference_fallback ? null : row.local_visibility?.niche_score ?? null,
    latestRelease: row.streaming?.latest_release ?? null,
  }));
}

/** AI Studio evidence for a catalog artist: identity, genres, releases, local visibility and eligibility. */
export async function studioArtist(reference, { signal } = {}) {
  if (reference?.source !== "real" || !realId(reference.id)) return null;
  const [profileResult, nicheResult] = await Promise.all([
    getRealModule(reference.id, "", {}, { signal }),
    intelligenceRequest(`/real/niche/artists/${encodeURIComponent(reference.id)}`, {}, { signal }),
  ]);
  const profile = profileResult.data;
  if (!profile) return null;
  const niche = nicheResult.data;
  const dataMode = "real_metadata";
  return {
    ...normalizeArtist(profile), genre: profile.artist.genre ?? niche?.genres[0], dataMode,
    evidence: {
      artistId: reference.id, dataMode, metric: null,
      datasetId: profile.dataset_id, datasetRevision: profile.revision,
      provenance: { source: "VYBE underground catalog" },
      identity: { name: profile.artist.name, type: profile.artist.artist_type, disambiguation: profile.artist.disambiguation },
      undergroundCatalog: niche && {
        area: niche.area, region: niche.region, genres: niche.genres, streamingGenres: niche.streaming?.genres ?? [],
        verifiedReleases: niche.releases.map(({ title, date }) => ({ title, date })),
        latestRelease: niche.streaming?.latest_release ?? null,
        localVisibility: niche.local_visibility && {
          followers: niche.local_visibility.followers, nicheScore: niche.local_visibility.niche_score,
          referenceFollowers: niche.local_visibility.reference_followers, referenceFallback: niche.local_visibility.reference_fallback,
          methodology: niche.local_visibility.methodology,
        },
        eligibility: niche.eligibility && {
          status: niche.eligibility.status, reasons: niche.eligibility.reasons, signedLabel: niche.eligibility.signed_label,
          methodology: niche.eligibility.methodology,
        },
        updatedAt: niche.updated_at,
      },
      limitations: ["Daily listening history is unavailable for this brief. Followers are a count at retrieval, not listeners."],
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
  const artists = (items) => items.slice(0, 5).map(({ artistName, leaderScore, growthScore, emergingScore, signals }) =>
    ({ name: artistName, leader_score: leaderScore, growth_score: growthScore, emerging_score: emergingScore, signals }));
  return {
    trends: genres.map(({ name }) => ({ name, related_genres: [name], markets: [summary.label], metrics: {} })),
    marketEvidence: {
      source: "Charts collected by VYBE",
      scope: summary.scope, market: summary.label, as_of: summary.asOf, scoring_version: summary.scoringVersion,
      charts_collected: summary.coverage.availableCharts,
      genres: genres.map(({ name, share, shareChange, artistCount }) =>
        ({ name, chart_weight_share_pct: share, share_change_pp: shareChange, artist_count: artistCount })),
      leaders: artists(summary.leaders),
      emerging: artists(summary.emerging),
      scope_note: "Observed chart positions. Genre shares are position-weighted VYBE genre categories from the genres of the charting tracks and albums. Scores are VYBE heuristics, not forecasts.",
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
