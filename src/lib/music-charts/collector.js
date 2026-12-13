import {
  COLLECTION, REGIONS, SCHEMA_VERSION, SCOPES, SOURCES, configuredRegions, parseTarget, scopeIds, scoredSources, supportedTargets,
} from "./config.js";
import { fetchTarget } from "./adapters/index.js";
import { createDeezerGenreEnricher, readAlbumCache, writeAlbumCache } from "./enrich.js";
import { artistCategoryIndex, categoryLabel, entryCategory } from "./genres.js";
import { SourceError } from "./http.js";
import { METHODOLOGY, entryMovements, genreTrends, rankArtists, scoreScope } from "./scoring.js";
import { appendHistory, isExpired, pruneHistory, upgradeSnapshot } from "./snapshot.js";
import { migrateStore, storeKey } from "./store.js";

const RANKED = 40;
const CHART_PREVIEW = 25;
const retentionDays = (key) => SOURCES[parseTarget(key).source].retentionDays ?? null;

export function collectionTargets(env = process.env) {
  return supportedTargets(configuredRegions(env.VYBE_CHART_REGIONS));
}

async function pool(items, limit, task) {
  const results = new Array(items.length);
  let next = 0;
  async function worker() {
    while (next < items.length) {
      const index = next;
      next += 1;
      results[index] = await task(items[index], index);
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, worker));
  return results;
}

function describeError(error) {
  if (error instanceof SourceError) return { code: error.code, message: error.message, status: error.status };
  return { code: error?.name === "StoreError" ? "store_error" : "unexpected_error", message: error?.message?.slice(0, 200) ?? "Unknown error.", status: null };
}

export async function loadTargetStates(store, keys, now = new Date()) {
  const states = {};
  await Promise.all(keys.map(async (key) => {
    const [snapshot, history] = await Promise.all([
      store.read(storeKey("latest", key)), store.read(storeKey("history", key)),
    ]);
    // Data past its source's retention period is ignored here and deleted by the next collection run.
    const days = retentionDays(key);
    states[key] = { snapshot: isExpired(snapshot, now, days) ? null : upgradeSnapshot(snapshot), history: pruneHistory(history, now, days) };
  }));
  return states;
}

/** Delete stored snapshots and history points past their source's retention period. */
async function purgeExpired(store, now) {
  await Promise.all(supportedTargets().filter((key) => retentionDays(key)).map(async (key) => {
    const days = retentionDays(key);
    const latest = await store.read(storeKey("latest", key));
    if (isExpired(latest, now, days)) await store.write(storeKey("latest", key), null);
    const history = await store.read(storeKey("history", key));
    if (!history) return;
    const pruned = pruneHistory(history, now, days);
    if (pruned.points.length !== (history.points?.length ?? 0)) await store.write(storeKey("history", key), pruned);
  }));
}

function sourceStatus(key, state, result, now, scored) {
  const { source, region } = parseTarget(key);
  const snapshot = state?.snapshot;
  const movement = snapshot && scored ? entryMovements(snapshot, state.history) : null;
  let status = snapshot ? "stored" : "missing";
  if (result) status = result.status === "ok" ? "live" : result.status === "not_configured" ? (snapshot ? "stale" : "not_configured") : snapshot ? "stale" : "failed";
  const age = snapshot ? (now - Date.parse(snapshot.fetchedAt)) / 3_600_000 : null;
  return {
    target: key, source, region, sourceLabel: SOURCES[source].label, regionLabel: REGIONS[region].label,
    chart: snapshot?.chart ?? SOURCES[source].chart, status, scored, ageHours: age === null ? null : Number(age.toFixed(1)),
    fetchedAt: snapshot?.fetchedAt ?? null, sourceUpdatedAt: snapshot?.sourceUpdatedAt ?? null,
    entryCount: snapshot?.entryCount ?? 0, baselineAt: movement?.baselineAt ?? null, intervalHours: movement?.intervalHours ?? null,
    historyPoints: state?.history?.points.length ?? 0, endpoint: snapshot?.endpoint ?? null, error: result?.error ?? null,
  };
}

function chartPreview(key, state, scored, index) {
  const snapshot = state?.snapshot;
  if (!snapshot) return null;
  // Charts that do not feed the scores are shown as published, without movement calculated from them.
  const { entries, baselineAt } = scored ? entryMovements(snapshot, state.history) : {
    baselineAt: null,
    entries: snapshot.entries.map((entry) => ({
      ...entry, previousPosition: null, positionChange: null, isNewEntry: false, viewGrowthPct: null, growthScore: null,
    })),
  };
  return {
    target: key, source: snapshot.source, region: snapshot.region, sourceLabel: snapshot.sourceLabel, regionLabel: snapshot.regionLabel,
    chart: snapshot.chart, fetchedAt: snapshot.fetchedAt, baselineAt, entryCount: snapshot.entryCount, scored,
    entries: entries.slice(0, CHART_PREVIEW).map((entry) => {
      // Unscored charts get no category either: for YouTube it would be a metric derived from API data.
      const { category, basis } = scored ? entryCategory(entry.genres, entry.artistKey, index) : { category: null, basis: null };
      return {
        chartPosition: entry.chartPosition, previousPosition: entry.previousPosition, positionChange: entry.positionChange,
        isNewEntry: entry.isNewEntry, artistId: entry.artistKey, artistName: entry.artistName, artistCredit: entry.artistCredit,
        songTitle: entry.songTitle, genres: entry.genres, category, categoryLabel: categoryLabel(category), categoryBasis: basis,
        viewCount: entry.viewCount, viewGrowthPct: entry.viewGrowthPct,
        popularity: entry.popularity, growthScore: entry.growthScore, url: entry.url, artworkUrl: entry.artworkUrl,
      };
    }),
  };
}

/** Artists in any stored chart of another market or of the worldwide chart. */
function otherMarketArtists(scopeId, states) {
  const artists = new Set();
  for (const [key, state] of Object.entries(states)) {
    if (parseTarget(key)?.region === scopeId) continue;
    for (const entry of state?.snapshot?.entries ?? []) artists.add(entry.artistKey);
  }
  return artists;
}

/** Artist → VYBE genre category from the genre labels in every stored chart of a scored source. */
export function chartArtistIndex(states, scored = scoredSources()) {
  return artistCategoryIndex(Object.entries(states).filter(([key]) => scored.includes(parseTarget(key)?.source))
    .map(([, state]) => state?.snapshot?.entries));
}

export function buildScopeSummary(scopeId, states, { results = {}, now = new Date(), scored = scoredSources(), index } = {}) {
  const scope = SCOPES[scopeId];
  const isScored = (key) => scored.includes(parseTarget(key)?.source);
  const scoredStates = Object.fromEntries(Object.entries(states).filter(([key]) => isScored(key)));
  const artistIndex = index ?? chartArtistIndex(states, scored);
  const { charts, items } = scoreScope(scopeId, scoredStates, {
    otherMarketArtists: scope.local ? otherMarketArtists(scopeId, scoredStates) : null, index: artistIndex,
  });
  const sources = scope.targets.map((key) => sourceStatus(key, states[key], results[key], now.getTime(), isScored(key)));
  const fetched = charts.map((chart) => Date.parse(chart.snapshot.fetchedAt)).filter(Number.isFinite);
  const emerging = rankArtists(items, "emergingScore", RANKED);
  return {
    schemaVersion: SCHEMA_VERSION,
    scope: scopeId,
    label: scope.label,
    local: scope.local,
    generatedAt: now.toISOString(),
    asOf: fetched.length ? new Date(Math.max(...fetched)).toISOString() : null,
    status: charts.length ? "available" : "unavailable",
    reason: charts.length ? null : "no_chart_snapshots",
    scoringVersion: METHODOLOGY.version,
    methodology: METHODOLOGY,
    scoredSources: scored,
    coverage: { availableCharts: charts.length, configuredCharts: scope.targets.filter(isScored).length, artists: items.length,
      measuredGrowth: items.filter((item) => item.growthScore !== null).length },
    sources,
    leaders: rankArtists(items, "leaderScore", RANKED),
    emerging,
    breakout: rankArtists(items, "breakoutScore", RANKED),
    niche: emerging.filter((item) => item.nicheEmergent).slice(0, 20),
    genres: genreTrends(scopeId, scoredStates, { index: artistIndex }),
    charts: scope.targets.map((key) => chartPreview(key, states[key], isScored(key), artistIndex)).filter(Boolean),
  };
}

export async function computeScopeSummaries(store, { results = {}, now = new Date(), scopes = scopeIds, scored = scoredSources() } = {}) {
  // Local scopes compare against every other market, so all targets are loaded.
  const states = await loadTargetStates(store, supportedTargets(), now);
  const index = chartArtistIndex(states, scored);
  return Object.fromEntries(scopes.map((scope) => [scope, buildScopeSummary(scope, states, { results, now, scored, index })]));
}

/**
 * Collect every configured chart once, store new observations and refresh the scope rankings.
 * A failed source keeps its previous snapshot, which the rankings keep using and mark as stale.
 */
export async function collectCharts({
  store, env = process.env, fetchImpl, signal, now = () => new Date(), trigger = "manual", targets = collectionTargets(env), logger = console,
  deezerAlbumOptions = {},
} = {}) {
  const started = now();
  const runId = `run-${started.toISOString().replace(/[-:.]/g, "").slice(0, 15)}Z`;
  await migrateStore(store, started);
  const known = new Set();
  const results = {};
  const albumKey = storeKey("catalog", "deezer-albums");
  const albums = readAlbumCache(await store.read(albumKey).catch(() => null));
  const enricher = createDeezerGenreEnricher({ albums, fetchImpl, signal, now, ...deezerAlbumOptions });
  const collect = async (key) => {
    const target = parseTarget(key);
    const begin = Date.now();
    const stored = await store.read(storeKey("latest", key)).catch(() => null);
    const previous = isExpired(stored, started, retentionDays(key)) ? null : upgradeSnapshot(stored);
    if (target.source === "youtube" && !env.YOUTUBE_API_KEY?.trim()) {
      results[key] = { target: key, status: "not_configured", error: { code: "not_configured", message: "Set YOUTUBE_API_KEY to collect YouTube charts.", status: null },
        lastSuccessAt: previous?.fetchedAt ?? null, durationMs: 0, attempts: 0 };
      return;
    }
    try {
      const snapshot = await enricher.enrich(await fetchTarget(key, { env, fetchImpl, signal, known, now, runId }));
      await store.write(storeKey("latest", key), snapshot);
      const history = await store.update(storeKey("history", key),
        (current) => appendHistory(current, snapshot, COLLECTION.historyPoints, retentionDays(key)));
      for (const entry of snapshot.entries) known.add(entry.artistKey);
      results[key] = { target: key, status: "ok", entryCount: snapshot.entryCount, attempts: snapshot.attempts,
        changed: previous?.contentHash !== snapshot.contentHash, historyPoints: history.points.length, durationMs: Date.now() - begin };
    } catch (error) {
      if (signal?.aborted) throw error;
      results[key] = { target: key, status: previous ? "stale" : "failed", error: describeError(error),
        attempts: error?.attempts ?? 1, lastSuccessAt: previous?.fetchedAt ?? null, durationMs: Date.now() - begin };
      logger?.warn?.(`[music-charts] ${key} failed: ${results[key].error.code} ${results[key].error.message}`);
      for (const entry of previous?.entries ?? []) known.add(entry.artistKey);
    }
  };
  // Apple and Deezer first: their artist names resolve collaborations in YouTube video titles.
  await pool(targets.filter((key) => !key.startsWith("youtube:")), COLLECTION.concurrency, collect);
  await pool(targets.filter((key) => key.startsWith("youtube:")), COLLECTION.concurrency, collect);

  await store.write(albumKey, writeAlbumCache(enricher.albums, now())).catch((error) => {
    logger?.warn?.(`[music-charts] Deezer album genres not saved: ${error?.message ?? error}`);
  });
  await purgeExpired(store, now());
  const scored = scoredSources(env);
  const summaries = await computeScopeSummaries(store, { results, now: now(), scored });
  await Promise.all(Object.entries(summaries).map(([scope, summary]) => store.write(storeKey("scopes", scope), summary)));
  const finished = now();
  const list = targets.map((key) => results[key]);
  const report = {
    runId, trigger, startedAt: started.toISOString(), finishedAt: finished.toISOString(), durationMs: finished - started,
    store: store.describe(),
    scoredSources: scored,
    deezerAlbumGenres: { ...enricher.stats, cached: enricher.albums.size },
    counts: {
      ok: list.filter((item) => item.status === "ok").length,
      stale: list.filter((item) => item.status === "stale").length,
      failed: list.filter((item) => item.status === "failed").length,
      notConfigured: list.filter((item) => item.status === "not_configured").length,
    },
    results: list,
    scopes: Object.fromEntries(Object.entries(summaries).map(([scope, summary]) => [scope, {
      status: summary.status, charts: summary.coverage.availableCharts, artists: summary.coverage.artists,
      measuredGrowth: summary.coverage.measuredGrowth,
    }])),
  };
  await store.update("runs", (current) => ({ schemaVersion: SCHEMA_VERSION, runs: [report, ...(current?.runs ?? [])].slice(0, COLLECTION.runLog) }));
  logger?.info?.(`[music-charts] ${runId} ${trigger}: ${report.counts.ok} ok, ${report.counts.stale} stale, ${report.counts.failed} failed, ${report.counts.notConfigured} not configured`);
  return report;
}
