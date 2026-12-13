// Deezer publishes genres per album, not per track. The collector looks up each chart album once, paced and within
// a per-run budget, and keeps the result in the "catalog/deezer-albums" document. Documented in DATA_COLLECTION.md.
import { COLLECTION } from "./config.js";
import { fetchDeezerAlbumGenres } from "./adapters/deezer.js";
import { SourceError } from "./http.js";

export const ALBUM_CACHE_VERSION = 1;
const day = 86_400_000;
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Album ID → { genres, checkedAt, seenAt } from the stored document, ignoring malformed records. */
export function readAlbumCache(document) {
  const albums = new Map();
  for (const [id, item] of Object.entries(document?.albums ?? {})) {
    if (!/^\d{1,15}$/.test(id) || !Array.isArray(item?.genres) || !Number.isFinite(Date.parse(item.checkedAt))) continue;
    const genres = item.genres.filter((genre) => typeof genre === "string" && genre.length <= 60).slice(0, 4);
    albums.set(id, { genres, checkedAt: item.checkedAt, seenAt: Number.isFinite(Date.parse(item.seenAt)) ? item.seenAt : item.checkedAt });
  }
  return albums;
}

/** The document to store. Albums no chart has listed for `keepDays` are dropped. */
export function writeAlbumCache(albums, now, keepDays = COLLECTION.albumCacheDays) {
  const oldest = now.getTime() - keepDays * day;
  const kept = [...albums].filter(([, item]) => Date.parse(item.seenAt) >= oldest).sort(([first], [second]) => Number(first) - Number(second));
  return { schemaVersion: ALBUM_CACHE_VERSION, updatedAt: now.toISOString(), albums: Object.fromEntries(kept) };
}

const albumNumber = (entry) => {
  const match = /^deezer:(\d{1,15})$/.exec(entry?.sourceAlbumId ?? "");
  return match ? match[1] : null;
};

/** Copy cached album genres onto Deezer chart entries. Entries whose album is unknown keep their labels. */
export function applyAlbumGenres(snapshot, albums) {
  if (snapshot?.source !== "deezer" || !albums?.size) return snapshot;
  return {
    ...snapshot,
    entries: snapshot.entries.map((entry) => {
      const cached = albums.get(albumNumber(entry));
      return cached?.genres.length ? { ...entry, genres: cached.genres } : entry;
    }),
  };
}

/** Start times at least `intervalMs` apart, shared by every caller. */
export function createPacer(intervalMs, { sleep = wait, clock = Date.now } = {}) {
  let next = 0;
  return async () => {
    const now = clock();
    const slot = Math.max(now, next);
    next = slot + intervalMs;
    if (slot > now) await sleep(slot - now);
  };
}

/**
 * Looks up Deezer album genres missing from the cache, then labels the chart's entries.
 * One enricher serves a whole collection run, so its lookup budget and pacing are shared by every Deezer chart.
 * Albums left over when the budget runs out keep empty genres and are looked up by the next run.
 */
export function createDeezerGenreEnricher({
  albums = new Map(), fetchImpl, signal, now = () => new Date(), limit = COLLECTION.deezerAlbumLookups,
  budgetMs = COLLECTION.deezerAlbumBudgetMs, intervalMs = COLLECTION.deezerAlbumIntervalMs, sleep = wait, clock = Date.now,
  recheckDays = COLLECTION.albumRecheckDays, concurrency = 3, attempts = 2, backoffMs = COLLECTION.backoffMs,
} = {}) {
  const pace = createPacer(intervalMs, { sleep, clock });
  const deadline = clock() + budgetMs;
  const inflight = new Map();
  const stats = { lookedUp: 0, failed: 0, deferred: 0 };
  const deferred = new Set();
  let started = 0;

  const due = (id, time) => {
    const cached = albums.get(id);
    if (!cached) return true;
    return !cached.genres.length && time - Date.parse(cached.checkedAt) > recheckDays * day;
  };

  async function lookup(id) {
    if (started >= limit || clock() >= deadline || signal?.aborted) {
      deferred.add(id);
      stats.deferred = deferred.size;
      return;
    }
    started += 1;
    await pace();
    const checkedAt = now().toISOString();
    try {
      const genres = await fetchDeezerAlbumGenres(Number(id), { fetchImpl, signal, attempts, backoffMs });
      albums.set(id, { genres, checkedAt, seenAt: checkedAt });
      stats.lookedUp += 1;
    } catch (error) {
      if (signal?.aborted) throw error;
      // A removed album is remembered as having no genres. Other failures are retried by the next run.
      if (error instanceof SourceError && error.code === "not_found") albums.set(id, { genres: [], checkedAt, seenAt: checkedAt });
      stats.failed += 1;
    }
  }

  async function enrich(snapshot) {
    if (snapshot?.source !== "deezer") return snapshot;
    const time = now().getTime();
    const seenAt = new Date(time).toISOString();
    const ids = [...new Set(snapshot.entries.map(albumNumber).filter(Boolean))];
    for (const id of ids) {
      const cached = albums.get(id);
      if (cached) albums.set(id, { ...cached, seenAt });
    }
    const missing = ids.filter((id) => due(id, time));
    let next = 0;
    const worker = async () => {
      while (next < missing.length) {
        const id = missing[next];
        next += 1;
        if (!inflight.has(id)) {
          // Another chart may have looked the album up since this list was made.
          if (!due(id, time)) continue;
          inflight.set(id, lookup(id).finally(() => inflight.delete(id)));
        }
        await inflight.get(id);
      }
    };
    await Promise.all(Array.from({ length: Math.min(concurrency, missing.length) }, worker));
    return applyAlbumGenres(snapshot, albums);
  }

  return { enrich, albums, stats };
}
