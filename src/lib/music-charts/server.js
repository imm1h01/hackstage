import "server-only";

import { COLLECTION, REGIONS, SCHEMA_VERSION, SCOPES, SCORING, SOURCES, scoredSources, sourceRegion, supportedTargets, targetKey } from "./config.js";
import { buildScopeSummary, chartArtistIndex, collectCharts, computeScopeSummaries, loadTargetStates } from "./collector.js";
import { fetchTarget } from "./adapters/index.js";
import { applyAlbumGenres, readAlbumCache } from "./enrich.js";
import { categoryLabel, labelsCategory } from "./genres.js";
import { entryMovements } from "./scoring.js";
import { isExpired, upgradeHistory, upgradeSnapshot } from "./snapshot.js";
import { createStoreFromEnv, storeKey } from "./store.js";

let storePromise = null;
const summaries = new Map();
const liveCharts = new Map();
const SUMMARY_SECONDS = 60;
// A stored summary older than this is rebuilt from the stored charts, which drop data past its retention period.
const STORED_SUMMARY_MS = SOURCES.youtube.retentionDays * 86_400_000;

export function chartStore() {
  storePromise ??= createStoreFromEnv(process.env).catch((error) => {
    storePromise = null;
    throw error;
  });
  return storePromise;
}

export function isScope(value) {
  return typeof value === "string" && Object.hasOwn(SCOPES, value);
}

export function chartScopes() {
  return Object.values(SCOPES).map(({ id, label, local }) => ({ id, label, local }));
}

function unavailable(scope, reason, message) {
  return {
    schemaVersion: SCHEMA_VERSION, scope, label: SCOPES[scope].label, local: SCOPES[scope].local, status: "unavailable", reason, message,
    asOf: null, generatedAt: new Date().toISOString(), sources: [], leaders: [], emerging: [], breakout: [], niche: [],
    genres: { items: [], latestDate: null, baselineDate: null, coverage: null }, charts: [], coverage: { availableCharts: 0, configuredCharts: SCOPES[scope].targets.length, artists: 0, measuredGrowth: 0 },
  };
}

/**
 * Latest rankings for a scope, from the stored summary or computed from stored snapshots. With `source`, the
 * rankings and genre trends use that scored source's charts only; artist categories still come from every scored chart.
 */
export async function getScopeSummary(scope, source = null) {
  if (!isScope(scope)) throw new Error(`Unknown chart scope ${scope}`);
  const scored = scoredSources(process.env);
  const only = scored.includes(source) ? source : null;
  const key = only ? `${scope}:${only}` : scope;
  const cached = summaries.get(key);
  if (cached && cached.expires > Date.now()) return cached.value;
  let summary;
  try {
    const store = await chartStore();
    if (only) {
      const states = await loadTargetStates(store, supportedTargets());
      summary = buildScopeSummary(scope, states, { scored: [only], index: chartArtistIndex(states, scored) });
    } else {
      summary = await store.read(storeKey("scopes", scope));
      const age = Date.now() - Date.parse(summary?.generatedAt);
      // Summaries stored by an earlier scoring version are recomputed from the stored snapshots.
      if (!summary || summary.schemaVersion !== SCHEMA_VERSION || summary.scoringVersion !== SCORING.version || !(age <= STORED_SUMMARY_MS)) {
        summary = (await computeScopeSummaries(store, { scopes: [scope], scored }))[scope];
      }
    }
    summary = { ...summary, source: only, store: store.describe() };
  } catch (error) {
    console.error(`[music-charts] reading ${key} failed`, error);
    return unavailable(scope, "store_unavailable", "Stored chart data could not be read.");
  }
  summaries.set(key, { value: summary, expires: Date.now() + SUMMARY_SECONDS * 1000 });
  return summary;
}

/** Sources whose charts feed the scores, for the per-source views. */
export function chartSources() {
  return scoredSources(process.env).map((id) => ({ id, label: SOURCES[id].label }));
}

export async function getRecentRuns(limit = 5) {
  const store = await chartStore();
  return ((await store.read("runs"))?.runs ?? []).slice(0, limit);
}

export async function runChartCollection(trigger, { signal } = {}) {
  const store = await chartStore();
  const report = await collectCharts({ store, trigger, signal });
  summaries.clear();
  liveCharts.clear();
  return report;
}

export function chartTarget(source, region) {
  if (!Object.hasOwn(SOURCES, source) || !Object.hasOwn(REGIONS, region) || sourceRegion(source, region) === null) return null;
  return targetKey(source, region);
}

function present(snapshot, history, status, error = null) {
  const { entries: published, ...meta } = snapshot;
  // Charts that do not feed the scores (YouTube unless approved) are returned as published, without movement or category.
  const scored = scoredSources(process.env).includes(snapshot.source);
  if (!scored) return { ...meta, status, error, scored, baselineAt: null, intervalHours: null, entries: published };
  const { entries, baselineAt, intervalHours } = entryMovements(snapshot, history);
  // One chart has no other charts to borrow an artist's category from, so only the track's own genre labels count here.
  const categorized = entries.map((entry) => {
    const category = labelsCategory(entry.genres);
    return { ...entry, category, categoryLabel: categoryLabel(category) };
  });
  return { ...meta, status, error, scored, baselineAt, intervalHours, entries: categorized };
}

/**
 * One source chart, fetched live through its adapter at most once per cache window.
 * If the source fails, the last stored snapshot is returned with status "stale".
 */
export async function getChart(source, region, { signal } = {}) {
  const key = chartTarget(source, region);
  if (!key) return null;
  const store = await chartStore().catch(() => null);
  const [stored, history, albumDocument] = store ? await Promise.all([
    store.read(storeKey("latest", key)).catch(() => null), store.read(storeKey("history", key)).catch(() => null),
    source === "deezer" ? store.read(storeKey("catalog", "deezer-albums")).catch(() => null) : null,
  ]) : [null, null, null];
  // Live Deezer charts reuse the album genres the collector has already looked up.
  const albums = readAlbumCache(albumDocument);
  const cached = liveCharts.get(key);
  if (cached && cached.expires > Date.now()) return present(cached.snapshot, upgradeHistory(history), "cached");
  try {
    const snapshot = applyAlbumGenres(await fetchTarget(key, { signal, runId: "live-request" }), albums);
    liveCharts.set(key, { snapshot, expires: Date.now() + COLLECTION.liveCacheSeconds * 1000 });
    return present(snapshot, upgradeHistory(history), "live");
  } catch (error) {
    if (signal?.aborted) throw error;
    const failure = { code: error?.code ?? "unexpected_error", message: error?.message ?? "Unknown error.", status: error?.status ?? null };
    const fallback = isExpired(stored, new Date(), SOURCES[source].retentionDays) ? null : upgradeSnapshot(stored);
    if (fallback) return present(applyAlbumGenres(fallback, albums), upgradeHistory(history), "stale", failure);
    return { target: key, source, region, status: "unavailable", error: failure, entries: [] };
  }
}
