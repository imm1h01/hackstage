// Canonical artist identity and genre labels shared by every source adapter.

const marks = /\p{M}/gu;

export function cleanText(value, max = 300) {
  if (typeof value !== "string") return null;
  const text = value.replace(/\s+/g, " ").trim();
  return text ? text.slice(0, max) : null;
}

// Lowercase, accent-free and punctuation-free form used to match the same artist across sources.
export function foldName(value) {
  if (typeof value !== "string") return "";
  return value.normalize("NFKD").replace(marks, "").toLowerCase()
    .replace(/[’'`´]/g, "")
    .replace(/&/g, " and ")
    .replace(/\$/g, "s")
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim()
    .replace(/\s+/g, " ");
}

export function artistKey(name) {
  return foldName(name).replace(/ /g, "-").slice(0, 120);
}

// Apple builds artist URL slugs this way: accents and apostrophes dropped, other symbols become dashes.
export function slugify(value) {
  if (typeof value !== "string") return "";
  return value.normalize("NFKD").replace(marks, "").toLowerCase()
    .replace(/[’'`´]/g, "")
    .replace(/[^\p{L}\p{N}]+/gu, "-")
    .replace(/^-+|-+$/g, "");
}

const creditSeparators = /\s*,\s*|\s+&\s+|\s+(?:x|X|×)\s+|\s+(?:feat\.?|ft\.?|featuring|with|vs\.?)\s+/g;

// Every prefix of a credit cut at a separator, e.g. "A, B & C" -> ["A", "A, B", "A, B & C"].
export function creditPrefixes(credit) {
  const text = cleanText(credit);
  if (!text) return [];
  const prefixes = [];
  for (const match of text.matchAll(creditSeparators)) {
    if (match.index > 0) prefixes.push(text.slice(0, match.index).trim());
  }
  prefixes.push(text);
  return [...new Set(prefixes)];
}

/**
 * Apple lists every credited artist in artistName, while artistUrl points at the primary artist.
 * Match the URL slug against the credit prefixes so names like "Emerson, Lake & Palmer" stay whole.
 */
export function applePrimaryArtist(credit, artistUrl) {
  const prefixes = creditPrefixes(credit);
  if (!prefixes.length) return null;
  let slug = "";
  try {
    const parts = new URL(artistUrl).pathname.split("/").filter(Boolean);
    const index = parts.indexOf("artist");
    slug = index >= 0 ? decodeURIComponent(parts[index + 1] ?? "") : "";
  } catch {
    slug = "";
  }
  if (slug) {
    const exact = prefixes.find((prefix) => slugify(prefix) === slug);
    if (exact) return exact;
  }
  return prefixes[0];
}

/** Primary artist of a credit, preferring the longest prefix that is already a known artist. */
export function primaryFromCredit(credit, known = new Set()) {
  const prefixes = creditPrefixes(credit);
  if (!prefixes.length) return null;
  for (const prefix of [...prefixes].reverse()) {
    if (known.has(artistKey(prefix))) return prefix;
  }
  return prefixes[0];
}

const videoNoise = /\s*[([](?:official|oficial|offizielles|clip officiel|video|videoclip|music video|lyric|lyrics|audio|visualizer|visualiser|live|4k|hd|explicit)[^)\]]*[)\]]/gi;

export function cleanSongTitle(value) {
  const text = cleanText(value);
  if (!text) return null;
  const cleaned = text.replace(videoNoise, "").replace(/\s*\|.*$/, "").replace(/\s+-\s*$/, "").trim();
  return cleaned || text;
}

function channelArtist(channel) {
  const text = cleanText(channel);
  if (!text) return null;
  let name = text.replace(/\s+-\s+Topic$/i, "").replace(/\s*VEVO$/i, "").replace(/\s+(?:Official|Oficial)(?:\s+(?:Channel|Music))?$/i, "").trim();
  if (name && !/\s/.test(name) && /[a-z][A-Z]/.test(name)) name = name.replace(/([a-z])([A-Z])/g, "$1 $2");
  return name || text;
}

/**
 * YouTube has no artist field. Use the "Artist - Title" convention of music videos and fall back to the
 * channel name. Known artists from the other charts resolve collaborations such as "A x B - Song".
 */
export function youtubeArtist(title, channel, known = new Set()) {
  const text = cleanText(title);
  const dash = text?.match(/^(.+?)\s+[-–—]\s+(.+)$/);
  if (dash) {
    const credit = dash[1].trim();
    return { artistName: primaryFromCredit(credit, known), artistCredit: credit, songTitle: cleanSongTitle(dash[2]), confidence: "title" };
  }
  const fromChannel = channelArtist(channel);
  return { artistName: fromChannel, artistCredit: fromChannel, songTitle: cleanSongTitle(text), confidence: "channel" };
}

// Apple genre IDs are the same in every storefront, while names are localized ("Musik", "Musique").
const appleGenres = new Map([
  ["2", "Blues"], ["4", "Children's Music"], ["5", "Classical"], ["6", "Country"], ["7", "Dance/Electronic"],
  ["8", "Holiday"], ["9", "Classical"], ["10", "Singer/Songwriter"], ["11", "Jazz"], ["12", "Latin"],
  ["13", "New Age"], ["14", "Pop"], ["15", "R&B/Soul"], ["16", "Soundtrack"], ["17", "Dance/Electronic"],
  ["18", "Hip-Hop/Rap"], ["19", "World"], ["20", "Alternative"], ["21", "Rock"], ["22", "Christian & Gospel"],
  ["24", "Reggae"], ["25", "Easy Listening"], ["27", "J-Pop"], ["29", "Anime"], ["51", "K-Pop"],
  ["1122", "Brazilian"], ["1153", "Metal"], ["1262", "Indian"], ["50000061", "Folk"],
  ["50000063", "Pop"], ["50000064", "Pop"], ["50000066", "Schlager"],
]);
const ignoredGenres = new Set(["34"]);

export function appleGenreLabels(genres) {
  const labels = [];
  for (const genre of Array.isArray(genres) ? genres : []) {
    const id = typeof genre?.genreId === "string" || typeof genre?.genreId === "number" ? String(genre.genreId) : null;
    if (!id || ignoredGenres.has(id)) continue;
    const label = appleGenres.get(id) ?? cleanText(genre?.name, 60);
    if (label && !labels.includes(label)) labels.push(label);
  }
  return labels;
}

export function isoDate(value) {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}/.test(value)) return null;
  const time = Date.parse(value);
  return Number.isFinite(time) ? value.slice(0, 10) : null;
}

export function isoTime(value) {
  const time = typeof value === "number" ? value : Date.parse(value);
  return Number.isFinite(time) ? new Date(time).toISOString() : null;
}

export function count(value) {
  const number = typeof value === "string" && /^\d{1,18}$/.test(value) ? Number(value) : value;
  return Number.isSafeInteger(number) && number >= 0 ? number : null;
}

export function httpsUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" && !url.username && !url.password ? url.href : null;
  } catch {
    return null;
  }
}
