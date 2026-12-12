import "server-only";

import bundledArtists from "../../services/label-simulator/data/artists.json";
import { getArtists, getArtistById, getTrends, demoMode } from "./intelligence";
import { simulatorRequest } from "./label-simulator";
import { METRICS } from "../features/ai-studio/contracts";

export function artistId(value) {
  return typeof value === "string" && value.trim() === value && value.length > 0 && value.length <= 120 ? value : null;
}

export async function simulatorCatalog(uid) {
  return simulatorRequest(uid, "/api/artists");
}

export async function sharedLabCatalog(uid) {
  const [discovery, label] = await Promise.allSettled([getArtists(), simulatorCatalog(uid)]);
  const combined = [];
  const seen = new Set();
  for (const [source, artists] of [
    ["discover", discovery.status === "fulfilled" ? discovery.value : []],
    ["label", label.status === "fulfilled" ? label.value : bundledArtists],
  ]) {
    for (const artist of artists) {
      if (!artistId(artist.id) || !artist.genre || seen.has(artist.id)) continue;
      seen.add(artist.id);
      combined.push({ ...artist, source, synthetic: source === "discover" ? demoMode || artist.synthetic === true
        : label.status === "rejected" || artist.data_source === "fictional_demo" });
    }
  }
  return combined;
}

export async function studioArtist(uid, reference) {
  if (!artistId(reference?.id)) return null;
  if (reference.source === "discover") {
    const artist = await getArtistById(reference.id);
    return artist ? { ...artist, synthetic: demoMode || artist.synthetic === true } : null;
  }
  if (reference.source !== "label") return null;
  const catalog = await simulatorCatalog(uid).catch(() => bundledArtists);
  const artist = catalog.find(({ id }) => id === reference.id);
  return artist ? { ...artist, synthetic: artist.data_source === "fictional_demo" } : null;
}

const normalizedScore = (value) => Number.isFinite(value) && value >= 0 && value <= 100;

export function asStudioArtist(artist) {
  return {
    id: artist.id, name: artist.name, genre: artist.genre, country: artist.country || null,
    breakout_score: normalizedScore(artist.breakout_score) ? artist.breakout_score : null,
    metrics: Object.fromEntries(METRICS.filter((metric) => normalizedScore(artist.metrics?.[metric])).map((metric) => [metric, artist.metrics[metric]])),
    history: (artist.trend_history ?? []).filter(({ value }) => normalizedScore(value)).slice(-24)
      .map(({ date, value }) => ({ date, metrics: { momentum: value } })),
  };
}

export async function studioTrends() {
  const { trends } = await getTrends().catch(() => ({ trends: [] }));
  return trends.slice(0, 20).map((trend) => ({
    name: trend.name, lifecycle: trend.stage || null, related_genres: [trend.genre],
    metrics: Object.fromEntries(METRICS.filter((metric) => normalizedScore(trend[metric])).map((metric) => [metric, trend[metric]])),
    synthetic: demoMode || trend.synthetic === true,
  }));
}

export function asSimulationArtist(artist) {
  if (!artist || !artist.genre || !artist.country || !Number.isSafeInteger(artist.monthly_listeners)
    || artist.monthly_listeners < 0 || artist.monthly_listeners > 1e9 || !normalizedScore(artist.breakout_score)
    || METRICS.some((metric) => !normalizedScore(artist.metrics?.[metric]))) return null;
  return {
    id: artist.id, name: artist.name, genre: artist.genre, country: artist.country,
    metrics: Object.fromEntries(METRICS.map((metric) => [metric, artist.metrics[metric]])),
    breakout_score: artist.breakout_score, monthly_listeners: artist.monthly_listeners,
    signing_cost: 6000 + Math.round(120 * artist.breakout_score),
    data_source: artist.synthetic ? "fictional_demo" : "external_catalog",
  };
}
