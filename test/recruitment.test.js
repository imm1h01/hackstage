import assert from "node:assert/strict";
import test from "node:test";
import { rankCandidates, readPipeline, toggleComparison, updatePipeline } from "../src/lib/recruitment.js";

const artists = [
  { id: "vybe-076", name: "Juno Flintlight", genre: "Electronic", country: "JP", breakout_score: 59, metrics: { momentum: 56 } },
  { id: "artist_001", name: "NOVA", genre: "Alternative Pop", country: "Romania", breakout_score: 87, metrics: { momentum: 92, saturation_risk: 13 } },
  { id: "vybe-001", name: "Another Artist", genre: "Electronic", country: "CA", breakout_score: 32, metrics: { momentum: 15 } },
];

test("Recruitment sorts by actual scores and searches identity, genre and country", () => {
  const select = (query, sort) => rankCandidates(artists, new Map(), { query, sort, filter: "all" }).map(({ id }) => id);
  assert.deepEqual(select("  electroNIC ", "0"), ["vybe-076", "vybe-001"]);
  assert.deepEqual(select("romania", "1"), ["artist_001"]);
  assert.deepEqual(select("flintlight", "1"), ["vybe-076"]);
  assert.deepEqual(select("", "4"), ["artist_001", "vybe-001", "vybe-076"]);
});

test("Recruitment preserves shortlist notes and stage across reads and recovers valid entries from mixed storage", () => {
  const initial = updatePipeline("[]", "vybe-076", {});
  const stored = updatePipeline(initial, "vybe-076", { note: "Send demo feedback", stage: "Contacted" });
  const pipeline = readPipeline(stored.slice(0, -1) + ',123,["bad",{"stage":"Other"}]]');
  assert.deepEqual(pipeline.get("vybe-076"), { stage: "Contacted", note: "Send demo feedback" });
  assert.deepEqual(rankCandidates(artists, pipeline, { query: "", sort: "0", filter: "Contacted" }).map(({ id }) => id), ["vybe-076"]);
  assert.equal(readPipeline(updatePipeline(stored, "vybe-076", null)).size, 0);
  assert.equal(readPipeline("{broken").size, 0);
});

test("Recruitment compares up to three distinct candidates and can remove a comparison", () => {
  const selection = artists.reduce((selected, { id }) => toggleComparison(selected, id), []);
  assert.equal(selection.length, 3);
  assert.deepEqual(toggleComparison(selection, "fourth"), selection);
  assert.deepEqual(toggleComparison(selection, selection[1]), [selection[0], selection[2]]);
});
