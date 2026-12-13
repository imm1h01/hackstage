// Live chart collection settings. Every value here is documented in vybe-intelligence/DATA_COLLECTION.md.

export const SCHEMA_VERSION = 1;
export const SCORING_VERSION = "vybe-chart-scores-3";

export const SOURCES = Object.freeze({
  apple: Object.freeze({
    id: "apple",
    label: "Apple Music",
    chart: "Top Songs (most played)",
    requiresKey: false,
    retentionDays: null,
    terms: "Apple Marketing Tools RSS feed. Free public JSON, no key. Positions only, no play counts.",
  }),
  deezer: Object.freeze({
    id: "deezer",
    label: "Deezer",
    chart: "Deezer Charts playlist",
    requiresKey: false,
    retentionDays: null,
    terms: "Deezer public API, no key. Official playlists published by the Deezer Charts account.",
  }),
  youtube: Object.freeze({
    id: "youtube",
    label: "YouTube",
    chart: "Most popular music videos",
    requiresKey: true,
    // YouTube API Services Developer Policies III.E.4: statistics fetched with an API key may be stored for at most
    // 30 days, and API data may not be used to create derived metrics unless the project is approved under III.L.
    retentionDays: 30,
    terms: "YouTube Data API v3 videos.list chart=mostPopular, videoCategoryId=10. Needs YOUTUBE_API_KEY. One quota unit per region and run.",
  }),
});

// Deezer playlist IDs belong to the official "Deezer Charts" account (user 637006841).
// Apple storefronts and YouTube region codes are ISO 3166-1 alpha-2 codes.
export const REGIONS = Object.freeze({
  global: Object.freeze({ id: "global", label: "Worldwide", country: null, apple: null, deezer: 3155776842, youtube: null }),
  ro: Object.freeze({ id: "ro", label: "Romania", country: "RO", apple: "ro", deezer: 1279117071, youtube: "RO" }),
  us: Object.freeze({ id: "us", label: "United States", country: "US", apple: "us", deezer: 1313621735, youtube: "US" }),
  gb: Object.freeze({ id: "gb", label: "United Kingdom", country: "GB", apple: "gb", deezer: 1111142221, youtube: "GB" }),
  de: Object.freeze({ id: "de", label: "Germany", country: "DE", apple: "de", deezer: 1111143121, youtube: "DE" }),
  fr: Object.freeze({ id: "fr", label: "France", country: "FR", apple: "fr", deezer: 1109890291, youtube: "FR" }),
});

// A scope groups the charts that one ranking combines. "global" has no worldwide Apple or YouTube chart,
// so it combines Deezer Top Worldwide with the Apple and YouTube charts of four large markets.
export const SCOPES = Object.freeze({
  global: Object.freeze({ id: "global", label: "Global mix", local: false,
    targets: ["deezer:global", "apple:us", "apple:gb", "apple:de", "apple:fr", "youtube:us", "youtube:gb", "youtube:de", "youtube:fr"] }),
  ro: Object.freeze({ id: "ro", label: "Romania", local: true, targets: ["apple:ro", "deezer:ro", "youtube:ro"] }),
  us: Object.freeze({ id: "us", label: "United States", local: true, targets: ["apple:us", "deezer:us", "youtube:us"] }),
  gb: Object.freeze({ id: "gb", label: "United Kingdom", local: true, targets: ["apple:gb", "deezer:gb", "youtube:gb"] }),
  de: Object.freeze({ id: "de", label: "Germany", local: true, targets: ["apple:de", "deezer:de", "youtube:de"] }),
  fr: Object.freeze({ id: "fr", label: "France", local: true, targets: ["apple:fr", "deezer:fr", "youtube:fr"] }),
});

export const COLLECTION = Object.freeze({
  appleLimit: 100,
  deezerLimit: 100,
  youtubeLimit: 50,
  timeoutMs: 8000,
  attempts: 3,
  backoffMs: 400,
  maxRetryAfterMs: 5000,
  concurrency: 4,
  minimumEntries: 10,
  historyPoints: 120,
  runLog: 40,
  duplicateWindowMinutes: 30,
  liveCacheSeconds: 600,
  // Deezer album genre lookups: at most 200 per run within 25 s, 8 per second, kept 90 days after a chart last lists the album.
  deezerAlbumLookups: 200,
  deezerAlbumBudgetMs: 25_000,
  deezerAlbumIntervalMs: 125,
  albumCacheDays: 90,
  albumRecheckDays: 30,
});

export const SCORING = Object.freeze({
  version: SCORING_VERSION,
  breakoutWeights: Object.freeze({ leader: 0.6, growth: 0.4 }),
  establishedDiscount: 0.5,
  baselineTargetHours: 24,
  // Charts change within the hour, so a collection one hour after another already measures movement.
  baselineMinHours: 1,
  baselineMaxHours: 72,
  signals: Object.freeze({ rankClimbPositions: 10, growthScore: 50, viewSurgePct: 25 }),
});

export const sourceIds = Object.keys(SOURCES);
export const regionIds = Object.keys(REGIONS);
export const scopeIds = Object.keys(SCOPES);

export function targetKey(source, region) {
  return `${source}:${region}`;
}

export function parseTarget(key) {
  const [source, region] = typeof key === "string" ? key.split(":") : [];
  return sourceRegion(source, region) ? { source, region, key: targetKey(source, region) } : null;
}

// Region code a source uses for this VYBE region, or null when the source has no chart there.
export function sourceRegion(source, region) {
  const entry = REGIONS[region];
  if (!entry || !SOURCES[source]) return null;
  return entry[source] ?? null;
}

export function supportedTargets(regions = regionIds) {
  return regions.flatMap((region) => sourceIds.filter((source) => sourceRegion(source, region) !== null)
    .map((source) => targetKey(source, region)));
}

export function configuredRegions(value) {
  if (typeof value !== "string" || !value.trim()) return regionIds;
  const chosen = [...new Set(value.split(",").map((item) => item.trim().toLowerCase()).filter((item) => REGIONS[item]))];
  return chosen.length ? chosen : regionIds;
}

/**
 * Sources whose data feeds the scores. YouTube charts are displayed as published unless the operator confirms with
 * VYBE_YOUTUBE_DERIVED_METRICS=approved that the Google Cloud project may create derived metrics (YouTube API policy III.L).
 */
export function scoredSources(env = {}) {
  const approved = env.VYBE_YOUTUBE_DERIVED_METRICS?.trim().toLowerCase() === "approved";
  return sourceIds.filter((id) => id !== "youtube" || approved);
}

export function chartScope(value, fallback = "global") {
  return typeof value === "string" && Object.hasOwn(SCOPES, value) ? value : fallback;
}

export function chartSource(value) {
  return typeof value === "string" && Object.hasOwn(SOURCES, value) ? value : null;
}
