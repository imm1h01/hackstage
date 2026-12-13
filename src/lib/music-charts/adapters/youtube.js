import { COLLECTION, SOURCES, sourceRegion } from "../config.js";
import { SourceError, fetchJson } from "../http.js";
import { artistKey, cleanText, count, httpsUrl, isoTime, youtubeArtist } from "../normalize.js";

export const YOUTUBE_API = "https://www.googleapis.com/youtube/v3/videos";
const MUSIC_CATEGORY = "10";

/** The request URL without the key. Keys never appear in stored endpoints or responses. */
export function youtubeUrl(regionCode, limit = COLLECTION.youtubeLimit, key) {
  const url = new URL(YOUTUBE_API);
  url.search = new URLSearchParams({
    part: "snippet,statistics", chart: "mostPopular", videoCategoryId: MUSIC_CATEGORY,
    regionCode, maxResults: String(Math.min(50, limit)),
  }).toString();
  if (key) url.searchParams.set("key", key);
  return url.href;
}

const reasons = new Map([
  ["quotaExceeded", ["quota_exceeded", false]],
  ["dailyLimitExceeded", ["quota_exceeded", false]],
  ["rateLimitExceeded", ["rate_limited", true]],
  ["userRateLimitExceeded", ["rate_limited", true]],
  ["keyInvalid", ["invalid_api_key", false]],
  ["keyExpired", ["invalid_api_key", false]],
  ["accessNotConfigured", ["api_not_enabled", false]],
  ["videoChartNotFound", ["chart_unavailable", false]],
  ["forbidden", ["forbidden", false]],
]);

export function youtubeFailure(error) {
  if (!(error instanceof SourceError)) return error;
  const reason = error.body?.error?.errors?.[0]?.reason;
  const known = reasons.get(reason);
  if (!known) return error;
  const [code, retryable] = known;
  const failure = new SourceError(code, `YouTube Data API: ${reason}.`, { status: error.status, retryable });
  failure.attempts = error.attempts;
  return failure;
}

/** Normalize a videos.list?chart=mostPopular response. */
export function parseYouTubeVideos(body, region, known = new Set()) {
  if (!Array.isArray(body?.items)) throw new SourceError("invalid_payload", "The YouTube response has no items list.");
  const country = sourceRegion("youtube", region);
  const entries = [];
  for (const item of body.items) {
    const snippet = item?.snippet;
    if (typeof item?.id !== "string" || !snippet) continue;
    if (snippet.categoryId !== undefined && String(snippet.categoryId) !== MUSIC_CATEGORY) continue;
    const parsed = youtubeArtist(snippet.title, snippet.channelTitle, known);
    if (!parsed.artistName || !parsed.songTitle) continue;
    entries.push({
      source: "youtube",
      country,
      chartPosition: entries.length + 1,
      artistName: parsed.artistName,
      artistCredit: parsed.artistCredit,
      artistKey: artistKey(parsed.artistName),
      artistConfidence: parsed.confidence,
      songTitle: parsed.songTitle,
      videoTitle: cleanText(snippet.title),
      channelTitle: cleanText(snippet.channelTitle),
      trackId: `youtube:${item.id}`,
      sourceArtistId: typeof snippet.channelId === "string" ? `youtube:${snippet.channelId}` : null,
      isrc: null,
      genres: [],
      releaseDate: null,
      playCount: null,
      viewCount: count(item.statistics?.viewCount),
      likeCount: count(item.statistics?.likeCount),
      commentCount: count(item.statistics?.commentCount),
      popularity: null,
      chartEntryAt: null,
      publishedAt: isoTime(snippet.publishedAt),
      url: `https://www.youtube.com/watch?v=${encodeURIComponent(item.id)}`,
      artworkUrl: httpsUrl(snippet.thumbnails?.medium?.url ?? snippet.thumbnails?.default?.url),
    });
  }
  return { entries, sourceUpdatedAt: null, chartTitle: SOURCES.youtube.chart };
}

export async function fetchYouTubeChart(region, { apiKey, known, limit = COLLECTION.youtubeLimit, ...options } = {}) {
  const regionCode = sourceRegion("youtube", region);
  if (!regionCode) throw new SourceError("unsupported_region", `YouTube has no chart configured for ${region}.`);
  if (!apiKey) throw new SourceError("not_configured", "Set YOUTUBE_API_KEY to collect YouTube charts.");
  let response;
  try {
    response = await fetchJson(youtubeUrl(regionCode, limit, apiKey), options);
  } catch (error) {
    throw youtubeFailure(error);
  }
  return {
    ...parseYouTubeVideos(response.body, region, known), endpoint: youtubeUrl(regionCode, limit),
    attempts: response.attempts, chart: SOURCES.youtube.chart,
  };
}
