import { marketName } from "./market-preference.js";

export const recruitmentStages = ["To review", "Contacted", "In discussion", "Offer sent", "Signed", "Passed"];
export const recruitmentSignals = [
  ["ListenBrainz listeners", (artist) => artist.listeners],
  ["Verified releases", (artist) => artist.verifiedReleases],
  ["Change in daily Wikipedia views", (artist) => artist.pageviewGrowth, true],
];

export function readPipeline(raw) {
  try {
    const records = JSON.parse(raw);
    if (!Array.isArray(records)) return new Map();
    return new Map(records.filter((row) => Array.isArray(row) && typeof row[0] === "string"
      && recruitmentStages.includes(row[1]?.stage) && typeof row[1].note === "string" && row[1].note.length <= 1000));
  } catch {
    return new Map();
  }
}

export function updatePipeline(raw, id, change) {
  const saved = readPipeline(raw);
  if (change) saved.set(id, { stage: recruitmentStages[0], note: "", ...saved.get(id), ...change });
  else saved.delete(id);
  return JSON.stringify([...saved]);
}

export function toggleComparison(selected, id) {
  if (selected.includes(id)) return selected.filter((item) => item !== id);
  return selected.length < 3 ? [...selected, id] : selected;
}

export function rankCandidates(artists, pipeline, { query, sort, filter }) {
  const search = query.trim().toLowerCase();
  const [, score] = recruitmentSignals[Number(sort)] ?? recruitmentSignals[0];
  const priority = (artist) => Number.isFinite(score(artist)) ? -score(artist) : Infinity;
  return artists.filter(({ id, name, genre, country }) => {
    const entry = pipeline.get(id);
    const matchesStage = filter === "all" || (filter === "shortlist" ? !!entry : entry?.stage === filter);
    return matchesStage && [name, genre, country, marketName(country)].some((value) => value?.toLowerCase().includes(search));
  }).sort((a, b) => priority(a) - priority(b) || a.name.localeCompare(b.name));
}
