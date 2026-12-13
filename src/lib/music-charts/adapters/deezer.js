import { COLLECTION, SOURCES, sourceRegion } from "../config.js";
import { SourceError, fetchJson } from "../http.js";
import { artistKey, cleanText, count, httpsUrl, isoTime } from "../normalize.js";

export const DEEZER_API = "https://api.deezer.com";
export const DEEZER_CHARTS_USER = 637006841;

// The /chart/0 endpoint follows the requester's country, so the official chart playlists are used instead.
export function deezerUrl(playlistId) {
  return `${DEEZER_API}/playlist/${playlistId}`;
}

function deezerError(body) {
  const error = body?.error;
  if (!error) return null;
  const code = Number(error.code);
  // 4: quota exceeded, 700: service busy. https://developers.deezer.com/api/errors
  const retryable = code === 4 || code === 700;
  return new SourceError(code === 4 ? "rate_limited" : code === 800 ? "not_found" : "upstream_error",
    `Deezer error ${Number.isFinite(code) ? code : "unknown"}: ${cleanText(error.message, 120) ?? "no message"}.`, { retryable });
}

/** Normalize a Deezer Charts playlist response. */
export function parseDeezerPlaylist(body, region) {
  const failure = deezerError(body);
  if (failure) throw failure;
  const tracks = body?.tracks?.data;
  if (!Array.isArray(tracks)) throw new SourceError("invalid_payload", "The Deezer playlist has no track list.");
  if (body.creator?.id !== undefined && Number(body.creator.id) !== DEEZER_CHARTS_USER) {
    throw new SourceError("unexpected_owner", "The configured Deezer playlist is not published by Deezer Charts.");
  }
  const country = region === "global" ? null : region.toUpperCase();
  const entries = [];
  let updated = null;
  for (const track of tracks) {
    const artistName = cleanText(track?.artist?.name);
    const songTitle = cleanText(track?.title);
    if (!artistName || !songTitle || !Number.isSafeInteger(track?.id)) continue;
    const added = Number.isSafeInteger(track.time_add) ? track.time_add * 1000 : null;
    if (added && (!updated || added > updated)) updated = added;
    entries.push({
      source: "deezer",
      country,
      chartPosition: entries.length + 1,
      artistName,
      artistCredit: artistName,
      artistKey: artistKey(artistName),
      songTitle,
      trackId: `deezer:${track.id}`,
      sourceArtistId: Number.isSafeInteger(track.artist?.id) ? `deezer:${track.artist.id}` : null,
      // Deezer files genres under the album. The collector looks them up and caches them per album.
      sourceAlbumId: Number.isSafeInteger(track.album?.id) ? `deezer:${track.album.id}` : null,
      isrc: typeof track.isrc === "string" && /^[A-Z0-9]{12}$/.test(track.isrc) ? track.isrc : null,
      genres: [],
      releaseDate: null,
      playCount: null,
      viewCount: null,
      // Deezer's own track popularity score. It is not a stream count.
      popularity: count(track.rank),
      chartEntryAt: added ? isoTime(added) : null,
      publishedAt: null,
      url: httpsUrl(track.link),
      artworkUrl: httpsUrl(track.album?.cover_medium),
    });
  }
  return { entries, sourceUpdatedAt: updated ? isoTime(updated) : null, chartTitle: cleanText(body.title) };
}

export async function fetchDeezerChart(region, options = {}) {
  const playlist = sourceRegion("deezer", region);
  if (!playlist) throw new SourceError("unsupported_region", `Deezer has no chart configured for ${region}.`);
  const endpoint = deezerUrl(playlist);
  let result;
  for (let round = 0; round < 2; round += 1) {
    const { body, attempts } = await fetchJson(endpoint, options);
    try {
      result = { ...parseDeezerPlaylist(body, region), attempts };
      break;
    } catch (error) {
      // Deezer reports quota errors with HTTP 200, so they bypass the HTTP retry loop once.
      if (!(error instanceof SourceError) || !error.retryable || round === 1) throw error;
      await new Promise((resolve) => setTimeout(resolve, (options.backoffMs ?? COLLECTION.backoffMs) * 4));
    }
  }
  const limit = options.limit ?? COLLECTION.deezerLimit;
  return { ...result, entries: result.entries.slice(0, limit), endpoint, chart: SOURCES.deezer.chart };
}

// Deezer genre IDs from https://api.deezer.com/genre. Names are localized by the caller's country ("Dans", "Clasică"),
// so the English names are stored and IDs missing here keep the name Deezer sent.
export const DEEZER_GENRES = new Map([
  [132, "Pop"], [116, "Rap/Hip Hop"], [152, "Rock"], [113, "Dance"], [165, "R&B"], [85, "Alternative"], [106, "Electro"],
  [466, "Folk"], [144, "Reggae"], [129, "Jazz"], [98, "Classical"], [173, "Films/Games"], [464, "Metal"], [169, "Soul & Funk"],
  [153, "Blues"], [95, "Kids"], [197, "Latin Music"], [2, "African Music"], [16, "Asian Music"], [75, "Brazilian Music"],
  [81, "Indian Music"],
]);

export function deezerAlbumUrl(albumId) {
  return `${DEEZER_API}/album/${albumId}`;
}

/** Genre labels of a Deezer album, primary genre first. An album without genres returns an empty list. */
export function parseDeezerAlbumGenres(body) {
  const failure = deezerError(body);
  if (failure) throw failure;
  if (!body || typeof body !== "object" || !Number.isSafeInteger(body.id)) {
    throw new SourceError("invalid_payload", "The Deezer album response has no album.");
  }
  const listed = Array.isArray(body.genres?.data) ? body.genres.data : [];
  const items = [...listed].sort((first, second) => Number(second?.id === body.genre_id) - Number(first?.id === body.genre_id));
  const labels = [];
  for (const genre of items) {
    const label = DEEZER_GENRES.get(genre?.id) ?? cleanText(genre?.name, 60);
    if (label && !labels.includes(label)) labels.push(label);
  }
  if (!labels.length && DEEZER_GENRES.has(body.genre_id)) labels.push(DEEZER_GENRES.get(body.genre_id));
  return labels;
}

export async function fetchDeezerAlbumGenres(albumId, options = {}) {
  if (!Number.isSafeInteger(albumId) || albumId <= 0) throw new SourceError("invalid_request", "Deezer album IDs are positive integers.");
  for (let round = 0; ; round += 1) {
    const { body } = await fetchJson(deezerAlbumUrl(albumId), { ...options, attempts: options.attempts ?? 2 });
    try {
      return parseDeezerAlbumGenres(body);
    } catch (error) {
      if (!(error instanceof SourceError) || !error.retryable || round === 1) throw error;
      await new Promise((resolve) => setTimeout(resolve, (options.backoffMs ?? COLLECTION.backoffMs) * 4));
    }
  }
}
