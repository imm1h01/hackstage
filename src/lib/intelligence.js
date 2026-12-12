const artistRows = [
  ["Maya Rivers", "Alt-pop", "United Kingdom", "rising", 94, 88, 18, "pink"],
  ["KAIRO", "Electronic", "Germany", "rising", 89, 84, 22, "blue"],
  ["Noa Sol", "Neo-soul", "Netherlands", "emerging", 87, 79, 24, "lime"],
  ["Luna April", "Indie pop", "France", "rising", 83, 74, 14, "lilac"],
  ["Inner Bloom", "Electronic", "Canada", "peak", 81, 92, 3, "yellow"],
  ["Juno Park", "Alt-pop", "United Kingdom", "emerging", 80, 72, 19, "blue"],
  ["Vela Nova", "Neo-soul", "Romania", "emerging", 78, 70, 17, "pink"],
  ["August Radio", "Indie pop", "United States", "peak", 75, 85, 2, "lime"],
  ["City Static", "Electronic", "France", "declining", 72, 59, -4, "lilac"],
  ["Soft Current", "Alt-pop", "Netherlands", "rising", 71, 68, 11, "yellow"],
  ["Iris Echo", "Neo-soul", "Romania", "emerging", 69, 61, 13, "lilac"],
  ["Beni Atlas", "Indie pop", "Canada", "declining", 64, 54, -6, "pink"],
];

function history(values, duration = 90) {
  const end = Date.UTC(2026, 11, 12);
  return values.map((value, index) => {
    const daysAgo = Math.round(duration * (1 - index / (values.length - 1)));
    return { date: new Date(end - daysAgo * 86400000).toISOString().slice(0, 10), value };
  });
}

const demoArtists = artistRows.map(([name, genre, country, trend_stage, breakout_score, momentum, acceleration, color], index) => ({
  id: name.toLowerCase().replaceAll(" ", "-"),
  artist_id: name.toLowerCase().replaceAll(" ", "-"),
  name, genre, country, trend_stage, breakout_score, color,
  monthly_listeners: 28000 + momentum * 800 + index * 710,
  synthetic: true,
  description: `${name} is a fictional ${genre.toLowerCase()} project from ${country}. This profile illustrates how the lab presents breakout signals and scouting context.`,
  metrics: {
    momentum, acceleration, consistency: 70 + index % 5 * 4,
    platform_diversity: 67 + index % 4 * 5, audience_fit: 81 - index,
    saturation_risk: 23 + index * 3,
  },
  trend_history: history([momentum - acceleration - 9, momentum - acceleration, momentum - 5, momentum - 9, momentum], 30),
}));

const demoTrends = [
  ["neo-soul", "Neo-soul revival", "Neo-soul", "rising", 86, 21, 28, [25, 30, 28, 38, 35, 44, 43, 53, 49, 61, 71, 66, 75, 79, 74, 86]],
  ["alt-pop", "Bedroom alt-pop", "Alt-pop", "emerging", 73, 16, 22, [19, 24, 21, 30, 29, 34, 30, 43, 40, 47, 54, 51, 61, 64, 69, 73]],
  ["electronic", "Analog club", "Electronic", "peak", 80, 2, 67, [34, 41, 46, 42, 51, 58, 64, 60, 67, 72, 75, 78, 82, 79, 82, 80]],
  ["indie-pop", "Lo-fi indie pop", "Indie pop", "declining", 52, -8, 76, [34, 42, 49, 50, 61, 67, 72, 73, 78, 73, 69, 64, 59, 62, 54, 52]],
].map(([id, name, genre, stage, momentum, acceleration, saturation_risk, values]) => ({
  id, name, genre, stage, momentum, acceleration, saturation_risk,
  history: history(values),
  description: `An illustrative lifecycle for ${genre.toLowerCase()}, using simulated momentum and saturation data.`,
}));

export async function getArtists() {
  if (demoMode) return demoArtists;
  const response = await intelligenceRequest("/artists");
  const entries = records(response.data, "artists");
  if (!entries) throw new Error("Intelligence artist catalog is missing or uses an unknown response format.");
  return entries.map(normalizeArtist).filter(Boolean);
}

export async function getTrends() {
  if (demoMode) return { status: "ready", trends: demoTrends };
  const response = await optionalIntelligence("/market/trends");
  return { status: response.status, trends: normalizeTrends(response.data) };
}

export async function getRankings() {
  if (demoMode) {
    const rank = (read) => [...demoArtists].sort((a, b) => read(b) - read(a))
      .map((artist, index) => ({ ...artist, rank: index + 1, rankingScore: read(artist), as_of: "2026-12-12", window: 30 }));
    return {
      breakout: { status: "ready", rows: rank((artist) => artist.breakout_score) },
      momentum: { status: "ready", rows: rank((artist) => artist.metrics.momentum) },
      definitions: { status: "unavailable" },
    };
  }
  const [breakout, momentum, definitions] = await Promise.all([
    optionalIntelligence("/rankings/breakout"), optionalIntelligence("/rankings/momentum"), optionalIntelligence("/scoring/definitions"),
  ]);
  return {
    breakout: { status: breakout.status, rows: normalizeRankings(breakout.data, "breakout") },
    momentum: { status: momentum.status, rows: normalizeRankings(momentum.data, "momentum") },
    definitions: { ...definitions, rows: normalizeNotes(definitions.data, "definitions", "scores") },
  };
}

export async function getOverview() {
  if (demoMode) return { artists: demoArtists, trends: demoTrends, trendStatus: "ready" };
  const [artists, market, rankings, snapshot, opportunities] = await Promise.all([
    getArtists(), getTrends(), getRankings(), optionalIntelligence("/datasets/summary"), optionalIntelligence("/market/opportunities"),
  ]);
  const dataset = payload(snapshot.data);
  return {
    artists, trends: market.trends, trendStatus: market.status, top: rankings.breakout.rows.slice(0, 4),
    summary: { artists: number(dataset?.artist_count ?? dataset?.total_artists), trends: number(dataset?.emerging_trends),
      rising: number(dataset?.rising_artists), average: number(dataset?.average_breakout_score) },
    source: text(dataset?.data_source),
    opportunities: normalizeNotes(opportunities.data, "opportunities"),
  };
}

export async function getCatalog() {
  if (demoMode) return { artists: demoArtists };
  const [artists, features, breakout] = await Promise.all([
    getArtists(), optionalIntelligence("/features/summary"), optionalIntelligence("/rankings/breakout"),
  ]);
  const rankings = new Map(normalizeRankings(breakout.data, "breakout").map((row) => [row.artist_id, row.rankingScore]));
  return { artists: artists.map((artist) => ({ ...artist, breakout_score: artist.breakout_score ?? rankings.get(artist.artist_id) ?? null })),
    summary: normalizeNotes(features.data, "features") };
}

export async function getArtistById(id) {
  if (demoMode) return demoArtists.find((artist) => artist.id === id) ?? null;
  const response = await intelligenceRequest(artistPath(id));
  if (response.code === 404) return null;
  const artist = normalizeArtist(response.data);
  if (!artist) throw new Error("The requested artist profile uses an unknown response format.");
  return artist;
}

export async function getArtistIntelligence(id) {
  if (demoMode) return getArtistById(id);
  const [artist, aggregate] = await Promise.all([getArtistById(id), optionalIntelligence(artistPath(id, "intelligence"))]);
  if (!artist) return null;

  const sections = {
    history: "history", trend_dna: "trend-dna", signals: "signals", anomalies: "anomalies",
    breakout: "breakout", lifecycle: "lifecycle", similar: "similar", recommendations: "recommendations",
  };
  const bundle = payload(aggregate.data);
  const entries = await Promise.all(Object.entries(sections).map(async ([key, section]) => {
    const result = bundle?.[key] != null ? { status: "ready", data: bundle[key] } : await optionalIntelligence(artistPath(id, section));
    return [key, result];
  }));
  const modules = Object.fromEntries(entries);
  const dna = payload(modules.trend_dna.data);
  const dnaEntries = records(dna, "features", "indicators");
  const features = dnaEntries
    ? Object.fromEntries(dnaEntries.flatMap((feature) => {
      const key = text(feature.key ?? feature.feature ?? feature.name)?.toLowerCase().replace(/[\s-]+/g, "_");
      return key ? [[key, score(feature)]] : [];
    }))
    : Object.fromEntries(Object.entries(dna?.features ?? dna?.metrics ?? {}).map(([key, value]) => [key, score(value)]));
  const historyPoints = normalizeHistory(modules.history.data);
  const breakout = payload(modules.breakout.data);
  const lifecycle = payload(modules.lifecycle.data);
  return {
    ...artist,
    breakout_score: score(breakout?.final_score ?? breakout?.score ?? breakout?.breakout_score) ?? artist.breakout_score,
    trend_stage: text(lifecycle?.current_stage ?? lifecycle?.stage)?.toLowerCase() ?? artist.trend_stage,
    trend_history: historyPoints.length ? historyPoints : artist.trend_history,
    metrics: { ...artist.metrics, ...Object.fromEntries(Object.entries(features).filter(([, value]) => value !== null)) },
    intelligence: text(bundle?.summary),
    insights: {
      signals: normalizeNotes(modules.signals.data, "signals"),
      anomalies: normalizeNotes(modules.anomalies.data, "anomalies"),
      similar: (records(modules.similar.data, "similar", "artists") ?? []).map(normalizeArtist).filter(Boolean),
      recommendations: normalizeNotes(modules.recommendations.data, "recommendations"),
    },
    moduleStatus: Object.fromEntries(Object.entries(modules).map(([key, result]) => [key, result.status])),
  };
}

export async function getMarket() {
  if (demoMode) return { trends: { status: "ready", rows: demoTrends }, genres: { status: "ready", rows: demoTrends }, opportunities: { status: "unavailable", rows: [] } };
  const [trends, genres, opportunities] = await Promise.all([
    optionalIntelligence("/market/trends"), optionalIntelligence("/market/genres"), optionalIntelligence("/market/opportunities"),
  ]);
  return {
    trends: { status: trends.status, rows: normalizeTrends(trends.data) },
    genres: { status: genres.status, rows: normalizeTrends(genres.data) },
    opportunities: { status: opportunities.status, rows: normalizeNotes(opportunities.data, "opportunities") },
  };
}

export async function getArtistModule(id, section) {
  if (demoMode) return { status: "unavailable" };
  return optionalIntelligence(artistPath(id, section));
}
import {
  artistPath, demoMode, intelligenceRequest, normalizeArtist, normalizeHistory, normalizeNotes, normalizeRankings,
  normalizeTrends, number, optionalIntelligence, payload, records, score, text,
} from "./intelligence-api";

export { demoMode };

