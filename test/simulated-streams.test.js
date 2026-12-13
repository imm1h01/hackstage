import assert from "node:assert/strict";
import test from "node:test";
import { simulateStreams } from "../src/lib/simulated-streams.js";

test("simulated streams are deterministic, a year long and followed by a bounded projection", () => {
  const first = simulateStreams("musicbrainz:abc", { followers: 1200, end: "2026-12-13", horizon: 14 });
  const again = simulateStreams("musicbrainz:abc", { followers: 1200, end: "2026-12-13", horizon: 14 });
  assert.deepEqual(first, again);
  assert.equal(first.history.length, 365);
  assert.deepEqual([first.history[0].date, first.history.at(-1).date], ["2025-12-14", "2026-12-13"]);
  assert.equal(first.predictions.length, 14);
  assert.equal(first.predictions[0].date, "2026-12-14");
  for (const point of first.predictions) assert.ok(point.lowerBound <= point.predicted && point.predicted <= point.upperBound);
  assert.notDeepEqual(simulateStreams("musicbrainz:other", { followers: 1200, end: "2026-12-13" }).history, first.history);
});
