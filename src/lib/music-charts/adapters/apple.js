import { COLLECTION, SOURCES, sourceRegion } from "../config.js";
import { SourceError, fetchJson } from "../http.js";
import {
  appleGenreLabels, applePrimaryArtist, artistKey, cleanText, httpsUrl, isoDate,
} from "../normalize.js";

// rss.applemarketingtools.com now answers 301 to this host.
export const APPLE_BASE = "https://rss.marketingtools.apple.com/api/v2";

export function appleUrl(storefront, limit = COLLECTION.appleLimit) {
  return `${APPLE_BASE}/${storefront}/music/most-played/${limit}/songs.json`;
}

/** Normalize an Apple Marketing Tools "most played songs" feed. */
export function parseAppleFeed(body, region) {
  const results = body?.feed?.results;
  if (!Array.isArray(results)) throw new SourceError("invalid_payload", "The Apple feed has no results list.");
  const country = sourceRegion("apple", region)?.toUpperCase() ?? null;
  const entries = [];
  for (const item of results) {
    const credit = cleanText(item?.artistName);
    const songTitle = cleanText(item?.name);
    if (!credit || !songTitle || typeof item?.id !== "string") continue;
    const artistName = applePrimaryArtist(credit, item.artistUrl) ?? credit;
    entries.push({
      source: "apple",
      country,
      chartPosition: entries.length + 1,
      artistName,
      artistCredit: credit,
      artistKey: artistKey(artistName),
      songTitle,
      trackId: `apple:${item.id}`,
      sourceArtistId: typeof item.artistId === "string" ? `apple:${item.artistId}` : null,
      isrc: null,
      genres: appleGenreLabels(item.genres),
      releaseDate: isoDate(item.releaseDate),
      playCount: null,
      viewCount: null,
      popularity: null,
      chartEntryAt: null,
      publishedAt: null,
      url: httpsUrl(item.url),
      artworkUrl: httpsUrl(item.artworkUrl100),
    });
  }
  return { entries, sourceUpdatedAt: null, chartTitle: cleanText(body.feed.title) };
}

export async function fetchAppleChart(region, options = {}) {
  const storefront = sourceRegion("apple", region);
  if (!storefront) throw new SourceError("unsupported_region", `Apple has no chart configured for ${region}.`);
  const endpoint = appleUrl(storefront, options.limit ?? COLLECTION.appleLimit);
  const { body, attempts } = await fetchJson(endpoint, options);
  return { ...parseAppleFeed(body, region), endpoint, attempts, chart: SOURCES.apple.chart };
}
