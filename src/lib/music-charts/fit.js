// Chart fit: how much of a scope's chart weight sits in the VYBE genre categories of an underground catalog artist.
// The benchmark is the collected Apple Music and Deezer charts, the same data as Trend Radar. Documented in DATA_COLLECTION.md.
import { SOURCES } from "./config.js";
import { TAXONOMY_VERSION, categoriesOf, categoryLabel } from "./genres.js";

export const FIT_VERSION = "vybe-chart-fit-1";
export const FIT_METHOD = "Chart fit is the share of the scope's chart weight held by tracks in the artist's VYBE genre categories, from 0 to 100. A track's weight is 100 × (1 − ln(position) / ln(chart size + 1)) and every chart counts equally. It describes genre overlap with today's charts. It does not estimate an artist's future audience.";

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
  return {
    id,
    name,
    country: text(record ? row.artist.country : row.country),
    genres: [...new Set([...listed, ...(single ? [single] : [])])],
    listeners: count(record ? row.visibility?.unique_listeners : row.listeners),
    pageviewGrowth: count(record ? row.observed_growth?.gain_daily_views : row.pageviewGrowth),
    verifiedReleases: count(record ? row.releases?.filter((release) => release.music_verified).length : row.verifiedReleases),
  };
}

export function scoreFit(artist, benchmark) {
  const categories = categoriesOf(artist.genres);
  const reason = benchmark.status !== "available" ? benchmark.reason
    : !artist.genres.length ? "artist_genres_unavailable"
      : !categories.length ? "artist_genres_uncategorized" : null;
  const matched = reason ? [] : categories.filter((id) => benchmark.shares.has(id));
  return {
    ...artist,
    categories: categories.map((id) => ({ id, label: categoryLabel(id) })),
    matchedCategories: matched.map((id) => ({ id, label: categoryLabel(id), share: benchmark.shares.get(id) })),
    score: reason ? null : round(matched.reduce((total, id) => total + benchmark.shares.get(id), 0)),
    reason: reason ?? (matched.length ? null : "no_matching_chart_categories"),
  };
}

/** Catalog artists ranked by chart fit, highest first; artists that cannot be scored come last. */
export function rankFit(rows, benchmark, { artistCountry = null, limit = 24, offset = 0 } = {}) {
  const items = rows.map(fitArtist).filter((artist) => artist && (!artistCountry || artist.country === artistCountry))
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
