import { createHash } from "node:crypto";
import { COLLECTION, REGIONS, SCHEMA_VERSION, SCORING, SOURCES, targetKey } from "./config.js";

const hour = 3_600_000;
const day = 24 * hour;

export function contentHash(entries) {
  const digest = createHash("sha256");
  digest.update(JSON.stringify(entries.map((entry) => [entry.trackId, entry.chartPosition, entry.viewCount ?? null])));
  return digest.digest("hex");
}

export function buildSnapshot({ source, region, raw, fetchedAt, runId = null }) {
  const entries = raw.entries.map((entry, index) => ({ ...entry, chartPosition: index + 1 }));
  return {
    schemaVersion: SCHEMA_VERSION,
    target: targetKey(source, region),
    source,
    region,
    country: REGIONS[region]?.country ?? null,
    regionLabel: REGIONS[region]?.label ?? region,
    sourceLabel: SOURCES[source].label,
    chart: raw.chart ?? SOURCES[source].chart,
    chartTitle: raw.chartTitle ?? null,
    endpoint: raw.endpoint ?? null,
    runId,
    fetchedAt,
    sourceUpdatedAt: raw.sourceUpdatedAt ?? null,
    attempts: raw.attempts ?? 1,
    contentHash: contentHash(entries),
    entryCount: entries.length,
    provenance: {
      kind: "observed",
      description: "Public chart positions as published by the source at fetch time.",
      terms: SOURCES[source].terms,
    },
    entries,
  };
}

const entryDefaults = {
  artistCredit: null, isrc: null, genres: [], releaseDate: null, playCount: null, viewCount: null, popularity: null,
  chartEntryAt: null, publishedAt: null, url: null, artworkUrl: null, sourceArtistId: null, sourceAlbumId: null,
};

/** Fill fields added after a snapshot was stored so old documents read like current ones. */
export function upgradeSnapshot(snapshot) {
  if (!snapshot || typeof snapshot !== "object" || !Array.isArray(snapshot.entries)) return null;
  if (snapshot.schemaVersion === SCHEMA_VERSION) return snapshot;
  return {
    sourceUpdatedAt: null, attempts: 1, runId: null, chartTitle: null,
    ...snapshot,
    schemaVersion: SCHEMA_VERSION,
    entries: snapshot.entries.map((entry) => ({ ...entryDefaults, ...entry })),
  };
}

export function historyPoint(snapshot) {
  return {
    runId: snapshot.runId,
    fetchedAt: snapshot.fetchedAt,
    hash: snapshot.contentHash,
    size: snapshot.entryCount,
    // [track, position, artist, views, source genre labels]. VYBE maps the labels to its genre categories when reading.
    tracks: snapshot.entries.map((entry) => [entry.trackId, entry.chartPosition, entry.artistKey, entry.viewCount ?? null,
      entry.genres?.length ? entry.genres.slice(0, 3) : null]),
  };
}

export function upgradeHistory(history) {
  if (!history || typeof history !== "object" || !Array.isArray(history.points)) return { schemaVersion: SCHEMA_VERSION, points: [] };
  return {
    schemaVersion: SCHEMA_VERSION,
    points: history.points.filter((point) => Number.isFinite(Date.parse(point?.fetchedAt)) && Array.isArray(point.tracks))
      .map((point) => ({ runId: null, hash: null, genres: null, ...point, size: point.size ?? point.tracks.length }))
      .sort((first, second) => Date.parse(first.fetchedAt) - Date.parse(second.fetchedAt)),
  };
}

/**
 * Append the snapshot to the history. A run within the duplicate window replaces the last point,
 * so a cron job delivered twice does not create two observations.
 */
export function appendHistory(history, snapshot, limit = COLLECTION.historyPoints, maxAgeDays = null) {
  const current = upgradeHistory(history);
  const point = historyPoint(snapshot);
  const time = Date.parse(point.fetchedAt);
  const oldest = maxAgeDays ? time - maxAgeDays * day : -Infinity;
  const points = current.points.filter((item) => Date.parse(item.fetchedAt) < time && Date.parse(item.fetchedAt) >= oldest);
  const last = points.at(-1);
  if (last && time - Date.parse(last.fetchedAt) < COLLECTION.duplicateWindowMinutes * 60_000) points.pop();
  points.push(point);
  return { schemaVersion: SCHEMA_VERSION, points: points.slice(-limit) };
}

/** True when a snapshot is older than its source's retention period (YouTube: 30 days). */
export function isExpired(snapshot, now, maxAgeDays) {
  if (!snapshot || !maxAgeDays) return false;
  const time = Date.parse(snapshot.fetchedAt);
  return !Number.isFinite(time) || now.getTime() - time > maxAgeDays * day;
}

/** History without the points older than the retention period. */
export function pruneHistory(history, now, maxAgeDays) {
  const current = upgradeHistory(history);
  if (!maxAgeDays) return current;
  const oldest = now.getTime() - maxAgeDays * day;
  return { ...current, points: current.points.filter((point) => Date.parse(point.fetchedAt) >= oldest) };
}

/** The history point closest to 24 hours before the latest observation, within the allowed window. */
export function findBaseline(history, latestFetchedAt, scoring = SCORING) {
  const latest = Date.parse(latestFetchedAt);
  if (!Number.isFinite(latest)) return null;
  const goal = latest - scoring.baselineTargetHours * hour;
  let best = null;
  for (const point of upgradeHistory(history).points) {
    const time = Date.parse(point.fetchedAt);
    const age = latest - time;
    if (age < scoring.baselineMinHours * hour || age > scoring.baselineMaxHours * hour) continue;
    if (!best || Math.abs(time - goal) < Math.abs(Date.parse(best.fetchedAt) - goal)) best = point;
  }
  return best;
}
