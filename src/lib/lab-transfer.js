import { allocateUnits } from "../features/ai-studio/budget.js";
import { realId } from "./intelligence-http.js";

export const gameChannels = ["social_media", "playlist_promotion", "influencer_marketing", "live_events"];
const channelMap = new Map([
  ["short_form_content", "social_media"], ["organic_social", "social_media"], ["community_engagement", "social_media"],
  ["playlist_promotion", "playlist_promotion"], ["creator_collaborations", "influencer_marketing"],
  ["artist_collaborations", "influencer_marketing"], ["live_activations", "live_events"],
]);

export function planTotal(plan) {
  return gameChannels.reduce((total, channel) => total + Number(plan[channel]), 0);
}

function supportedArtist(artist) {
  if (typeof artist?.id !== "string") return false;
  return realId(artist.id) ? artist.source === "real" : ["label", "discover"].includes(artist.source);
}

export function makeHandoff(strategy, brief) {
  if (!supportedArtist(brief.artist_ref)) throw new Error("The simulator needs a compatible artist reference.");
  const { budget, duration_days: days } = brief.campaign;
  if (!Number.isInteger(budget) || budget <= 0 || budget > 100000 || strategy.budget.currency !== "EUR") {
    throw new Error("The simulator accepts a whole-euro budget from €1 to €100,000.");
  }
  if (!Number.isInteger(days) || days < 1 || days > 84) throw new Error("The simulator supports campaigns of up to 84 days.");
  const grouped = Object.fromEntries(gameChannels.map((channel) => [channel, 0]));
  const used = new Set();
  for (const { channel, percentage } of strategy.budget.allocations) {
    if (used.has(channel) || !Number.isInteger(percentage) || percentage < 0 || percentage > 100) throw new Error("Invalid Studio allocation.");
    used.add(channel);
    const mapped = channelMap.get(channel);
    if (!mapped && percentage) throw new Error("Remove channels the simulator does not support, such as Press and PR, before transferring.");
    if (mapped) grouped[mapped] += percentage;
  }
  const amounts = allocateUnits(gameChannels.map((channel) => ({ percentage: grouped[channel] })), budget);
  return {
    artist_ref: brief.artist_ref,
    title: strategy.identity.name,
    objective: strategy.identity.main_objective,
    concept: strategy.creative_direction.concept,
    duration_days: days,
    plan: { ...Object.fromEntries(gameChannels.map((channel, index) => [channel, amounts[index]])), weeks: Math.ceil(days / 7) },
  };
}

export function readHandoff(raw) {
  try {
    const value = JSON.parse(raw);
    if (!value?.plan || !supportedArtist(value.artist_ref)
      || ![value.title, value.objective, value.concept].every((field) => typeof field === "string" && field.length > 0 && field.length <= 6000)
      || !Number.isInteger(value.duration_days) || value.duration_days < 1 || value.duration_days > 84
      || value.plan.weeks !== Math.ceil(value.duration_days / 7)
      || gameChannels.some((channel) => !Number.isInteger(value.plan[channel]) || value.plan[channel] < 0)
      || planTotal(value.plan) < 1 || planTotal(value.plan) > 100000) return null;
    return value;
  } catch {
    return null;
  }
}

export const handoffKey = (uid) => `vybe:studio-handoff:${uid}`;
