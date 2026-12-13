import { SCOPES, SCORING, parseTarget } from "./config.js";
import { CATEGORIES, TAXONOMY_VERSION, categoryLabel, entryCategory } from "./genres.js";
import { findBaseline, upgradeHistory } from "./snapshot.js";

const hour = 3_600_000;
const round = (value, digits = 1) => Number.isFinite(value) ? Number(value.toFixed(digits)) : null;
const clip = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));

export const METHODOLOGY = Object.freeze({
  version: SCORING.version,
  leaderScore: "Average over the scope's available charts of 100 × (1 − ln(best position) / ln(chart size + 1)). A chart where the artist is absent counts as 0. The log scale follows the Zipf-like distribution of chart plays.",
  growthScore: "100 × (M_now − M_base) / M_now, clipped to 0–100, where M is YouTube views when two view counts exist and otherwise the Zipf play proxy 1 / position, and the baseline is the collection closest to 24 hours earlier, at least 1 hour old. A baseline older than 24 hours is scaled to a daily rate; a shorter interval is not extrapolated. For positions this equals (previous rank − current rank) / previous rank. A new entry climbs from chart size + 1. The artist's value is the mean over charts with a measurable change.",
  emergingScore: "Growth score × (1 − leader score / 200). Established chart leaders keep at most half of their growth, so rising artists rank ahead of superstars with similar movement.",
  breakoutScore: "0.6 × leader score + 0.4 × growth score. A heuristic index of observed chart strength and movement. It is not a forecast.",
  nicheEmergent: "Charting only in this market: absent from the worldwide chart and from every other market's charts, and showing a new entry, a climb of at least 10 places, a growth score of at least 50 or YouTube views growing at least 25% since the baseline (per day for baselines older than a day).",
  identity: "Tracks are credited to the primary artist named by the source. Artists are matched across sources by their accent- and punctuation-free name.",
  genres: "Apple Music song genres and Deezer album genres are mapped to VYBE genre categories (" + TAXONOMY_VERSION + "), the same categories VYBE gives catalog artists. A track without a genre label takes its artist's most frequent category in the other charts. A category's share is its part of the chart's position weight, 100 × (1 − ln(position) / ln(chart size + 1)), averaged over the scope's charts.",
  youtube: "YouTube charts are shown as published and kept for at most 30 days. YouTube's API policies forbid derived metrics without Google's approval, so YouTube data feeds these scores only in deployments approved for derived metrics.",
});

/** 0–100 strength of a chart position on a log scale: #1 = 100, last place ≈ 0. */
export function positionScore(position, size) {
  if (!Number.isInteger(position) || position < 1 || !Number.isInteger(size) || size < 1) return null;
  return round(100 * (1 - Math.log(position) / Math.log(size + 1)), 2);
}

/**
 * Share of current activity gained since the baseline. A baseline older than 24 hours is scaled to a daily rate.
 * A shorter interval is not extrapolated, so movement within a few hours is never inflated to a full day.
 */
export function dailyExponent(intervalHours) {
  return intervalHours > 24 ? 24 / intervalHours : 1;
}

export function growthFraction(now, base, intervalHours) {
  if (!(now > 0) || !(base > 0) || !(intervalHours > 0)) return null;
  return clip(1 - (base / now) ** dailyExponent(intervalHours));
}

function baselineIndex(point) {
  const tracks = new Map();
  for (const [trackId, position, , views] of point?.tracks ?? []) tracks.set(trackId, { position, views });
  return tracks;
}

/**
 * Compare each entry of the latest snapshot with the baseline observation. Without a baseline nothing is measured:
 * Deezer's time_add is not used because Deezer re-adds many tracks when it rebuilds its chart playlists.
 */
export function entryMovements(snapshot, history, scoring = SCORING) {
  const baseline = findBaseline(history, snapshot.fetchedAt, scoring);
  const latest = Date.parse(snapshot.fetchedAt);
  const intervalHours = baseline ? (latest - Date.parse(baseline.fetchedAt)) / hour : null;
  const previous = baselineIndex(baseline);
  const size = snapshot.entryCount;
  const entries = snapshot.entries.map((entry) => {
    const before = previous.get(entry.trackId);
    const previousPosition = before?.position ?? null;
    const isNewEntry = Boolean(baseline && !before);
    const interval = intervalHours;
    let growth = null;
    let viewGrowthPct = null;
    let basis = null;
    if (before && Number.isFinite(entry.viewCount) && Number.isFinite(before.views) && before.views > 0 && interval > 0) {
      viewGrowthPct = round(100 * ((entry.viewCount / before.views) ** dailyExponent(interval) - 1), 2);
      growth = growthFraction(entry.viewCount, before.views, interval);
      basis = "views";
    } else if (before && interval > 0) {
      growth = growthFraction(1 / entry.chartPosition, 1 / before.position, interval);
      basis = "position";
    } else if (isNewEntry && interval > 0) {
      growth = growthFraction(1 / entry.chartPosition, 1 / (size + 1), interval);
      basis = "new_entry";
    }
    return {
      ...entry,
      previousPosition,
      positionChange: previousPosition ? previousPosition - entry.chartPosition : null,
      isNewEntry,
      viewGrowthPct,
      growthScore: growth === null ? null : round(100 * growth, 2),
      growthBasis: basis,
    };
  });
  return { baselineAt: baseline?.fetchedAt ?? null, intervalHours: intervalHours === null ? null : round(intervalHours, 1), entries };
}

function displayName(names) {
  const ranked = [...names.entries()].sort((first, second) => second[1] - first[1] || first[0].localeCompare(second[0]));
  return ranked[0]?.[0] ?? null;
}

/**
 * Combine the latest charts of one scope into per-artist scores.
 * @param {string} scopeId
 * @param {Record<string, {snapshot: object | null, history: object | null, status?: string, error?: object | null}>} targets
 */
export function scoreScope(scopeId, targets, { scoring = SCORING, otherMarketArtists = null, index = new Map() } = {}) {
  const scope = SCOPES[scopeId];
  if (!scope) throw new Error(`Unknown scope ${scopeId}`);
  const charts = [];
  for (const key of scope.targets) {
    const state = targets[key];
    if (!state?.snapshot) continue;
    const movement = entryMovements(state.snapshot, state.history, scoring);
    charts.push({ key, snapshot: state.snapshot, ...movement });
  }
  const artists = new Map();
  for (const chart of charts) {
    const { source, region } = parseTarget(chart.key);
    for (const entry of chart.entries) {
      if (!entry.artistKey) continue;
      let artist = artists.get(entry.artistKey);
      if (!artist) {
        artist = { artistKey: entry.artistKey, names: new Map(), categories: new Map(), charts: new Map(), sourceIds: new Set() };
        artists.set(entry.artistKey, artist);
      }
      artist.names.set(entry.artistName, (artist.names.get(entry.artistName) ?? 0) + (entry.source === "youtube" ? 0.5 : 1));
      const { category } = entryCategory(entry.genres, entry.artistKey, index);
      if (category) artist.categories.set(category, (artist.categories.get(category) ?? 0) + 1);
      if (entry.sourceArtistId) artist.sourceIds.add(entry.sourceArtistId);
      const current = artist.charts.get(chart.key);
      if (!current) {
        artist.charts.set(chart.key, {
          target: chart.key, source, region, size: chart.snapshot.entryCount, fetchedAt: chart.snapshot.fetchedAt,
          bestPosition: entry.chartPosition, previousPosition: entry.previousPosition, positionChange: entry.positionChange,
          isNewEntry: entry.isNewEntry, growthScore: entry.growthScore, growthBasis: entry.growthBasis,
          viewGrowthPct: entry.viewGrowthPct, trackCount: 1,
          topTrack: { title: entry.songTitle, url: entry.url, position: entry.chartPosition },
          viewCount: entry.viewCount ?? null, popularity: entry.popularity ?? null,
        });
        continue;
      }
      current.trackCount += 1;
      if (Number.isFinite(entry.viewCount)) current.viewCount = (current.viewCount ?? 0) + entry.viewCount;
      if (Number.isFinite(entry.popularity)) current.popularity = Math.max(current.popularity ?? 0, entry.popularity);
      // The strongest rising track carries the chart's growth signal.
      if (entry.growthScore !== null && (current.growthScore === null || entry.growthScore > current.growthScore)) {
        Object.assign(current, { growthScore: entry.growthScore, growthBasis: entry.growthBasis, viewGrowthPct: entry.viewGrowthPct });
      }
      if (entry.isNewEntry) current.isNewEntry = true;
      if (entry.chartPosition < current.bestPosition) {
        Object.assign(current, {
          bestPosition: entry.chartPosition, previousPosition: entry.previousPosition, positionChange: entry.positionChange,
          topTrack: { title: entry.songTitle, url: entry.url, position: entry.chartPosition },
        });
      }
    }
  }

  const available = charts.length;
  const thresholds = scoring.signals;
  const items = [...artists.values()].map((artist) => {
    const presence = [...artist.charts.values()].sort((first, second) => first.bestPosition - second.bestPosition);
    const leader = available ? presence.reduce((total, chart) => total + (positionScore(chart.bestPosition, chart.size) ?? 0), 0) / available : null;
    const measured = presence.filter((chart) => chart.growthScore !== null);
    const growth = measured.length ? measured.reduce((total, chart) => total + chart.growthScore, 0) / measured.length : null;
    const emerging = growth === null ? null : growth * (1 - scoring.establishedDiscount * (leader ?? 0) / 100);
    const breakout = growth === null || leader === null ? null
      : scoring.breakoutWeights.leader * leader + scoring.breakoutWeights.growth * growth;
    const signals = [];
    if (presence.some((chart) => chart.isNewEntry)) signals.push("new_entry");
    if (presence.some((chart) => (chart.positionChange ?? 0) >= thresholds.rankClimbPositions
      || (chart.growthBasis !== "new_entry" && (chart.growthScore ?? 0) >= thresholds.growthScore))) signals.push("rank_climb");
    if (presence.some((chart) => (chart.viewGrowthPct ?? 0) >= thresholds.viewSurgePct)) signals.push("view_surge");
    const sources = [...new Set(presence.map((chart) => chart.source))];
    if (sources.length >= 2) signals.push("multi_source");
    const localOnly = scope.local && otherMarketArtists instanceof Set && !otherMarketArtists.has(artist.artistKey);
    if (localOnly) signals.push("local_only");
    const rising = signals.some((signal) => ["new_entry", "rank_climb", "view_surge"].includes(signal));
    const views = presence.filter((chart) => chart.source === "youtube" && Number.isFinite(chart.viewCount));
    const categories = [...artist.categories.entries()].sort((first, second) => second[1] - first[1]).map(([id]) => id).slice(0, 3);
    return {
      artistId: artist.artistKey,
      artistName: displayName(artist.names) ?? artist.artistKey,
      categories,
      genres: categories.map(categoryLabel),
      leaderScore: round(leader),
      growthScore: round(growth),
      emergingScore: round(emerging),
      breakoutScore: round(breakout),
      chartCount: presence.length,
      sources,
      signals,
      nicheEmergent: Boolean(localOnly && rising),
      metrics: {
        bestPosition: presence[0]?.bestPosition ?? null,
        youtubeViews: views.length ? views.reduce((total, chart) => total + chart.viewCount, 0) : null,
        deezerPopularity: presence.find((chart) => chart.source === "deezer")?.popularity ?? null,
      },
      charts: presence,
      sourceArtistIds: [...artist.sourceIds].slice(0, 6),
    };
  });
  return { charts, items };
}

const byScore = (key) => (first, second) => (second[key] ?? -1) - (first[key] ?? -1)
  || (second.leaderScore ?? -1) - (first.leaderScore ?? -1) || first.artistName.localeCompare(second.artistName);

export function rankArtists(items, key, limit = 50) {
  return items.filter((item) => item[key] !== null).sort(byScore(key)).slice(0, limit)
    .map((item, index) => ({ rank: index + 1, ...item }));
}

const order = new Map(CATEGORIES.map(({ id, order: position }) => [id, position]));

/**
 * Position-weighted category shares of one stored chart observation. Returns null when the tracks with a category
 * carry less than `minimumCoverage` of the chart's position weight, for example before Deezer album genres are known.
 */
export function chartCategoryShares(point, index, minimumCoverage = 0.5) {
  const weights = new Map();
  let total = 0;
  let categorized = 0;
  for (const [, position, artistKey, , labels] of point?.tracks ?? []) {
    const weight = positionScore(position, point.size) ?? 0;
    total += weight;
    const { category } = entryCategory(labels, artistKey, index);
    if (!category) continue;
    categorized += weight;
    weights.set(category, (weights.get(category) ?? 0) + weight);
  }
  if (!total || categorized / total < minimumCoverage) return null;
  return { coverage: categorized / total, shares: new Map([...weights].map(([category, weight]) => [category, weight / categorized])) };
}

/**
 * VYBE genre category shares of a scope per UTC day: the latest share, the change since the previous day with data,
 * the daily history and the top artists. Every chart counts equally; inside a chart a track counts by its position.
 */
/** Points closer together than this belong to one collection run, which fetches every chart within minutes. */
const RUN_GAP_MS = 20 * 60_000;
/** A chart missing from a run (for example after a timeout) counts with its previous observation for this long. */
const CARRY_MS = 36 * 3_600_000;

/**
 * Category shares after every collection run, so the history has one point per collection rather than per day.
 * Each point combines the latest observation of every chart at that time.
 */
export function genreTrends(scopeId, targets, { index = new Map(), points = 60, minimumCoverage = 0.5 } = {}) {
  const scope = SCOPES[scopeId];
  const observations = [];
  for (const key of scope.targets) {
    for (const point of upgradeHistory(targets[key]?.history).points) {
      const time = Date.parse(point.fetchedAt);
      if (point.size && Number.isFinite(time)) observations.push({ key, point, time });
    }
  }
  observations.sort((first, second) => first.time - second.time);
  const runs = [];
  for (const observation of observations) {
    const run = runs.at(-1);
    if (run && observation.time - run.start <= RUN_GAP_MS) {
      run.items.push(observation);
      run.end = observation.time;
    } else runs.push({ start: observation.time, end: observation.time, items: [observation] });
  }
  const current = new Map();
  const dayShares = new Map();
  for (const run of runs) {
    for (const { key, point, time } of run.items) current.set(key, { point, time });
    const charts = [...current.values()].filter(({ time }) => run.end - time <= CARRY_MS)
      .map(({ point }) => chartCategoryShares(point, index, minimumCoverage)).filter(Boolean);
    if (!charts.length) continue;
    const sums = new Map();
    for (const chart of charts) for (const [category, share] of chart.shares) sums.set(category, (sums.get(category) ?? 0) + share);
    dayShares.set(new Date(run.end).toISOString(), {
      charts: charts.length,
      coverage: charts.reduce((total, chart) => total + chart.coverage, 0) / charts.length,
      shares: new Map([...sums].map(([category, sum]) => [category, 100 * sum / charts.length])),
    });
  }
  const dates = [...dayShares.keys()].sort().slice(-points);
  const latestDate = dates.at(-1) ?? null;
  const baselineDate = dates.length > 1 ? dates.at(-2) : null;
  const latest = latestDate ? dayShares.get(latestDate) : null;
  const base = baselineDate ? dayShares.get(baselineDate) : null;
  const artistsByCategory = new Map();
  for (const key of scope.targets) {
    for (const entry of targets[key]?.snapshot?.entries ?? []) {
      const { category } = entryCategory(entry.genres, entry.artistKey, index);
      if (!category) continue;
      const list = artistsByCategory.get(category) ?? new Map();
      const known = list.get(entry.artistKey);
      if (!known || entry.chartPosition < known.bestPosition) {
        list.set(entry.artistKey, { artistId: entry.artistKey, artistName: entry.artistName, bestPosition: entry.chartPosition, target: key });
      }
      artistsByCategory.set(category, list);
    }
  }
  return {
    taxonomyVersion: TAXONOMY_VERSION,
    latestDate,
    baselineDate,
    coverage: latest ? { charts: latest.charts, categorizedPct: round(100 * latest.coverage, 1) } : null,
    items: [...(latest?.shares ?? new Map())].sort((first, second) => second[1] - first[1] || order.get(first[0]) - order.get(second[0]))
      .map(([category, share]) => ({
        id: category,
        name: categoryLabel(category),
        share: round(share, 2),
        shareChange: base ? round(share - (base.shares.get(category) ?? 0), 2) : null,
        artistCount: artistsByCategory.get(category)?.size ?? 0,
        history: dates.map((date) => ({ date, value: round(dayShares.get(date).shares.get(category) ?? 0, 2) })),
        topArtists: [...(artistsByCategory.get(category)?.values() ?? [])].sort((first, second) => first.bestPosition - second.bestPosition).slice(0, 8),
      })),
  };
}
