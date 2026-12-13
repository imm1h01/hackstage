// VYBE score of an underground catalog artist for a market: chart fit (how much of the market's chart weight sits in
// the artist's VYBE genre categories) weighted by the artist's local niche score (how far below the followers of the
// artists charting in their own country they are). The benchmark is the collected charts, the same data as Trend Radar.
// See the data and rankings section in the root README.
import { SOURCES } from "./config.js";
import { TAXONOMY_VERSION, categoriesOf, categoryLabel } from "./genres.js";

export const FIT_VERSION = "vybe-chart-fit-2";
export const FIT_METHOD = "VYBE score = chart fit × local niche score / 100. Chart fit is the share of the market's chart weight held by tracks in the artist's VYBE genre categories, from 0 to 100; a track's weight is 100 × (1 − ln(position) / ln(chart size + 1)) and every chart counts equally. The local niche score compares the artist's followers with the artists in their own country's chart: 100 without followers, 0 at the followers of the least-followed quarter of those artists. Known, signed, established and deceased artists are not evaluated. The score describes genre overlap and local visibility today. It does not estimate an artist's future audience.";

const round = (value) => Number.isFinite(value) ? Number(value.toFixed(2)) : null;
const text = (value) => typeof value === "string" && value.trim() ? value.trim() : null;
const count = (value) => Number.isFinite(value) ? value : null;

/** Category shares of a scope summary, with the context a chart-fit response reports. */
export function fitBenchmark(summary) {
  const available = summary?.status === "available";
  const items = available ? summary.genres?.items ?? [] : [];
  const shares = new Map(items.filter((item) => item.share > 0).map((item) => [item.id, item.share]));
  const scored = summary?.scoredSources ?? [];
  return {
    status: shares.size ? "available" : "unavailable",
    reason: shares.size ? null : available ? "chart_genres_unavailable" : summary?.reason ?? "charts_unavailable",
    scope: summary?.scope ?? null,
    label: summary?.label ?? null,
    asOf: summary?.asOf ?? null,
    date: summary?.genres?.latestDate ?? null,
    coverage: summary?.genres?.coverage ?? null,
    sources: scored.map((id) => SOURCES[id]?.label ?? id),
    charts: (summary?.sources ?? []).filter((item) => item.fetchedAt && item.scored !== false)
      .map(({ sourceLabel, regionLabel, fetchedAt, status }) => ({ chart: `${sourceLabel} ${regionLabel}`, fetchedAt, status })),
    taxonomyVersion: TAXONOMY_VERSION,
    methodology: FIT_VERSION,
    method: FIT_METHOD,
    shares,
  };
}

/** The fields chart fit needs from a catalog summary row or a full underground catalog record. */
export function fitArtist(row) {
  if (!row || typeof row !== "object") return null;
  const record = row.artist && typeof row.artist === "object";
  const id = text(record ? row.artist.artist_id : row.id);
  const name = text(record ? row.artist.name : row.name);
  if (!id || !name) return null;
  const single = text(record ? row.artist.genre : row.genre);
  const listed = Array.isArray(row.genres) ? row.genres.filter((genre) => text(genre)) : [];
  const streaming = record ? row.streaming?.genres : row.streamingGenres;
  return {
    id,
    name,
    country: text(record ? row.artist.country : row.country),
    // Catalog genres and the genres of the artist's newest streaming releases.
    genres: [...new Set([...listed, ...(single ? [single] : []), ...(Array.isArray(streaming) ? streaming.filter((genre) => text(genre)) : [])])],
    followers: count(record ? row.local_visibility?.followers : row.followers),
    localNiche: count(record ? row.local_visibility?.niche_score : row.localNiche),
    localReferenceFallback: (record ? row.local_visibility?.reference_fallback : row.localReferenceFallback) === true,
    eligibility: text(record ? row.eligibility?.status : row.eligibility),
    exclusions: record && Array.isArray(row.eligibility?.reasons) ? row.eligibility.reasons : [],
    signedLabel: record ? text(row.eligibility?.signed_label) : null,
    latestRelease: text(record ? row.streaming?.latest_release : row.latestRelease),
    verifiedReleases: count(record ? row.releases?.filter((release) => release.music_verified).length : row.verifiedReleases),
  };
}

export function scoreFit(artist, benchmark) {
  const categories = categoriesOf(artist.genres);
  const reason = artist.eligibility !== "eligible" ? "not_evaluated"
    : benchmark.status !== "available" ? benchmark.reason
      : !artist.genres.length ? "artist_genres_unavailable"
        : !categories.length ? "artist_genres_uncategorized"
          : artist.localNiche === null || artist.localReferenceFallback ? "local_niche_unavailable" : null;
  const matched = reason ? [] : categories.filter((id) => benchmark.shares.has(id));
  const fit = reason ? null : round(matched.reduce((total, id) => total + benchmark.shares.get(id), 0));
  return {
    ...artist,
    categories: categories.map((id) => ({ id, label: categoryLabel(id) })),
    matchedCategories: matched.map((id) => ({ id, label: categoryLabel(id), share: benchmark.shares.get(id) })),
    chartFit: fit,
    score: fit === null ? null : round(fit * artist.localNiche / 100),
    reason: reason ?? (matched.length ? null : "no_matching_chart_categories"),
  };
}

/** Eligible catalog artists ranked by VYBE score, highest first; artists that cannot be scored come last. */
export function rankFit(rows, benchmark, { artistCountry = null, limit = 24, offset = 0 } = {}) {
  const items = rows.map(fitArtist).filter((artist) => artist?.eligibility === "eligible" && (!artistCountry || artist.country === artistCountry))
    .map((artist) => scoreFit(artist, benchmark))
    .sort((first, second) => Number(first.score === null) - Number(second.score === null) || (second.score ?? 0) - (first.score ?? 0)
      || first.name.localeCompare(second.name, "en") || first.id.localeCompare(second.id));
  return {
    total: items.length,
    evaluatedCount: items.filter((item) => item.score !== null).length,
    matchedCount: items.filter((item) => item.matchedCategories.length).length,
    nextOffset: offset + limit < items.length ? offset + limit : null,
    items: items.slice(offset, offset + limit),
  };
}

/** A benchmark as returned to pages and API clients: the shares as a list instead of a Map. */
export function publicBenchmark({ shares, ...benchmark }) {
  return { ...benchmark, categories: [...shares].map(([id, share]) => ({ id, label: categoryLabel(id), share })) };
}
