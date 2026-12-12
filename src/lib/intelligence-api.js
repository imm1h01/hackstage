import "server-only";
import { cache } from "react";
import { connection } from "next/server";
import { intelligenceUrl, requestIntelligence } from "./intelligence-http.js";

export { artistPath } from "./intelligence-http.js";
export const demoMode = true;

async function request(path, query, options) {
  await connection();
  const binding = process.env.VYBE_INTELLIGENCE_INTERNAL_URL?.trim();
  let base = process.env.INTELLIGENCE_API_URL?.trim();
  if (binding) base = intelligenceUrl("/api/v1/intelligence", {}, binding).href;
  if (!base && process.env.VERCEL === "1") {
    return { status: "error", code: 503, reason: "The Intelligence service is not configured." };
  }
  return requestIntelligence(path, query, { ...options, base });
}

// Request-scoped memoization keeps results isolated across dataset revisions.
const memoized = cache((path, query) => request(path, JSON.parse(query)));
export function intelligenceRequest(path, query = {}, options) {
  return options ? request(path, query, options) : memoized(path, JSON.stringify(query));
}

export function payload(value) {
  return value?.data ?? value;
}

export function records(value, ...keys) {
  const data = payload(value);
  if (Array.isArray(data)) return data;
  for (const key of [...keys, "items", "results"]) {
    if (Array.isArray(data?.[key])) return data[key];
  }
  return null;
}

export function number(value) {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export function text(value) {
  return typeof value === "string" && value.trim() ? value.trim() : null;
}

export function score(value) {
  return number(value?.normalized_score ?? value?.score ?? value);
}

function stableId(value) {
  return text(value) ?? (Number.isSafeInteger(value) ? String(value) : null);
}

export function normalizeHistory(value) {
  return (records(value, "history", "observations", "points") ?? []).flatMap((point) => {
    const date = text(point?.date);
    const value = score(point?.momentum ?? point?.metrics?.momentum ?? point?.value);
    return date && /^\d{4}-\d{2}-\d{2}$/.test(date) && Number.isFinite(Date.parse(date)) && value !== null
      ? [{ date, value }] : [];
  });
}

export function normalizeArtist(value) {
  const entry = payload(value);
  const profile = entry?.artist?.artist ?? entry?.artist ?? entry;
  const id = stableId(profile?.artist_id ?? entry?.artist_id ?? profile?.id);
  if (!id) return null;
  const metricSource = { ...profile?.metrics, ...entry?.metrics };
  const metrics = Object.fromEntries(Object.entries(metricSource).map(([name, value]) => [name, score(value)]));
  for (const name of ["momentum", "acceleration", "consistency", "virality"]) {
    metrics[name] ??= score(entry?.[name] ?? profile?.[name]);
  }
  const source = text(profile?.data_source ?? entry?.provenance?.source ?? entry?.data_source);
  return {
    id, artist_id: id,
    name: text(profile?.name ?? profile?.artist_name) ?? id,
    genre: text(profile?.primary_genre ?? profile?.genre),
    country: text(profile?.country),
    image_url: text(profile?.image_url),
    description: text(profile?.description),
    trend_stage: text(entry?.lifecycle?.current_state ?? entry?.artist?.lifecycle_state ?? profile?.trend_stage)?.toLowerCase(),
    breakout_score: score(entry?.breakout_score ?? profile?.breakout_score ?? entry?.breakout?.final_score),
    monthly_listeners: number(profile?.monthly_listeners ?? profile?.monthly_listener_estimate),
    metrics,
    trend_history: normalizeHistory(profile?.trend_history),
    market_region: text(profile?.market_region),
    career_stage: text(profile?.career_stage),
    data_source: source,
    synthetic: profile?.synthetic === true || entry?.synthetic === true || /synthetic/i.test(source ?? ""),
    as_of: text(entry?.as_of ?? profile?.as_of),
    window: number(entry?.window_days ?? profile?.window_days),
  };
}

export function normalizeRankings(value) {
  const data = payload(value);
  return (records(data, "rankings", "entries", "artists") ?? []).flatMap((entry) => {
    const artist = normalizeArtist(entry);
    if (!artist) return [];
    return [{
      ...artist,
      rank: number(entry.rank ?? entry.position),
      rankingScore: score(entry.score ?? entry.ranking_value),
      breakout_score: score(entry.final_score ?? entry.descriptive_breakout_score) ?? artist.breakout_score,
      explanation: text(entry.explanation),
      as_of: artist.as_of ?? text(data?.as_of),
      window: artist.window ?? number(data?.window_days),
    }];
  });
}

export function normalizeTrends(value) {
  return (records(value, "trends", "genres") ?? []).flatMap((row) => {
    const genre = text(row?.cohort ?? row?.genre ?? row?.name);
    const id = stableId(row?.trend_id ?? row?.id) ?? genre;
    if (!id) return [];
    return [{
      id, genre: genre ?? id, name: text(row.name) ?? genre ?? id,
      stage: text(row.lifecycle_stage ?? row.stage)?.toLowerCase(),
      momentum: score(row.median_momentum), acceleration: score(row.median_acceleration),
      saturation_risk: score(row.saturation_risk),
      synthetic: row.synthetic === true || /synthetic|fictional/i.test(text(row.data_source) ?? ""),
      history: [], description: text(row.description), market: row,
    }];
  });
}

export function normalizeNotes(value, ...keys) {
  return (records(value, ...keys) ?? []).flatMap((entry) => {
    if (typeof entry === "string") return [{ title: entry }];
    const title = text(entry?.title ?? entry?.label ?? entry?.category ?? entry?.id ?? entry?.metric);
    const detail = text(entry?.suggested_action?.instruction ?? entry?.explanation ?? entry?.description ?? entry?.message);
    if (!title && !detail) return [];
    return [{
      title: title ?? detail,
      detail: title ? detail : null,
      flag: text(entry.priority ?? entry.severity),
      date: text(entry.date),
      limitation: text(entry.limitations),
    }];
  });
}
