import assert from "node:assert/strict";
import test from "node:test";
import { fetchTarget } from "../src/lib/music-charts/adapters/index.js";
import { collectCharts } from "../src/lib/music-charts/collector.js";
import { createMemoryStore } from "../src/lib/music-charts/store.js";

// Calls the real Apple Music RSS feed, Deezer API and, with YOUTUBE_API_KEY, the YouTube Data API.
// Skipped unless VYBE_LIVE_CHART_TESTS=1. Results go to an in-memory store, so local chart data is not changed.
//   PowerShell: $env:VYBE_LIVE_CHART_TESTS = "1"; node --test test/music-charts-live.test.js
//   bash:       VYBE_LIVE_CHART_TESTS=1 node --test test/music-charts-live.test.js
const enabled = process.env.VYBE_LIVE_CHART_TESTS === "1";
const youtubeKey = process.env.YOUTUBE_API_KEY?.trim() || undefined;
const skip = enabled ? false : "set VYBE_LIVE_CHART_TESTS=1 to call the live chart APIs";

function assertChart(snapshot, source) {
  assert.ok(snapshot.entryCount >= 10, `${snapshot.target} returned ${snapshot.entryCount} entries`);
  assert.equal(snapshot.provenance.kind, "observed");
  snapshot.entries.forEach((entry, index) => {
    assert.equal(entry.source, source);
    assert.equal(entry.chartPosition, index + 1);
    assert.ok(entry.artistName && entry.songTitle && entry.artistKey, `entry ${index + 1} of ${snapshot.target} is incomplete`);
    assert.ok(entry.trackId.startsWith(`${source}:`));
  });
}

for (const target of ["apple:ro", "apple:us", "deezer:ro", "deezer:global"]) {
  test(`live ${target} chart is normalized`, { skip, timeout: 30_000 }, async () => {
    assertChart(await fetchTarget(target, { env: {} }), target.split(":")[0]);
  });
}

test("live youtube:ro chart is normalized", {
  skip: enabled && youtubeKey ? false : "set VYBE_LIVE_CHART_TESTS=1 and YOUTUBE_API_KEY", timeout: 30_000,
}, async () => {
  const snapshot = await fetchTarget("youtube:ro", { env: { YOUTUBE_API_KEY: youtubeKey } });
  assertChart(snapshot, "youtube");
  assert.ok(snapshot.entries.every((entry) => entry.viewCount === null || Number.isSafeInteger(entry.viewCount)));
  assert.equal(snapshot.endpoint.includes(youtubeKey), false);
});

test("live collection run stores snapshots and scores the Romania and global scopes", { skip, timeout: 90_000 }, async () => {
  const store = createMemoryStore();
  const report = await collectCharts({
    store, env: { YOUTUBE_API_KEY: youtubeKey }, targets: ["apple:ro", "deezer:ro", "deezer:global", "apple:us", "youtube:ro"],
    trigger: "live-test", logger: null, deezerAlbumOptions: { limit: 40 },
  });
  assert.ok(report.counts.ok >= 4, JSON.stringify(report.counts));
  // Deezer tracks get their genres from album lookups, kept in the album document.
  assert.ok(report.deezerAlbumGenres.lookedUp > 0, JSON.stringify(report.deezerAlbumGenres));
  assert.ok(Object.keys((await store.read("catalog/deezer-albums")).albums).length > 0);
  const ro = await store.read("scopes/ro");
  assert.equal(ro.status, "available");
  assert.ok(ro.leaders.length >= 10);
  assert.ok(ro.leaders.every((item) => item.leaderScore > 0 && item.leaderScore <= 100));
  // Genre shares are VYBE categories that add up to 100% of the categorized chart weight.
  assert.equal(ro.genres.taxonomyVersion, "vybe-genres-1");
  assert.ok(ro.genres.coverage.charts >= 1 && ro.genres.items.length >= 3, JSON.stringify(ro.genres.coverage));
  assert.ok(Math.abs(ro.genres.items.reduce((sum, item) => sum + item.share, 0) - 100) < 0.5);
  const world = await store.read("scopes/global");
  assert.equal(world.status, "available");
  assert.ok(world.leaders.length >= 10);
});
