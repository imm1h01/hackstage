import { COLLECTION, SOURCES, parseTarget } from "../config.js";
import { SourceError } from "../http.js";
import { buildSnapshot } from "../snapshot.js";
import { fetchAppleChart } from "./apple.js";
import { fetchDeezerChart } from "./deezer.js";
import { fetchYouTubeChart } from "./youtube.js";

export const adapters = Object.freeze({
  apple: fetchAppleChart,
  deezer: fetchDeezerChart,
  youtube: fetchYouTubeChart,
});

/**
 * Fetch one source/region chart and return a validated snapshot.
 * Throws SourceError when the source fails or returns too few usable entries.
 */
export async function fetchTarget(key, { env = process.env, fetchImpl, signal, known, now = () => new Date(), runId, limit } = {}) {
  const target = parseTarget(key);
  if (!target) throw new SourceError("unsupported_target", `Unknown chart target ${key}.`);
  const options = { fetchImpl, signal, limit };
  if (target.source === "youtube") Object.assign(options, { apiKey: env.YOUTUBE_API_KEY?.trim(), known });
  const raw = await adapters[target.source](target.region, options);
  if (raw.entries.length < Math.min(COLLECTION.minimumEntries, limit ?? Infinity)) {
    throw new SourceError("insufficient_entries", `${SOURCES[target.source].label} returned ${raw.entries.length} usable entries.`);
  }
  return buildSnapshot({ ...target, raw, fetchedAt: now().toISOString(), runId });
}
