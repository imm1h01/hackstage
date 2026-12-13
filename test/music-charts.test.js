import assert from "node:assert/strict";
import { generateKeyPairSync } from "node:crypto";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { appleUrl, fetchAppleChart, parseAppleFeed } from "../src/lib/music-charts/adapters/apple.js";
import {
  DEEZER_CHARTS_USER, deezerAlbumUrl, deezerUrl, fetchDeezerChart, parseDeezerAlbumGenres, parseDeezerPlaylist,
} from "../src/lib/music-charts/adapters/deezer.js";
import { fetchTarget } from "../src/lib/music-charts/adapters/index.js";
import { fetchYouTubeChart, youtubeUrl } from "../src/lib/music-charts/adapters/youtube.js";
import { collectCharts } from "../src/lib/music-charts/collector.js";
import { chartScope, configuredRegions, parseTarget, scoredSources, supportedTargets } from "../src/lib/music-charts/config.js";
import { applyAlbumGenres, createDeezerGenreEnricher, createPacer, readAlbumCache, writeAlbumCache } from "../src/lib/music-charts/enrich.js";
import { fitArtist, fitBenchmark, publicBenchmark, rankFit, scoreFit } from "../src/lib/music-charts/fit.js";
import {
  CATEGORIES, artistCategoryIndex, categoriesOf, categoryOptions, entryCategory, labelCategory, labelsCategory, labelsInCategory,
} from "../src/lib/music-charts/genres.js";
import { createFirebaseStore, firebaseDatabaseUrl } from "../src/lib/music-charts/firebase-store.js";
import { SourceError, fetchJson, retryAfterMs } from "../src/lib/music-charts/http.js";
import {
  appleGenreLabels, applePrimaryArtist, artistKey, cleanSongTitle, count, creditPrefixes, foldName, httpsUrl, isoDate,
  primaryFromCredit, slugify,
} from "../src/lib/music-charts/normalize.js";
import { scopeResponse } from "../src/lib/music-charts/responses.js";
import {
  chartCategoryShares, entryMovements, genreTrends, growthFraction, positionScore, rankArtists, scoreScope,
} from "../src/lib/music-charts/scoring.js";
import { appendHistory, buildSnapshot, findBaseline, upgradeSnapshot } from "../src/lib/music-charts/snapshot.js";
import {
  StoreError, chartEnvironment, createFileStore, createMemoryStore, createStoreFromEnv, migrateStore, storeKey,
} from "../src/lib/music-charts/store.js";

// Every artist, song and number below is fictional test data, not a real chart observation.

const hour = 3_600_000;
const T0 = Date.parse("2026-12-10T06:00:00.000Z");
const iso = (time) => new Date(time).toISOString();
const seconds = (time) => Math.floor(time / 1000);
const near = (actual, expected, tolerance = 0.06) =>
  assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} is not within ${tolerance} of ${expected}`);
const json = (body, status = 200, headers = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });
const failsWith = (code) => (error) => error instanceof SourceError && error.code === code;

const ROSTER = ["Ana Exemplu", "Mihai Demo", "Luna Test", "Ioana Mostra", "Vlad Fictiv", "Sara Model", "Dan Schita", "Eva Pilot",
  "Tudor Ciorna", "Radu Proba", "Maria Draft", "Paul Sablon"];

function appleFeed(artists) {
  return { feed: { title: "Top Songs", results: artists.map((artist, index) => ({
    id: `1${String(index).padStart(3, "0")}`, name: `Cantec ${index + 1}`, artistName: artist, artistId: `9${index}`,
    artistUrl: `https://music.apple.com/ro/artist/${slugify(artist)}/9${index}`, releaseDate: "2026-11-20",
    genres: [{ genreId: index % 2 ? "18" : "14", name: "localized" }, { genreId: "34", name: "Muzică" }],
    url: `https://music.apple.com/ro/song/${index}`,
  })) } };
}

function deezerPlaylist(tracks) {
  return { id: 1, title: "Top Test", creator: { id: DEEZER_CHARTS_USER }, tracks: { data: tracks.map(({ id, artist, added, album }) => ({
    id, title: `Piesa ${id}`, rank: 500000, time_add: seconds(added), isrc: `TEST0${String(id).padStart(7, "0")}`,
    link: `https://www.deezer.com/track/${id}`, artist: { id: id + 1000, name: artist }, ...(album ? { album: { id: album } } : {}),
  })) } };
}

function deezerAlbum(id, genres, primary = genres[0]?.id ?? -1) {
  return { id, title: `Album ${id}`, genre_id: primary, genres: { data: genres.map(({ id: genre, name }) => ({ id: genre, name, type: "genre" })) } };
}

/** fetch stand-in that answers by URL prefix and records every request. */
function router(routes) {
  const calls = [];
  async function fetchImpl(url) {
    const href = String(url);
    calls.push(href);
    for (const [prefix, respond] of routes) if (href.startsWith(prefix)) return respond(href);
    return json({ error: "unexpected request" }, 418);
  }
  return { fetchImpl, calls };
}

function chartEntry(source, artistName, extra = {}) {
  const key = artistKey(artistName);
  return {
    source, country: "RO", chartPosition: 0, artistName, artistCredit: artistName, artistKey: key, songTitle: `Song of ${artistName}`,
    trackId: `${source}:${key}`, sourceArtistId: null, isrc: null, genres: [], releaseDate: null, playCount: null, viewCount: null,
    popularity: null, chartEntryAt: null, publishedAt: null, url: null, artworkUrl: null, ...extra,
  };
}

function chart(source, region, rows, time) {
  const entries = rows.map((row) => (typeof row === "string" ? chartEntry(source, row) : chartEntry(source, row[0], row[1])));
  return buildSnapshot({ source, region, raw: { entries }, fetchedAt: iso(time) });
}

test("chart configuration lists every supported source and region", () => {
  const targets = supportedTargets();
  assert.equal(targets.length, 16);
  assert.ok(targets.includes("deezer:global"));
  assert.equal(targets.includes("apple:global"), false);
  assert.equal(parseTarget("youtube:global"), null);
  assert.deepEqual(parseTarget("apple:ro"), { source: "apple", region: "ro", key: "apple:ro" });
  assert.deepEqual(configuredRegions(" RO, global, xx "), ["ro", "global"]);
  assert.equal(configuredRegions("").length, 6);
  assert.equal(chartScope("ro"), "ro");
  assert.equal(chartScope("toString"), "global");
  assert.equal(chartScope(undefined, "ro"), "ro");
  assert.deepEqual(scoredSources({}), ["apple", "deezer"]);
  assert.deepEqual(scoredSources({ VYBE_YOUTUBE_DERIVED_METRICS: " Approved " }), ["apple", "deezer", "youtube"]);
  assert.deepEqual(scoredSources({ VYBE_YOUTUBE_DERIVED_METRICS: "yes" }), ["apple", "deezer"]);
});

test("artist names fold accents and punctuation and keep group names whole", () => {
  assert.equal(foldName("Zoë Exemplu & Co."), "zoe exemplu and co");
  assert.equal(artistKey("A$AP Proba"), "asap-proba");
  assert.equal(artistKey("Ana-Maria  Exemplu"), "ana-maria-exemplu");
  assert.equal(slugify("Rock 'n' Test"), "rock-n-test");
  assert.deepEqual(creditPrefixes("Nord, Sud & Vest"), ["Nord", "Nord, Sud", "Nord, Sud & Vest"]);
  assert.deepEqual(creditPrefixes("Ana feat. Mihai"), ["Ana", "Ana feat. Mihai"]);
  assert.equal(applePrimaryArtist("Ana Exemplu, Mihai Demo", "https://music.apple.com/ro/artist/ana-exemplu/1"), "Ana Exemplu");
  assert.equal(applePrimaryArtist("Nord, Sud & Vest", "https://music.apple.com/ro/artist/nord-sud-vest/2"), "Nord, Sud & Vest");
  assert.equal(primaryFromCredit("Nord, Sud & Vest", new Set(["nord-sud-and-vest"])), "Nord, Sud & Vest");
  assert.equal(primaryFromCredit("Nord, Sud & Vest"), "Nord");
  assert.equal(cleanSongTitle("Cântec (Official Music Video) [4K]"), "Cântec");
  assert.deepEqual(appleGenreLabels([{ genreId: 34, name: "Music" }, { genreId: "14", name: "Musik" },
    { genreId: "999", name: "Polka" }, { genreId: "50000064", name: "Pop" }]), ["Pop", "Polka"]);
  assert.equal(count("123"), 123);
  assert.equal(count("-5"), null);
  assert.equal(count(1.5), null);
  assert.equal(httpsUrl("http://example.com/a"), null);
  assert.equal(httpsUrl("https://user:pass@example.com/a"), null);
  assert.equal(isoDate("2026-12-01T00:00:00Z"), "2026-12-01");
  assert.equal(isoDate("12/01/2026"), null);
});

test("Retry-After accepts seconds and HTTP dates within the bound", () => {
  const now = Date.parse("2026-12-12T12:00:00Z");
  assert.equal(retryAfterMs("2", now), 2000);
  assert.equal(retryAfterMs("Sat, 12 Dec 2026 12:00:03 GMT", now), 3000);
  assert.equal(retryAfterMs("10", now), null);
  assert.equal(retryAfterMs("soon", now), null);
  assert.equal(retryAfterMs(null, now), null);
});

test("fetchJson retries overload with Retry-After and fails fast on client errors", async () => {
  let calls = 0;
  const attempts = [];
  const result = await fetchJson("https://charts.test/a", {
    fetchImpl: async () => (++calls === 1 ? new Response("busy", { status: 503, headers: { "Retry-After": "0" } }) : json({ ok: true })),
    onAttempt: (index) => attempts.push(index),
  });
  assert.deepEqual(result, { body: { ok: true }, attempts: 2 });
  assert.deepEqual(attempts, [1, 2]);

  let missing = 0;
  await assert.rejects(fetchJson("https://charts.test/b", { fetchImpl: async () => { missing += 1; return json({ message: "gone" }, 404); } }),
    (error) => failsWith("not_found")(error) && error.status === 404 && error.attempts === 1 && !error.retryable && error.body.message === "gone");
  assert.equal(missing, 1);
});

test("fetchJson gives up after the configured attempts on network errors and invalid JSON", async () => {
  let calls = 0;
  await assert.rejects(fetchJson("https://charts.test/c", {
    backoffMs: 0, random: () => 0, fetchImpl: async () => { calls += 1; throw new TypeError("fetch failed"); },
  }), (error) => failsWith("network_error")(error) && error.attempts === 3 && error.retryable);
  assert.equal(calls, 3);
  await assert.rejects(fetchJson("https://charts.test/d", { attempts: 2, backoffMs: 0, fetchImpl: async () => new Response("<html>") }),
    (error) => failsWith("invalid_json")(error) && error.attempts === 2);
});

test("fetchJson turns a hung request into a timeout and passes caller aborts through", async (t) => {
  // AbortSignal.timeout does not keep the event loop alive by itself; a real socket would.
  const alive = setInterval(() => {}, 10);
  t.after(() => clearInterval(alive));
  const hang = (_url, { signal }) => new Promise((_resolve, reject) => {
    if (signal.aborted) return reject(signal.reason);
    signal.addEventListener("abort", () => reject(signal.reason), { once: true });
  });
  await assert.rejects(fetchJson("https://charts.test/e", { attempts: 1, timeoutMs: 20, fetchImpl: hang }), failsWith("timeout"));
  const controller = new AbortController();
  controller.abort(new Error("caller stopped"));
  await assert.rejects(fetchJson("https://charts.test/f", { signal: controller.signal, fetchImpl: hang }),
    (error) => !(error instanceof SourceError) && error.message === "caller stopped");
});

test("Apple feed keeps the primary artist from the artist URL and maps genre IDs", () => {
  const body = { feed: { title: "Top Songs", results: [
    { id: "101", name: "Cântec   Nou", artistName: "Ana Exemplu & Mihai Demo", artistId: "201",
      artistUrl: "https://music.apple.com/ro/artist/ana-exemplu/201", releaseDate: "2026-11-20",
      genres: [{ genreId: "14", name: "Pop" }, { genreId: "34", name: "Muzică" }],
      url: "https://music.apple.com/ro/song/101", artworkUrl100: "https://images.example.com/101.jpg" },
    { id: "102", name: "Ecou", artistName: "Nord, Sud & Vest", artistId: "202",
      artistUrl: "https://music.apple.com/ro/artist/nord-sud-vest/202", genres: [{ genreId: "18", name: "Hip-Hop/Rap" }] },
    { id: 103, name: "Numeric id", artistName: "Luna Test" },
    { id: "104", name: "Final", artistName: "Luna Test", artistUrl: "not a url",
      genres: [{ genreId: "7", name: "Electronica" }, { genreId: "17", name: "Dance" }], artworkUrl100: "http://images.example.com/104.jpg" },
  ] } };
  const { entries, chartTitle } = parseAppleFeed(body, "ro");
  assert.equal(chartTitle, "Top Songs");
  assert.deepEqual(entries.map((entry) => [entry.chartPosition, entry.artistName, entry.songTitle]),
    [[1, "Ana Exemplu", "Cântec Nou"], [2, "Nord, Sud & Vest", "Ecou"], [3, "Luna Test", "Final"]]);
  assert.deepEqual([entries[0].artistCredit, entries[0].artistKey, entries[0].trackId, entries[0].sourceArtistId],
    ["Ana Exemplu & Mihai Demo", "ana-exemplu", "apple:101", "apple:201"]);
  assert.deepEqual([entries[0].country, entries[0].releaseDate, entries[0].playCount], ["RO", "2026-11-20", null]);
  assert.deepEqual(entries[0].genres, ["Pop"]);
  assert.deepEqual(entries[2].genres, ["Dance/Electronic"]);
  assert.equal(entries[2].artworkUrl, null);
  assert.throws(() => parseAppleFeed({ feed: {} }, "ro"), failsWith("invalid_payload"));
});

test("Apple adapter requests the most-played feed of the storefront", async () => {
  const { fetchImpl, calls } = router([[appleUrl("ro"), () => json(appleFeed(ROSTER))]]);
  const result = await fetchAppleChart("ro", { fetchImpl });
  assert.deepEqual(calls, ["https://rss.marketingtools.apple.com/api/v2/ro/music/most-played/100/songs.json"]);
  assert.equal(result.endpoint, calls[0]);
  assert.equal(result.entries.length, 12);
  assert.deepEqual(result.entries[1].genres, ["Hip-Hop/Rap"]);
  await assert.rejects(fetchAppleChart("global", { fetchImpl }), failsWith("unsupported_region"));
});

test("Deezer playlist parsing keeps chart entry times, popularity and ISRC and checks the owner", () => {
  const body = { title: "Top Romania", creator: { id: DEEZER_CHARTS_USER }, tracks: { data: [
    { id: 3001, title: "Ritm", rank: 812345, time_add: seconds(T0 - 48 * hour), isrc: "TEST02600001",
      link: "https://www.deezer.com/track/3001", artist: { id: 4001, name: "Radu Proba" }, album: { id: 5001, cover_medium: "https://images.example.com/3001.jpg" } },
    { id: 3002, title: "Valuri", rank: "n/a", time_add: seconds(T0 - hour), isrc: "bad", artist: { id: 4002, name: "Ioana Mostra" } },
    { id: "3003", title: "Text id", artist: { name: "Luna Test" } },
  ] } };
  const { entries, sourceUpdatedAt, chartTitle } = parseDeezerPlaylist(body, "ro");
  assert.equal(chartTitle, "Top Romania");
  assert.deepEqual(entries.map((entry) => [entry.chartPosition, entry.trackId, entry.popularity, entry.isrc]),
    [[1, "deezer:3001", 812345, "TEST02600001"], [2, "deezer:3002", null, null]]);
  assert.deepEqual([entries[0].chartEntryAt, entries[0].country, entries[0].sourceArtistId], [iso(T0 - 48 * hour), "RO", "deezer:4001"]);
  assert.deepEqual(entries.map((entry) => entry.sourceAlbumId), ["deezer:5001", null]);
  assert.equal(sourceUpdatedAt, iso(T0 - hour));
  assert.equal(parseDeezerPlaylist(body, "global").entries[0].country, null);
  assert.throws(() => parseDeezerPlaylist({ ...body, creator: { id: 1 } }, "ro"), failsWith("unexpected_owner"));
  assert.throws(() => parseDeezerPlaylist({ error: { type: "DataException", message: "no data", code: 800 } }, "ro"), failsWith("not_found"));
});

test("Deezer adapter retries a quota error that arrives with HTTP 200 once", async () => {
  let calls = 0;
  const playlist = deezerPlaylist(ROSTER.map((artist, index) => ({ id: 100 + index, artist, added: T0 })));
  const quota = { error: { type: "Exception", message: "Quota limit exceeded", code: 4 } };
  const result = await fetchDeezerChart("ro", { fetchImpl: async () => json(++calls === 1 ? quota : playlist), backoffMs: 0, limit: 5 });
  assert.equal(calls, 2);
  assert.equal(result.endpoint, "https://api.deezer.com/playlist/1279117071");
  assert.equal(result.entries.length, 5);
  let missing = 0;
  await assert.rejects(fetchDeezerChart("global", {
    backoffMs: 0, fetchImpl: async () => { missing += 1; return json({ error: { code: 800, message: "no data" } }); },
  }), failsWith("not_found"));
  assert.equal(missing, 1);
});

test("YouTube adapter needs a key, keeps it out of the endpoint and parses music videos", async () => {
  assert.equal(new URL(youtubeUrl("RO", 80)).searchParams.get("maxResults"), "50");
  assert.equal(new URL(youtubeUrl("RO")).searchParams.has("key"), false);
  let unexpected = 0;
  await assert.rejects(fetchYouTubeChart("ro", { fetchImpl: async () => { unexpected += 1; return json({}); } }), failsWith("not_configured"));
  assert.equal(unexpected, 0);
  await assert.rejects(fetchYouTubeChart("global", { apiKey: "test-key" }), failsWith("unsupported_region"));

  const body = { items: [
    { id: "vid1", snippet: { title: "Nord, Sud & Vest - Ecou (Official Video)", channelTitle: "NordSudVestVEVO", channelId: "UC1",
      categoryId: "10", publishedAt: "2026-12-01T10:00:00Z", thumbnails: { medium: { url: "https://images.example.com/vid1.jpg" } } },
    statistics: { viewCount: "123456", likeCount: "789", commentCount: "12" } },
    { id: "vid2", snippet: { title: "Valuri | Live la radio", channelTitle: "IoanaMostraVEVO", categoryId: "10" }, statistics: { viewCount: "5000" } },
    { id: "vid3", snippet: { title: "Vlog de weekend", channelTitle: "Vlogger", categoryId: "22" }, statistics: { viewCount: "999999" } },
    { id: "vid4", snippet: { title: "Ana Exemplu x Mihai Demo - Cântec Nou [4K]", channelTitle: "Ana Exemplu", categoryId: "10" }, statistics: {} },
  ] };
  const requested = [];
  const result = await fetchYouTubeChart("ro", {
    apiKey: "secret-test-key", known: new Set([artistKey("Nord, Sud & Vest")]),
    fetchImpl: async (url) => { requested.push(new URL(url)); return json(body); },
  });
  assert.equal(requested[0].searchParams.get("key"), "secret-test-key");
  assert.equal(requested[0].searchParams.get("regionCode"), "RO");
  assert.equal(result.endpoint.includes("secret-test-key"), false);
  assert.deepEqual(result.entries.map((entry) => [entry.chartPosition, entry.artistName, entry.songTitle, entry.artistConfidence, entry.viewCount]), [
    [1, "Nord, Sud & Vest", "Ecou", "title", 123456],
    [2, "Ioana Mostra", "Valuri", "channel", 5000],
    [3, "Ana Exemplu", "Cântec Nou", "title", null],
  ]);
  assert.equal(result.entries[2].artistCredit, "Ana Exemplu x Mihai Demo");
  assert.equal(result.entries[0].url, "https://www.youtube.com/watch?v=vid1");
});

test("YouTube quota errors are reported by reason and not retried", async () => {
  let calls = 0;
  const fetchImpl = async () => {
    calls += 1;
    return json({ error: { code: 403, message: "quota", errors: [{ reason: "quotaExceeded", domain: "youtube.quota" }] } }, 403);
  };
  await assert.rejects(fetchYouTubeChart("ro", { apiKey: "test-key", fetchImpl }),
    (error) => failsWith("quota_exceeded")(error) && error.status === 403 && !error.retryable);
  assert.equal(calls, 1);
});

test("fetchTarget validates the target and rejects charts with too few entries", async () => {
  await assert.rejects(fetchTarget("spotify:ro"), failsWith("unsupported_target"));
  await assert.rejects(fetchTarget("youtube:ro", { env: {} }), failsWith("not_configured"));
  const small = router([[appleUrl("ro"), () => json(appleFeed(ROSTER.slice(0, 3)))]]);
  await assert.rejects(fetchTarget("apple:ro", { fetchImpl: small.fetchImpl }), failsWith("insufficient_entries"));
  const full = router([[appleUrl("ro"), () => json(appleFeed(ROSTER))]]);
  const snapshot = await fetchTarget("apple:ro", { fetchImpl: full.fetchImpl, now: () => new Date(T0), runId: "run-test" });
  assert.deepEqual([snapshot.target, snapshot.fetchedAt, snapshot.entryCount, snapshot.runId], ["apple:ro", iso(T0), 12, "run-test"]);
  assert.equal(snapshot.provenance.kind, "observed");
  assert.match(snapshot.contentHash, /^[a-f0-9]{64}$/);
});

test("snapshots renumber positions, hash their content and dedupe repeated runs in history", () => {
  const first = chart("apple", "ro", ["Ana Exemplu", "Mihai Demo"], T0);
  assert.deepEqual(first.entries.map((entry) => entry.chartPosition), [1, 2]);
  assert.equal(chart("apple", "ro", ["Ana Exemplu", "Mihai Demo"], T0 + hour).contentHash, first.contentHash);
  assert.notEqual(chart("apple", "ro", ["Mihai Demo", "Ana Exemplu"], T0).contentHash, first.contentHash);
  let history = appendHistory(null, first);
  history = appendHistory(history, chart("apple", "ro", ["Mihai Demo", "Ana Exemplu"], T0 + 10 * 60_000));
  assert.deepEqual(history.points.map((point) => point.fetchedAt), [iso(T0 + 10 * 60_000)]);
  history = appendHistory(history, chart("apple", "ro", ["Ana Exemplu"], T0 + 24 * hour));
  history = appendHistory(history, chart("apple", "ro", ["Ana Exemplu"], T0 + 48 * hour), 2);
  assert.deepEqual(history.points.map((point) => point.fetchedAt), [iso(T0 + 24 * hour), iso(T0 + 48 * hour)]);
  // The last field holds the track's source genre labels; this test chart has none.
  assert.deepEqual(history.points[1].tracks, [["apple:ana-exemplu", 1, "ana-exemplu", null, null]]);
});

test("the growth baseline is the observation closest to 24 hours earlier within 1 to 72 hours", () => {
  const points = (offsets) => ({ points: offsets.map((offset) => ({ fetchedAt: iso(T0 - offset * hour), tracks: [] })) });
  assert.equal(findBaseline(points([30, 23, 5]), iso(T0)).fetchedAt, iso(T0 - 23 * hour));
  assert.equal(findBaseline(points([80, 5, 2]), iso(T0)).fetchedAt, iso(T0 - 5 * hour));
  assert.equal(findBaseline(points([1.5]), iso(T0)).fetchedAt, iso(T0 - 1.5 * hour));
  assert.equal(findBaseline(points([80, 0.5]), iso(T0)), null);
  assert.equal(findBaseline(points([70]), iso(T0)).fetchedAt, iso(T0 - 70 * hour));
  assert.equal(upgradeSnapshot(null), null);
  const upgraded = upgradeSnapshot({ schemaVersion: 0, entries: [{ trackId: "apple:1", artistKey: "a" }] });
  assert.equal(upgraded.schemaVersion, 1);
  assert.deepEqual([upgraded.entries[0].genres, upgraded.entries[0].viewCount], [[], null]);
});

test("position and growth scores follow the documented formulas", () => {
  assert.equal(positionScore(1, 100), 100);
  near(positionScore(10, 100), 100 * (1 - Math.log(10) / Math.log(101)), 0.01);
  assert.ok(positionScore(100, 100) > 0 && positionScore(100, 100) < 1);
  assert.equal(positionScore(0, 100), null);
  assert.equal(growthFraction(2, 1, 24), 0.5);
  assert.equal(growthFraction(1, 2, 24), 0);
  // Shorter intervals are not extrapolated to a day; longer ones are scaled down to a daily rate.
  assert.equal(growthFraction(2, 1, 12), 0.5);
  assert.equal(growthFraction(2, 1, 1), 0.5);
  assert.equal(growthFraction(4, 1, 48), 0.5);
  assert.equal(growthFraction(0, 1, 24), null);
});

test("movements compare positions with the baseline and score new entries from below the chart", () => {
  const names = Array.from({ length: 20 }, (_, index) => `Artist ${index + 1}`);
  const before = chart("apple", "ro", names, T0);
  const after = chart("apple", "ro", [...names.slice(0, 9), "Artist 20", ...names.slice(9, 18), "Newcomer"], T0 + 24 * hour);
  const { baselineAt, intervalHours, entries } = entryMovements(after, appendHistory(null, before));
  assert.deepEqual([baselineAt, intervalHours], [iso(T0), 24]);
  const find = (name) => entries.find((entry) => entry.artistName === name);
  const climber = find("Artist 20");
  assert.deepEqual([climber.previousPosition, climber.positionChange, climber.growthBasis], [20, 10, "position"]);
  near(climber.growthScore, 50, 0.01);
  assert.equal(find("Artist 1").growthScore, 0);
  assert.deepEqual([find("Artist 10").positionChange, find("Artist 10").growthScore], [-1, 0]);
  const newcomer = find("Newcomer");
  assert.deepEqual([newcomer.isNewEntry, newcomer.previousPosition, newcomer.growthBasis], [true, null, "new_entry"]);
  near(newcomer.growthScore, 100 * (1 - 20 / 21), 0.01);
});

test("YouTube view counts drive growth when two observations exist", () => {
  const before = chart("youtube", "ro", [["Vlad Fictiv", { viewCount: 1000 }], ["Sara Model", { viewCount: 100 }]], T0);
  const after = chart("youtube", "ro", [["Sara Model", { viewCount: 400 }], ["Vlad Fictiv", { viewCount: 1100 }]], T0 + 12 * hour);
  const [sara, vlad] = entryMovements(after, appendHistory(null, before)).entries;
  assert.equal(sara.growthBasis, "views");
  near(sara.viewGrowthPct, 300, 0.01);
  near(sara.growthScore, 75, 0.01);
  near(vlad.viewGrowthPct, 10, 0.01);
  near(vlad.growthScore, 100 * (1 - 1 / 1.1), 0.01);
});

test("without a baseline nothing is measured, even for tracks Deezer added recently", () => {
  const latest = chart("deezer", "ro", [
    ["Eva Pilot", { chartEntryAt: iso(T0 - 30 * 24 * hour) }], ["Tudor Ciorna", { chartEntryAt: iso(T0 - 6 * hour) }],
  ], T0);
  const { baselineAt, intervalHours, entries } = entryMovements(latest, appendHistory(null, latest));
  assert.deepEqual([baselineAt, intervalHours], [null, null]);
  assert.deepEqual(entries.map((entry) => [entry.isNewEntry, entry.growthScore, entry.growthBasis]), [[false, null, null], [false, null, null]]);
});

test("scope scores combine charts, discount established leaders and flag local-only risers", () => {
  const appleBefore = chart("apple", "ro", ["Ana Exemplu", "Mihai Demo", "Luna Test", "Ioana Mostra", "Radu Proba"], T0);
  const appleNow = chart("apple", "ro", ["Ana Exemplu", "Radu Proba", "Mihai Demo", "Luna Test", "Nou Venit"], T0 + 24 * hour);
  const deezerNow = chart("deezer", "ro", [
    ["Ana Exemplu", { chartEntryAt: iso(T0 - 40 * 24 * hour) }], ["Mihai Demo", { chartEntryAt: iso(T0 - 20 * 24 * hour) }],
    ["Maria Draft", { chartEntryAt: iso(T0 + 12 * hour) }],
  ], T0 + 24 * hour);
  const { charts, items } = scoreScope("ro", {
    "apple:ro": { snapshot: appleNow, history: appendHistory(appendHistory(null, appleBefore), appleNow) },
    "deezer:ro": { snapshot: deezerNow, history: appendHistory(null, deezerNow) },
  }, { otherMarketArtists: new Set(["ana-exemplu"]) });
  const artist = (name) => items.find((item) => item.artistName === name);
  assert.equal(charts.length, 2);
  assert.equal(items.length, 6);
  assert.equal(artist("Ioana Mostra"), undefined);

  const leader = artist("Ana Exemplu");
  assert.deepEqual([leader.leaderScore, leader.growthScore, leader.emergingScore, leader.breakoutScore], [100, 0, 0, 60]);
  assert.deepEqual(leader.signals, ["multi_source"]);
  assert.equal(leader.nicheEmergent, false);

  // Radu Proba climbed from #5 to #2 on Apple and is absent from Deezer, which counts as 0 for the leader score.
  const riser = artist("Radu Proba");
  const riserLeader = positionScore(2, 5) / 2;
  near(riser.leaderScore, riserLeader);
  assert.equal(riser.growthScore, 60);
  near(riser.emergingScore, 60 * (1 - 0.5 * riserLeader / 100));
  near(riser.breakoutScore, 0.6 * riserLeader + 0.4 * 60);
  assert.deepEqual(riser.signals, ["rank_climb", "local_only"]);
  assert.equal(riser.nicheEmergent, true);
  assert.deepEqual(artist("Nou Venit").signals, ["new_entry", "local_only"]);
  // Deezer has no baseline yet, so its recently added track is not a measured new entry.
  const unmeasured = artist("Maria Draft");
  assert.deepEqual([unmeasured.growthScore, unmeasured.signals, unmeasured.nicheEmergent], [null, ["local_only"], false]);
  assert.equal(artist("Mihai Demo").nicheEmergent, false);

  assert.deepEqual(rankArtists(items, "emergingScore").map((item) => item.artistName),
    ["Radu Proba", "Nou Venit", "Ana Exemplu", "Mihai Demo", "Luna Test"]);
  assert.deepEqual(rankArtists(items, "leaderScore", 2).map((item) => [item.rank, item.artistName]), [[1, "Ana Exemplu"], [2, "Mihai Demo"]]);
});

test("VYBE genre categories map Apple, Deezer and catalog genre labels with the same rules", () => {
  // Apple Music and Deezer chart genres, then MusicBrainz and Wikidata catalog genres.
  const expected = {
    "Hip-Hop/Rap": "hip-hop", "Rap/Hip Hop": "hip-hop", "hip-hop": "hip-hop", rapping: "hip-hop",
    "R&B/Soul": "rnb-soul", "Soul & Funk": "rnb-soul", "contemporary r&b": "rnb-soul", "rhythm and blues": "rnb-soul",
    "Dance/Electronic": "electronic", Dance: "electronic", Electro: "electronic", "dark ambient": "electronic",
    "Singer/Songwriter": "folk", "traditional folk music": "folk", "Música Mexicana": "latin", "Latin Music": "latin", tango: "latin",
    "K-Pop": "asian-pop", "Asian Music": "asian-pop", "t-pop": "asian-pop", OPM: "asian-pop", World: "world", manele: "world",
    "Films/Games": "soundtrack", "Children's Music": "children", Kids: "children", Schlager: "pop", "pop music": "pop",
    // The longest phrase wins; equal lengths go to the category listed first.
    "dance-pop": "pop", "latin pop": "latin", "pop rock": "rock", "indie rock": "alternative", "alternative metal": "metal",
    "alternative country": "country", "turbo-folk": "world", "lo-fi hip hop": "hip-hop", "garage rock": "rock",
    "experimental rock": "rock", experimental: "experimental", "noise pop": "alternative",
    // Occasions and formats are not genres.
    Holiday: null, Music: null, instrumental: null, "": null, 42: null,
  };
  for (const [label, category] of Object.entries(expected)) assert.equal(labelCategory(label), category, label);
  assert.equal(labelCategory(42), null);
  assert.equal(new Set(CATEGORIES.map(({ id }) => id)).size, CATEGORIES.length);
  // A track takes its first label with a category: Apple lists the primary genre first.
  assert.equal(labelsCategory(["Holiday", "Pop"]), "pop");
  assert.deepEqual(categoriesOf(["rock music", "hard rock", "hip hop", "noise", "Holiday"]), ["rock", "hip-hop", "experimental"]);
  assert.deepEqual(categoryOptions(["jazz", "pop music", "dance-pop", "Holiday"]), [{ id: "jazz", label: "Jazz" }, { id: "pop", label: "Pop" }]);
  assert.deepEqual(labelsInCategory(["pop music", "dance-pop", "pop rock", "jazz"], "pop"), ["pop music", "dance-pop"]);

  const index = artistCategoryIndex([
    [{ artistKey: "ana-exemplu", genres: ["Pop"] }, { artistKey: "ana-exemplu", genres: ["Dance"] }, { artistKey: "ana-exemplu", genres: ["Pop"] }],
    [{ artistKey: "radu-proba", genres: ["Rock"] }, { artistKey: "radu-proba", genres: ["Hip-Hop/Rap"] }, { artistKey: "luna-test", genres: [] }],
  ]);
  // Most frequent category; a tie goes to the category listed first (Hip-hop before Rock).
  assert.deepEqual([...index], [["ana-exemplu", "pop"], ["radu-proba", "hip-hop"]]);
  assert.deepEqual(entryCategory(["Rock"], "ana-exemplu", index), { category: "rock", basis: "label" });
  assert.deepEqual(entryCategory([], "ana-exemplu", index), { category: "pop", basis: "artist" });
  assert.deepEqual(entryCategory(null, "luna-test", index), { category: null, basis: null });
});

test("Deezer album genres are read by genre ID with the primary genre first", () => {
  const album = deezerAlbum(5001, [{ id: 132, name: "Pop" }, { id: 116, name: "Rap/Hip Hop" }, { id: 999, name: "Manele" }], 116);
  assert.deepEqual(parseDeezerAlbumGenres(album), ["Rap/Hip Hop", "Pop", "Manele"]);
  // Deezer localizes names by the caller's country, so known IDs keep their English names.
  assert.deepEqual(parseDeezerAlbumGenres(deezerAlbum(5002, [{ id: 113, name: "Dans" }])), ["Dance"]);
  assert.deepEqual(parseDeezerAlbumGenres({ id: 5003, genre_id: 98 }), ["Classical"]);
  assert.deepEqual(parseDeezerAlbumGenres(deezerAlbum(5004, [], -1)), []);
  assert.throws(() => parseDeezerAlbumGenres({ error: { code: 800, message: "no data" } }), failsWith("not_found"));
  assert.throws(() => parseDeezerAlbumGenres({ title: "no id" }), failsWith("invalid_payload"));
  assert.equal(deezerAlbumUrl(5001), "https://api.deezer.com/album/5001");
});

test("album genre lookups are paced, share one budget across charts and keep their results", async () => {
  let clock = 1_000;
  const waits = [];
  const sleep = async (ms) => { waits.push(ms); clock += ms; };
  const pace = createPacer(125, { sleep, clock: () => clock });
  await pace(); await pace(); await pace();
  assert.deepEqual(waits, [125, 125]);

  const albums = readAlbumCache({ albums: {
    7001: { genres: ["Rock"], checkedAt: iso(T0 - 24 * hour) },
    7009: { genres: [], checkedAt: iso(T0 - 40 * 24 * hour) },
    bad: { genres: ["Pop"], checkedAt: iso(T0) },
    7010: { genres: "Pop", checkedAt: iso(T0) },
  } });
  assert.deepEqual([...albums.keys()], ["7001", "7009"]);
  const { fetchImpl, calls } = router([
    [deezerAlbumUrl(7002), () => json(deezerAlbum(7002, [{ id: 116, name: "Rap/Hip Hop" }]))],
    [deezerAlbumUrl(7003), () => json({ error: { code: 800, message: "no data" } })],
    [deezerAlbumUrl(7004), () => json({ message: "busy" }, 503)],
    [deezerAlbumUrl(7009), () => json(deezerAlbum(7009, [{ id: 132, name: "Pop" }]))],
  ]);
  const enricher = createDeezerGenreEnricher({ albums, fetchImpl, now: () => new Date(T0), limit: 4, intervalMs: 0, backoffMs: 0, sleep, clock: () => clock });
  const deezer = (region, rows) => chart("deezer", region, rows.map(([name, album]) => [name, { sourceAlbumId: `deezer:${album}` }]), T0);
  const ro = await enricher.enrich(deezer("ro", [["Ana Exemplu", 7001], ["Radu Proba", 7002], ["Luna Test", 7003], ["Mihai Demo", 7004], ["Eva Pilot", 7009]]));
  const gb = await enricher.enrich(deezer("gb", [["Radu Proba", 7002], ["Sara Model", 7005]]));
  assert.deepEqual(ro.entries.map((entry) => entry.genres), [["Rock"], ["Rap/Hip Hop"], [], [], ["Pop"]]);
  assert.deepEqual(gb.entries.map((entry) => entry.genres), [["Rap/Hip Hop"], []]);
  // 7001 is cached, 7009 had no genres 40 days ago and is checked again, 7002 is requested once for both charts,
  // 7004 fails twice and stays uncached, and 7005 waits for the next run because the budget of four is spent.
  const albumCalls = calls.map((url) => url.split("/").at(-1));
  assert.deepEqual(albumCalls.sort(), ["7002", "7003", "7004", "7004", "7009"]);
  assert.deepEqual(enricher.stats, { lookedUp: 2, failed: 2, deferred: 1 });
  assert.deepEqual(enricher.albums.get("7003").genres, []);
  assert.equal(enricher.albums.has("7004"), false);
  assert.equal((await enricher.enrich(chart("apple", "ro", ["Ana Exemplu"], T0))).entries[0].genres.length, 0);

  const stored = writeAlbumCache(new Map([...enricher.albums, ["6000", { genres: ["Pop"], checkedAt: iso(T0 - 200 * 24 * hour), seenAt: iso(T0 - 100 * 24 * hour) }]]), new Date(T0));
  assert.deepEqual(Object.keys(stored.albums), ["7001", "7002", "7003", "7009"]);
  assert.equal(stored.albums["7001"].seenAt, iso(T0));
  const live = applyAlbumGenres(deezer("ro", [["Ana Exemplu", 7001], ["Sara Model", 7005]]), readAlbumCache(stored));
  assert.deepEqual(live.entries.map((entry) => entry.genres), [["Rock"], []]);
});

test("genre trends weigh tracks by chart position, borrow artist categories and skip thinly labelled charts", () => {
  const day1 = chart("apple", "ro", [["Ana Exemplu", { genres: ["Pop"] }], ["Mihai Demo", { genres: ["Pop"] }],
    ["Luna Test", { genres: ["Hip-Hop/Rap"] }], ["Ioana Mostra", { genres: ["Holiday", "Pop"] }]], T0);
  const day2 = chart("apple", "ro", [["Ana Exemplu", { genres: ["Pop"] }], ["Luna Test", { genres: ["Hip-Hop/Rap"] }],
    ["Radu Proba", { genres: ["Hip-Hop/Rap"] }], ["Vlad Fictiv", { genres: ["Rock"] }]], T0 + 24 * hour);
  // Deezer has no album genres yet on day 2 except for one track: below half of its weight, so it is left out.
  const deezer2 = chart("deezer", "ro", [["Nou Venit", { genres: [] }], ["Maria Draft", { genres: [] }], ["Sara Model", { genres: ["Jazz"] }]], T0 + 24 * hour);
  const history = appendHistory(appendHistory(null, day1), day2);
  assert.deepEqual(history.points[1].tracks[0], ["apple:ana-exemplu", 1, "ana-exemplu", null, ["Pop"]]);
  const index = artistCategoryIndex([day2.entries]);
  const weight = (position) => positionScore(position, 4);
  const total = weight(1) + weight(2) + weight(3) + weight(4);
  const { latestDate, baselineDate, coverage, items } = genreTrends("ro", {
    "apple:ro": { snapshot: day2, history }, "deezer:ro": { snapshot: deezer2, history: appendHistory(null, deezer2) },
  }, { index });
  // One history point per collection run: the Deezer chart of the second run has too little genre coverage.
  assert.deepEqual([latestDate, baselineDate, coverage], [iso(T0 + 24 * hour), iso(T0), { charts: 1, categorizedPct: 100 }]);
  assert.deepEqual(items.map((item) => item.id), ["pop", "hip-hop", "rock"]);
  near(items[0].share, 100 * weight(1) / total, 0.01);
  near(items[1].share, 100 * (weight(2) + weight(3)) / total, 0.01);
  near(items[1].shareChange, 100 * (weight(2) + weight(3) - weight(3)) / total, 0.02);
  near(items[0].history[0].value, 100 * (weight(1) + weight(2) + weight(4)) / total, 0.01);
  assert.deepEqual([items[1].name, items[1].artistCount, items[2].shareChange > 0], ["Hip-hop & rap", 2, true]);
  assert.equal(Math.round(items.reduce((sum, item) => sum + item.share, 0)), 100);

  // Points stored before labels were kept read their tracks' categories from the artist index.
  // An uncategorized #1 carries most of a two-track chart's weight, so that chart has too little genre coverage.
  const legacy = { fetchedAt: iso(T0), size: 2, tracks: [["apple:y", 1, "unknown-artist", null], ["apple:x", 2, "ana-exemplu", null]] };
  assert.equal(chartCategoryShares(legacy, index), null);
  const known = { ...legacy, tracks: [["apple:x", 1, "ana-exemplu", null], ["apple:z", 2, "radu-proba", null]] };
  assert.deepEqual([...chartCategoryShares(known, index).shares.keys()], ["pop", "hip-hop"]);
});

test("the VYBE score weights chart fit by local niche and ranks only eligible artists", () => {
  const summary = {
    status: "available", scope: "ro", label: "Romania", asOf: iso(T0), scoredSources: ["apple", "deezer"],
    sources: [{ sourceLabel: "Apple Music", regionLabel: "Romania", fetchedAt: iso(T0), status: "live", scored: true },
      { sourceLabel: "YouTube", regionLabel: "Romania", fetchedAt: iso(T0), status: "live", scored: false }],
    genres: { latestDate: "2026-12-10", coverage: { charts: 2, categorizedPct: 96.5 }, items: [
      { id: "hip-hop", share: 40 }, { id: "pop", share: 35 }, { id: "electronic", share: 25 }, { id: "rock", share: 0 },
    ] },
  };
  const benchmark = fitBenchmark(summary);
  assert.deepEqual([benchmark.status, benchmark.methodology, benchmark.sources, benchmark.charts.length, [...benchmark.shares.keys()]],
    ["available", "vybe-chart-fit-2", ["Apple Music", "Deezer"], 1, ["hip-hop", "pop", "electronic"]]);
  assert.deepEqual(publicBenchmark(benchmark).categories[0], { id: "hip-hop", label: "Hip-hop & rap", share: 40 });

  const eligible = { eligibility: "eligible", localNiche: 50 };
  const rows = [
    { id: "mb-1", name: "Eva Pilot", genre: "hip hop", genres: ["hip hop", "dance-pop", "trap"], country: "RO", ...eligible, localNiche: 80, followers: 120, verifiedReleases: 2 },
    { id: "mb-2", name: "Dan Schita", genre: "techno", country: "DE", ...eligible, localNiche: 100 },
    { id: "mb-3", name: "Tudor Ciorna", genres: ["doom metal"], country: "RO", ...eligible },
    { id: "mb-4", name: "Paul Sablon", genres: ["sound art"], country: "RO", ...eligible },
    { id: "mb-5", name: "Sara Model", genres: ["instrumental"], country: "RO", ...eligible },
    { id: "mb-6", name: "Ana Exemplu", genres: [], country: "RO", ...eligible },
    // Streaming release genres join the catalog genres.
    { id: "mb-7", name: "Ilie Proba", genres: [], streamingGenres: ["Pop"], country: "RO", ...eligible },
    { id: "mb-8", name: "Radu Fara Scor", genres: ["pop"], country: "RO", eligibility: "eligible", localNiche: null },
    { id: "mb-9", name: "Vedeta Cunoscuta", genres: ["pop"], country: "RO", eligibility: "excluded", localNiche: 0 },
    { id: "mb-10", name: "Fara Verificare", genres: ["pop"], country: "RO", eligibility: "unverified", localNiche: null },
    { id: "", name: "No id", ...eligible },
  ];
  const page = rankFit(rows, benchmark);
  assert.deepEqual(page.items.map((item) => [item.name, item.chartFit, item.score, item.reason]), [
    ["Eva Pilot", 75, 60, null], ["Dan Schita", 25, 25, null], ["Ilie Proba", 35, 17.5, null],
    ["Paul Sablon", 0, 0, "no_matching_chart_categories"], ["Tudor Ciorna", 0, 0, "no_matching_chart_categories"],
    ["Ana Exemplu", null, null, "artist_genres_unavailable"], ["Radu Fara Scor", null, null, "local_niche_unavailable"],
    ["Sara Model", null, null, "artist_genres_uncategorized"],
  ]);
  assert.deepEqual([page.total, page.evaluatedCount, page.matchedCount, page.nextOffset], [8, 5, 3, null]);
  assert.deepEqual(page.items[0].matchedCategories.map(({ id, share }) => [id, share]), [["hip-hop", 40], ["pop", 35]]);
  const romania = rankFit(rows, benchmark, { artistCountry: "RO", limit: 2, offset: 0 });
  assert.deepEqual([romania.total, romania.nextOffset, romania.items.map((item) => item.name)], [7, 2, ["Eva Pilot", "Ilie Proba"]]);

  // A full catalog record and a summary row describe the same artist.
  const record = {
    artist: { artist_id: "mb-1", name: "Eva Pilot", country: "RO", genre: "hip hop" }, genres: ["trap"],
    streaming: { genres: ["Pop"], latest_release: "2026-10-01" }, local_visibility: { followers: 120, niche_score: 80 },
    eligibility: { status: "eligible", reasons: [], signed_label: null }, releases: [{ music_verified: true }, { music_verified: false }],
  };
  assert.deepEqual(fitArtist(record), { id: "mb-1", name: "Eva Pilot", country: "RO", genres: ["trap", "hip hop", "Pop"],
    followers: 120, localNiche: 80, localReferenceFallback: false, eligibility: "eligible", exclusions: [], signedLabel: null, latestRelease: "2026-10-01", verifiedReleases: 1 });
  const fallback = fitArtist({ ...record, local_visibility: { ...record.local_visibility, reference_fallback: true } });
  assert.equal(scoreFit(fallback, benchmark).reason, "local_niche_unavailable");
  assert.equal(scoreFit(fallback, benchmark).score, null);
  const unavailable = fitBenchmark({ status: "unavailable", reason: "no_chart_snapshots", genres: { items: [] } });
  assert.deepEqual(scoreFit(fitArtist(record), unavailable).reason, "no_chart_snapshots");
  assert.equal(fitBenchmark({ status: "available", genres: { items: [] } }).reason, "chart_genres_unavailable");

  // Known, signed, established and deceased artists are not evaluated, and say why.
  const signed = fitArtist({ ...record, eligibility: { status: "excluded", reasons: ["signed", "established"], signed_label: "Casa Fixture" } });
  const verdict = scoreFit(signed, benchmark);
  assert.deepEqual([verdict.score, verdict.chartFit, verdict.reason, verdict.exclusions, verdict.signedLabel],
    [null, null, "not_evaluated", ["signed", "established"], "Casa Fixture"]);
});

test("collection labels Deezer tracks with album genres once and reports VYBE genre categories", async () => {
  const APPLE_RO = appleUrl("ro");
  const DEEZER_RO = deezerUrl(1279117071);
  const albumGenres = { 801: [{ id: 116, name: "Rap/Hip Hop" }], 802: [{ id: 132, name: "Pop" }], 803: [{ id: 113, name: "Dans" }] };
  const tracks = ROSTER.map((artist, index) => ({ id: 100 + index, artist, added: T0, album: 801 + (index % 3) }));
  const routes = [
    [APPLE_RO, () => json(appleFeed(ROSTER))],
    [DEEZER_RO, () => json(deezerPlaylist(tracks))],
    ...Object.entries(albumGenres).map(([id, genres]) => [deezerAlbumUrl(Number(id)), () => json(deezerAlbum(Number(id), genres))]),
  ];
  const store = createMemoryStore();
  const first = router(routes);
  const report = await collectCharts({ store, env: {}, fetchImpl: first.fetchImpl, now: () => new Date(T0), logger: null,
    targets: ["apple:ro", "deezer:ro"], deezerAlbumOptions: { intervalMs: 0 } });
  assert.deepEqual(report.deezerAlbumGenres, { lookedUp: 3, failed: 0, deferred: 0, cached: 3 });
  assert.equal(first.calls.filter((url) => url.includes("/album/")).length, 3);
  const deezer = await store.read("latest/deezer-ro");
  assert.deepEqual(deezer.entries.slice(0, 3).map((entry) => entry.genres), [["Rap/Hip Hop"], ["Pop"], ["Dance"]]);
  assert.deepEqual((await store.read("history/deezer-ro")).points[0].tracks[0].slice(3), [null, ["Rap/Hip Hop"]]);
  assert.deepEqual(Object.keys((await store.read("catalog/deezer-albums")).albums), ["801", "802", "803"]);

  const ro = await store.read("scopes/ro");
  assert.deepEqual([ro.genres.coverage, ro.genres.taxonomyVersion], [{ charts: 2, categorizedPct: 100 }, "vybe-genres-1"]);
  assert.deepEqual(ro.genres.items.map((item) => item.id).sort(), ["electronic", "hip-hop", "pop"]);
  const preview = ro.charts.find((item) => item.target === "deezer:ro").entries[0];
  assert.deepEqual([preview.category, preview.categoryLabel, preview.categoryBasis], ["hip-hop", "Hip-hop & rap", "label"]);
  assert.deepEqual(ro.leaders.find((item) => item.artistName === "Ana Exemplu").genres, ["Pop", "Hip-hop & rap"]);

  // The next run reuses the stored album genres.
  const second = router(routes);
  await collectCharts({ store, env: {}, fetchImpl: second.fetchImpl, now: () => new Date(T0 + 12 * hour), logger: null,
    targets: ["deezer:ro"], deezerAlbumOptions: { intervalMs: 0 } });
  assert.equal(second.calls.some((url) => url.includes("/album/")), false);
});

test("scope responses explain missing growth history and trim source details", () => {
  const summary = {
    status: "available", scope: "ro", label: "Romania", asOf: iso(T0), leaders: [{ rank: 1, artistName: "Ana Exemplu" }, { rank: 2, artistName: "Mihai Demo" }],
    emerging: [], niche: [], sources: [{ target: "apple:ro", sourceLabel: "Apple Music", regionLabel: "Romania", status: "live", fetchedAt: iso(T0),
      entryCount: 100, baselineAt: null, error: null, endpoint: "https://example.com", historyPoints: 1 }],
  };
  const emerging = scopeResponse(summary, "emerging");
  assert.deepEqual([emerging.status, emerging.reason, emerging.items, emerging.niche], ["insufficient_history", "growth_needs_baseline", [], []]);
  const leaders = scopeResponse(summary, "leaders", 1);
  assert.equal(leaders.status, "available");
  assert.deepEqual(leaders.items, [{ rank: 1, artistName: "Ana Exemplu" }]);
  assert.equal("niche" in leaders, false);
  assert.equal("endpoint" in leaders.sources[0], false);
  assert.equal(scopeResponse(null, "leaders").status, "unavailable");
});

test("memory store keys are validated and concurrent updates are serialized", async () => {
  assert.equal(storeKey("latest", "apple:ro"), "latest/apple-ro");
  assert.equal(storeKey("meta"), "meta");
  assert.throws(() => storeKey("latest", "../../etc"), StoreError);
  const store = createMemoryStore();
  await assert.rejects(store.read("../secrets"), StoreError);
  await Promise.all(Array.from({ length: 8 }, () => store.update("runs", async (current) => {
    await new Promise((resolve) => setImmediate(resolve));
    return { count: (current?.count ?? 0) + 1 };
  })));
  assert.deepEqual(await store.read("runs"), { count: 8 });
});

test("file store writes whole documents, reads missing ones as null and reports corrupt files", async (t) => {
  const directory = await mkdtemp(path.join(os.tmpdir(), "vybe-charts-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const store = createFileStore(directory);
  assert.equal(await store.read("latest/apple-ro"), null);
  await store.write("latest/apple-ro", { target: "apple:ro" });
  assert.deepEqual(JSON.parse(await readFile(path.join(directory, "latest", "apple-ro.json"), "utf8")), { target: "apple:ro" });
  await Promise.all(Array.from({ length: 6 }, () => store.update("runs", async (current) => ({ count: (current?.count ?? 0) + 1 }))));
  assert.deepEqual(await store.read("runs"), { count: 6 });
  await writeFile(path.join(directory, "meta.json"), "{broken", "utf8");
  await assert.rejects(store.read("meta"), StoreError);
  assert.equal(store.describe().durable, true);
});

test("migrations upgrade stored documents once and record what ran", async () => {
  const store = createMemoryStore({
    "latest/apple-ro": { schemaVersion: 0, target: "apple:ro", fetchedAt: iso(T0),
      entries: [{ trackId: "apple:1", chartPosition: 1, artistKey: "ana-exemplu", artistName: "Ana Exemplu", songTitle: "Cantec", source: "apple" }] },
    "history/apple-ro": { points: [{ fetchedAt: iso(T0), tracks: [["apple:1", 1, "ana-exemplu", null]] }, { fetchedAt: "not a date", tracks: [] }] },
    "scopes/ro": { schemaVersion: 0, leaders: [] },
  });
  const meta = await migrateStore(store, new Date(T0));
  assert.equal(meta.schemaVersion, 1);
  assert.deepEqual(meta.applied.map((item) => item.version), [1]);
  const latest = await store.read("latest/apple-ro");
  assert.deepEqual([latest.schemaVersion, latest.entries[0].genres, latest.entries[0].viewCount], [1, [], null]);
  const history = await store.read("history/apple-ro");
  assert.deepEqual([history.points.length, history.points[0].size], [1, 1]);
  assert.equal(await store.read("scopes/ro"), null);
  assert.deepEqual(await migrateStore(store, new Date(T0 + hour)), meta);
});

test("store selection follows the environment", async () => {
  assert.equal((await createStoreFromEnv({ VYBE_CHARTS_STORE: "memory" })).kind, "memory");
  assert.deepEqual((await createStoreFromEnv({ VERCEL: "1" })).describe(), { kind: "file", durable: false, directory: null });
  await assert.rejects(createStoreFromEnv({ VYBE_CHARTS_STORE: "s3" }), StoreError);
  await assert.rejects(createStoreFromEnv({ VYBE_CHARTS_FIREBASE_CREDENTIALS: "{}", VYBE_CHARTS_FIREBASE_DATABASE_URL: "https://demo.firebaseio.com" }), StoreError);
  assert.equal(chartEnvironment({ VYBE_CHARTS_ENVIRONMENT: "Preview" }), "preview");
  assert.equal(chartEnvironment({ VERCEL_ENV: "production" }), "production");
  assert.equal(chartEnvironment({ NODE_ENV: "production" }), "production");
  assert.equal(chartEnvironment({ VYBE_CHARTS_ENVIRONMENT: "../prod" }), "development");
});

test("Firebase store accepts only Realtime Database URLs and service account keys", () => {
  assert.equal(firebaseDatabaseUrl("https://demo-default-rtdb.europe-west1.firebasedatabase.app/"), "https://demo-default-rtdb.europe-west1.firebasedatabase.app");
  assert.equal(firebaseDatabaseUrl("https://demo.firebaseio.com"), "https://demo.firebaseio.com");
  for (const url of ["http://demo.firebaseio.com", "https://demo.firebaseio.com.example.com", "https://demo.firebaseio.com/path", "https://user:pw@demo.firebaseio.com"]) {
    assert.equal(firebaseDatabaseUrl(url), null, url);
  }
  assert.throws(() => createFirebaseStore({ databaseUrl: "https://demo.firebaseio.com", credentials: "{}", environment: "test" }), StoreError);
  assert.throws(() => createFirebaseStore({ databaseUrl: "https://example.com", credentials: "{}", environment: "test" }), StoreError);
  assert.throws(() => createFirebaseStore({ databaseUrl: "https://demo.firebaseio.com", environment: "test",
    credentials: { type: "service_account", client_email: "a@b.c", private_key: "x", token_uri: "https://tokens.example.com" } }), StoreError);
});

test("Firebase store signs one OAuth token, scopes requests to its uid and retries ETag conflicts", async () => {
  const { privateKey } = generateKeyPairSync("rsa", { modulusLength: 2048,
    privateKeyEncoding: { type: "pkcs8", format: "pem" }, publicKeyEncoding: { type: "spki", format: "pem" } });
  const credentials = JSON.stringify({ type: "service_account", client_email: "charts@vybe-test.iam.gserviceaccount.com", private_key: privateKey, private_key_id: "key-1" });
  const documents = new Map();
  const requests = [];
  let version = 0;
  let concurrentWrites = 1;
  async function fetchImpl(url, init) {
    const target = new URL(url);
    requests.push({ target, init });
    if (target.href === "https://oauth2.googleapis.com/token") {
      const form = new URLSearchParams(init.body);
      assert.equal(form.get("grant_type"), "urn:ietf:params:oauth:grant-type:jwt-bearer");
      assert.equal(form.get("assertion").split(".").length, 3);
      return json({ access_token: "access-1", expires_in: 3600 });
    }
    assert.equal(init.headers.Authorization, "Bearer access-1");
    assert.deepEqual(JSON.parse(target.searchParams.get("auth_variable_override")), { uid: "vybe-music-charts-test" });
    if (init.method === "PUT") {
      const match = init.headers["if-match"];
      if (match && concurrentWrites > 0) {
        // Another writer changes the document between this update's read and write.
        concurrentWrites -= 1;
        documents.set(target.pathname, JSON.stringify({ count: 5 }));
        version += 1;
        return new Response(null, { status: 412 });
      }
      if (match && match !== `v${version}`) return new Response(null, { status: 412 });
      documents.set(target.pathname, JSON.parse(init.body));
      version += 1;
      return json(JSON.parse(init.body));
    }
    return json(documents.get(target.pathname) ?? null, 200, { ETag: `v${version}` });
  }

  const store = createFirebaseStore({ databaseUrl: "https://vybe-test-default-rtdb.europe-west1.firebasedatabase.app/", credentials, environment: "test", fetchImpl });
  assert.equal(await store.read("latest/apple-ro"), null);
  await store.write("latest/apple-ro", { target: "apple:ro", entries: [] });
  assert.deepEqual(await store.read("latest/apple-ro"), { target: "apple:ro", entries: [] });
  const put = requests.find(({ init }) => init.method === "PUT");
  assert.equal(put.target.pathname, "/musicCharts/test/latest/apple-ro.json");
  assert.equal(typeof JSON.parse(put.init.body), "string");

  const seen = [];
  const result = await store.update("runs", (current) => {
    seen.push(current);
    return { count: (current?.count ?? 0) + 1 };
  });
  assert.deepEqual(result, { count: 6 });
  assert.deepEqual(seen, [null, { count: 5 }]);
  assert.deepEqual(await store.read("runs"), { count: 6 });
  assert.equal(requests.filter(({ target }) => target.hostname === "oauth2.googleapis.com").length, 1);
  assert.deepEqual(store.describe(), { kind: "firebase", durable: true, path: "musicCharts/test" });
});

test("collection runs store history, keep stale snapshots when a source fails and score the scopes", async () => {
  const APPLE_RO = appleUrl("ro");
  const DEEZER_RO = deezerUrl(1279117071);
  const DEEZER_GLOBAL = deezerUrl(3155776842);
  const longAgo = T0 - 30 * 24 * hour;
  const added = (artist) => (artist === "Maria Draft" ? T0 - 2 * hour : longAgo);
  const globalChart = deezerPlaylist(["Ana Exemplu", ...Array.from({ length: 11 }, (_, index) => `Global Artist ${index + 1}`)]
    .map((artist, index) => ({ id: 500 + index, artist, added: longAgo })));
  const store = createMemoryStore();

  const run1 = router([
    [APPLE_RO, () => json(appleFeed(ROSTER))],
    [DEEZER_RO, () => json(deezerPlaylist(ROSTER.map((artist, index) => ({ id: 100 + index, artist, added: added(artist) }))))],
    [DEEZER_GLOBAL, () => json(globalChart)],
  ]);
  const first = await collectCharts({ store, env: {}, fetchImpl: run1.fetchImpl, now: () => new Date(T0), logger: null,
    targets: ["apple:ro", "deezer:ro", "deezer:global", "youtube:ro"] });
  assert.equal(first.runId, "run-20261210T060000Z");
  assert.deepEqual(first.counts, { ok: 3, stale: 0, failed: 0, notConfigured: 1 });
  assert.deepEqual([...run1.calls].sort(), [APPLE_RO, DEEZER_GLOBAL, DEEZER_RO].sort());
  assert.equal((await store.read("meta")).schemaVersion, 1);
  const ro1 = await store.read("scopes/ro");
  assert.deepEqual([ro1.status, ro1.coverage.availableCharts], ["available", 2]);
  assert.deepEqual([ro1.leaders[0].artistName, ro1.leaders[0].leaderScore, ro1.leaders[0].signals], ["Ana Exemplu", 100, ["multi_source"]]);
  // Growth needs a second collection, so the first run ranks leaders only.
  assert.deepEqual([ro1.emerging, ro1.niche, ro1.breakout], [[], [], []]);

  const order = ["Ana Exemplu", "Radu Proba", "Mihai Demo", "Luna Test", "Ioana Mostra", "Vlad Fictiv", "Sara Model", "Dan Schita",
    "Eva Pilot", "Tudor Ciorna", "Maria Draft"];
  const roChart = deezerPlaylist([...order.map((artist) => ({ id: 100 + ROSTER.indexOf(artist), artist, added: added(artist) })),
    { id: 200, artist: "Nou Venit", added: T0 + 20 * hour }]);
  const run2 = router([
    [APPLE_RO, () => json({ message: "gone" }, 404)],
    [appleUrl("us"), () => json({ message: "blocked" }, 403)],
    [DEEZER_RO, () => json(roChart)],
    [DEEZER_GLOBAL, () => json(globalChart)],
  ]);
  const second = await collectCharts({ store, env: {}, fetchImpl: run2.fetchImpl, now: () => new Date(T0 + 24 * hour), logger: null,
    targets: ["apple:ro", "deezer:ro", "deezer:global", "youtube:ro", "apple:us"] });
  assert.deepEqual(second.counts, { ok: 2, stale: 1, failed: 1, notConfigured: 1 });
  const result = (target) => second.results.find((item) => item.target === target);
  assert.deepEqual([result("apple:ro").status, result("apple:ro").error.code, result("apple:ro").lastSuccessAt], ["stale", "not_found", iso(T0)]);
  assert.deepEqual([result("apple:us").status, result("apple:us").error.code], ["failed", "forbidden"]);
  assert.equal(result("deezer:global").changed, false);
  assert.equal((await store.read("latest/apple-ro")).fetchedAt, iso(T0));
  assert.equal((await store.read("history/deezer-ro")).points.length, 2);
  assert.deepEqual((await store.read("runs")).runs.map((run) => run.runId), [second.runId, first.runId]);

  const ro = await store.read("scopes/ro");
  assert.deepEqual(ro.sources.map((source) => [source.target, source.status]), [["apple:ro", "stale"], ["deezer:ro", "live"], ["youtube:ro", "not_configured"]]);
  const [top] = ro.emerging;
  assert.equal(top.artistName, "Radu Proba");
  assert.equal(top.growthScore, 80);
  near(top.emergingScore, 63.4, 0.1);
  assert.deepEqual(top.signals, ["rank_climb", "multi_source", "local_only"]);
  assert.deepEqual(ro.niche.map((item) => item.artistName), ["Radu Proba", "Nou Venit"]);
  const world = await store.read("scopes/global");
  assert.equal(world.leaders[0].artistName, "Ana Exemplu");
  assert.equal(world.sources.find((source) => source.target === "apple:us").status, "failed");
});

test("YouTube charts are shown but feed no scores unless derived metrics are approved, and the key is never stored", async () => {
  const key = "yt-test-key-0001";
  const items = ROSTER.map((artist, index) => ({ id: `v${index}`, snippet: { title: `${artist} - Cantec ${index + 1} (Official Video)`,
    channelTitle: artist, channelId: `UC${index}`, categoryId: "10" }, statistics: { viewCount: String(1000 * (12 - index)) } }));
  const { fetchImpl, calls } = router([["https://www.googleapis.com/youtube/v3/videos", () => json({ items })]]);
  const store = createMemoryStore();
  const report = await collectCharts({ store, env: { YOUTUBE_API_KEY: key }, fetchImpl, targets: ["youtube:ro"], now: () => new Date(T0), logger: null });
  assert.equal(report.counts.ok, 1);
  assert.deepEqual(report.scoredSources, ["apple", "deezer"]);
  assert.equal(new URL(calls[0]).searchParams.get("key"), key);
  const snapshot = await store.read("latest/youtube-ro");
  assert.deepEqual([snapshot.entries[0].artistName, snapshot.entries[0].songTitle, snapshot.entries[0].viewCount], ["Ana Exemplu", "Cantec 1", 12000]);

  const shown = await store.read("scopes/ro");
  assert.deepEqual([shown.status, shown.leaders, shown.coverage.configuredCharts], ["unavailable", [], 2]);
  assert.equal(shown.sources.find((source) => source.target === "youtube:ro").scored, false);
  const preview = shown.charts.find((item) => item.target === "youtube:ro");
  assert.deepEqual([preview.scored, preview.entries[0].viewCount, preview.entries[0].growthScore, preview.entries[0].viewGrowthPct], [false, 12000, null, null]);

  const stored = await Promise.all(["meta", "runs", "latest/youtube-ro", "history/youtube-ro", "scopes/ro", "scopes/global"].map((name) => store.read(name)));
  assert.equal(JSON.stringify(stored).includes(key), false);
  assert.equal(JSON.stringify(report).includes(key), false);

  const approved = await collectCharts({ store, env: { YOUTUBE_API_KEY: key, VYBE_YOUTUBE_DERIVED_METRICS: "approved" }, fetchImpl,
    targets: ["youtube:ro"], now: () => new Date(T0 + 12 * hour), logger: null });
  assert.deepEqual(approved.scoredSources, ["apple", "deezer", "youtube"]);
  const scored = await store.read("scopes/ro");
  assert.equal(scored.status, "available");
  assert.deepEqual([scored.leaders[0].artistName, scored.leaders[0].metrics.youtubeViews], ["Ana Exemplu", 12000]);
  assert.equal(scored.sources.find((source) => source.target === "youtube:ro").baselineAt, iso(T0));
});

test("YouTube data past the 30-day retention period is deleted and ignored", async () => {
  const youtube = (region, time, views) => chart("youtube", region, [["Vlad Fictiv", { viewCount: views }]], time);
  const days = (count) => count * 24 * hour;
  let history = appendHistory(null, youtube("ro", T0 - days(45), 100));
  history = appendHistory(history, youtube("ro", T0 - days(10), 200), 120, 30);
  assert.deepEqual(history.points.map((point) => point.fetchedAt), [iso(T0 - days(10))]);

  const store = createMemoryStore({
    "latest/youtube-ro": youtube("ro", T0 - days(31), 300),
    "history/youtube-ro": appendHistory(appendHistory(null, youtube("ro", T0 - days(45), 100)), youtube("ro", T0 - days(31), 300)),
    "latest/youtube-us": youtube("us", T0 - days(2), 500),
  });
  const { fetchImpl } = router([[deezerUrl(3155776842),
    () => json(deezerPlaylist(ROSTER.map((artist, index) => ({ id: 500 + index, artist, added: T0 - days(20) }))))]]);
  await collectCharts({ store, env: {}, fetchImpl, targets: ["deezer:global"], now: () => new Date(T0), logger: null });
  assert.equal(await store.read("latest/youtube-ro"), null);
  assert.deepEqual((await store.read("history/youtube-ro")).points, []);
  assert.equal((await store.read("latest/youtube-us")).fetchedAt, iso(T0 - days(2)));
  const world = await store.read("scopes/global");
  assert.equal(world.charts.find((item) => item.target === "youtube:us").scored, false);
  assert.equal(world.leaders.some((item) => item.artistName === "Vlad Fictiv" && item.sources.includes("youtube")), false);
});

test("genre history has one point per collection run and carries a missing chart forward for up to 36 hours", () => {
  const apple = (names, at) => chart("apple", "ro", names.map((name) => [name, { genres: ["Pop"] }]), at);
  const deezer = (names, at) => chart("deezer", "ro", names.map((name) => [name, { genres: ["Rock"] }]), at);
  // Run 1 fetches both charts a few minutes apart; run 2, an hour later, misses Deezer; run 3 comes 40 hours after run 1.
  let appleHistory = appendHistory(null, apple(["Ana Exemplu"], T0));
  appleHistory = appendHistory(appleHistory, apple(["Ana Exemplu"], T0 + hour));
  appleHistory = appendHistory(appleHistory, apple(["Ana Exemplu"], T0 + 40 * hour));
  const deezerHistory = appendHistory(null, deezer(["Vlad Fictiv"], T0 + 5 * 60_000));
  const { items, latestDate, baselineDate, coverage } = genreTrends("ro", {
    "apple:ro": { snapshot: apple(["Ana Exemplu"], T0 + 40 * hour), history: appleHistory },
    "deezer:ro": { snapshot: deezer(["Vlad Fictiv"], T0 + 5 * 60_000), history: deezerHistory },
  });
  const pop = items.find((item) => item.id === "pop");
  assert.deepEqual(pop.history.map((point) => [point.date, point.value]),
    [[iso(T0 + 5 * 60_000), 50], [iso(T0 + hour), 50], [iso(T0 + 40 * hour), 100]]);
  assert.deepEqual([latestDate, baselineDate, coverage.charts], [iso(T0 + 40 * hour), iso(T0 + hour), 1]);
  assert.equal(pop.shareChange, 50);
});
