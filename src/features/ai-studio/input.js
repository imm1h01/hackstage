import { CHANNELS, METRICS, PLATFORMS } from './contracts.js';

export class InputError extends Error {
  constructor(message) {
    super(message);
    this.name = 'InputError';
  }
}

export const isObject = (value) => value !== null && typeof value === 'object' && !Array.isArray(value);

function object(value, label) {
  if (!isObject(value)) throw new InputError(label + ' must be an object.');
  return value;
}

function text(value, label, max = 500) {
  if (typeof value !== 'string' || !value.trim() || value.length > max) {
    throw new InputError(label + ' must be a non-empty string of at most ' + max + ' characters.');
  }
  return value.trim();
}

function optionalText(value, label, max) {
  return value == null ? null : text(value, label, max);
}

function list(value, label, max) {
  if (!Array.isArray(value) || value.length > max) {
    throw new InputError(label + ' must be an array with at most ' + max + ' items.');
  }
  return value;
}

function metric(value, label) {
  if (!Number.isFinite(value) || value < 0 || value > 100) {
    throw new InputError(label + ' must be a number from 0 to 100.');
  }
  return value;
}

function integer(value, label, max) {
  if (!Number.isInteger(value) || value < 1 || value > max) {
    throw new InputError(label + ' must be an integer from 1 to ' + max + '.');
  }
  return value;
}

function date(value, label) {
  if (value == null) return null;
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value) ||
      !Number.isFinite(Date.parse(value)) || new Date(value).toISOString().slice(0, 10) !== value) {
    throw new InputError(label + ' must be a valid YYYY-MM-DD date.');
  }
  return value;
}

function metrics(value, label) {
  const values = object(value ?? {}, label);
  return Object.fromEntries(METRICS.filter((key) => values[key] != null)
    .map((key) => [key, metric(values[key], label + '.' + key)]));
}

function artistData(raw) {
  const artist = object(raw, 'artist');
  const breakout = artist.breakout_score ?? artist.breakout_potential;
  const history = list(artist.history ?? [], 'artist.history', 24).map((rawEntry) => {
    const entry = object(rawEntry, 'artist.history entry');
    if (!entry.date) throw new InputError('Each artist.history entry requires a date.');
    return { date: date(entry.date, 'artist.history date'), metrics: metrics(entry.metrics, 'History metrics') };
  });
  return {
    id: optionalText(artist.id, 'artist.id', 120),
    name: text(artist.name, 'artist.name', 120),
    genre: text(artist.genre, 'artist.genre', 120),
    country: optionalText(artist.country, 'artist.country', 120),
    positioning: optionalText(artist.positioning, 'artist.positioning'),
    metrics: metrics(artist.metrics, 'artist.metrics'),
    breakout_score: breakout == null ? null : metric(breakout, 'Breakout Potential'),
    history: history.sort((a, b) => a.date.localeCompare(b.date)),
  };
}

function trendData(raw, simulated) {
  return list(raw ?? [], 'trends', 20).map((entry) => {
    const trend = object(entry, 'Each trend');
    return {
      name: text(trend.name, 'trend.name', 120),
      lifecycle: optionalText(trend.lifecycle, 'trend.lifecycle', 80),
      related_genres: list(trend.related_genres ?? [], 'trend.related_genres', 20)
        .map((value) => text(value, 'Related genre', 120)),
      markets: list(trend.markets ?? [], 'trend.markets', 20).map((value) => text(value, 'Market', 120)),
      metrics: metrics(trend.metrics ?? trend, 'Trend metrics'),
      synthetic: simulated || trend.synthetic === true,
    };
  });
}

function simulatorData(raw) {
  if (raw == null) return null;
  const simulator = object(raw, 'simulator');
  const performance = object(simulator.performance ?? {}, 'simulator.performance');
  const entries = Object.entries(performance);
  if (entries.length > 20 || entries.some(([name, value]) => name.length > 100 || !Number.isFinite(value))) {
    throw new InputError('simulator.performance must contain at most 20 finite numeric indicators.');
  }
  return {
    insights: list(simulator.insights ?? [], 'simulator.insights', 12).map((entry) => text(entry, 'Simulator insight')),
    performance: Object.fromEntries(entries),
  };
}

function choiceList(raw, label, allowed) {
  const choices = list(raw, label, allowed.length);
  if (!choices.length || choices.some((choice) => !allowed.includes(choice))) {
    throw new InputError(label + ' must use at least one supported option.');
  }
  return [...new Set(choices)];
}

function isoCurrency(value) {
  if (typeof value !== 'string' || !/^[A-Z]{3}$/.test(value) ||
      !Intl.supportedValuesOf('currency').includes(value)) {
    throw new InputError('campaign.currency must be a supported uppercase ISO 4217 currency code.');
  }
  return value;
}

function campaignData(campaign, simulator, required, channelKeys) {
  const budget = campaign.budget ?? simulator?.budget ?? null;
  if ((required && budget == null) || (budget != null && (!Number.isFinite(budget) || budget < 0 || budget > 1e9))) {
    throw new InputError('campaign.budget must be a number from 0 to 1000000000.');
  }
  const currency = budget != null || campaign.currency != null
    ? isoCurrency(campaign.currency ?? simulator?.currency) : null;
  if (budget != null) {
    const digits = new Intl.NumberFormat('en', { style: 'currency', currency }).resolvedOptions().maximumFractionDigits;
    const scaled = budget * 10 ** digits;
    if (Math.abs(scaled - Math.round(scaled)) > Math.max(1e-8, scaled * Number.EPSILON * 2)) {
      throw new InputError('campaign.budget exceeds the currency precision.');
    }
  }
  const duration = campaign.duration_days == null && !required ? null
    : integer(campaign.duration_days, 'campaign.duration_days', 365);
  const start = date(campaign.start_date, 'campaign.start_date');
  const release = date(campaign.release_date, 'campaign.release_date');
  let releaseDay = campaign.release_day == null ? null : integer(campaign.release_day, 'campaign.release_day', duration ?? 365);
  if (start && release) {
    const dateDay = (Date.parse(release) - Date.parse(start)) / 86400000 + 1;
    integer(dateDay, 'Release date within the campaign', duration ?? 365);
    if (releaseDay != null && releaseDay !== dateDay) throw new InputError('Release day conflicts with the supplied dates.');
    releaseDay = dateDay;
  }
  if (duration != null) releaseDay ??= Math.ceil(duration / 3);
  const anchor = start ? Date.parse(start) : release && releaseDay ? Date.parse(release) - (releaseDay - 1) * 86400000 : null;
  if (anchor !== null && duration && new Date(anchor + (duration - 1) * 86400000).getUTCFullYear() > 9999) {
    throw new InputError('Campaign end date exceeds the supported date range.');
  }
  if (anchor !== null && new Date(anchor).getUTCFullYear() < 0) {
    throw new InputError('Campaign start date exceeds the supported date range.');
  }
  return {
    objective: required ? text(campaign.objective, 'campaign.objective') : optionalText(campaign.objective, 'campaign.objective'),
    budget, currency, duration_days: duration, release_day: releaseDay,
    start_date: anchor === null ? null : new Date(anchor).toISOString().slice(0, 10),
    release_date: release ?? (anchor !== null && releaseDay
      ? new Date(anchor + (releaseDay - 1) * 86400000).toISOString().slice(0, 10) : null),
    target_market: optionalText(campaign.target_market, 'campaign.target_market', 120),
    target_audience: optionalText(campaign.target_audience, 'campaign.target_audience'),
    channels: channelKeys,
  };
}

/** Normalize a VYBE brief and validate the inputs required by the requested operation. */
export function normalizeInput(raw, action) {
  const input = object(raw, 'Request');
  const campaign = object(input.campaign ?? {}, 'campaign');
  const constraints = object(input.constraints ?? {}, 'constraints');
  const simulator = input.simulator == null ? null : object(input.simulator, 'simulator');
  const requiresCampaign = ['campaign', 'calendar', 'regenerate', 'channels'].includes(action);
  const channels = choiceList(
    constraints.available_channels ?? simulator?.available_channels ?? ['organic_social', 'short_form_content'],
    'Available channels', Object.keys(CHANNELS),
  );
  const selected = input.selected_concept;
  const selectedConcept = selected == null ? null : typeof selected === 'string'
    ? { name: text(selected, 'selected_concept', 180) }
    : Object.fromEntries(Object.entries(object(selected, 'selected_concept'))
      .filter(([key]) => ['name', 'tagline', 'concept', 'visual_direction', 'storytelling', 'strategic_rationale'].includes(key))
      .map(([key, value]) => [key, text(value, 'selected_concept.' + key, 2500)]));
  if (selectedConcept && !selectedConcept.name) throw new InputError('selected_concept.name is required.');
  const strategy = input.strategy == null ? null : object(input.strategy, 'strategy');
  if (['evaluate', 'regenerate'].includes(action) && !strategy) throw new InputError('An existing strategy is required.');
  return {
    artist: action === 'evaluate' && input.artist == null ? null : artistData(input.artist ?? simulator?.artist),
    campaign: campaignData(campaign, simulator, requiresCampaign && action !== 'channels' && action !== 'calendar', channels),
    trends: trendData(input.trends, input.synthetic === true),
    synthetic: input.synthetic === true,
    source_evidence: isObject(input.source_evidence) ? input.source_evidence : null,
    simulator: simulatorData(simulator),
    platforms: choiceList(input.platforms ?? PLATFORMS, 'Platforms', PLATFORMS),
    selected_concept: selectedConcept,
    strategy,
    section: input.section,
    instructions: optionalText(input.instructions, 'instructions', 1200),
  };
}

/** Require scheduling and objective details for actions that use them. */
export function requireSchedule(context) {
  if (!context.campaign.objective) throw new InputError('campaign.objective is required.');
  if (context.campaign.duration_days == null) throw new InputError('campaign.duration_days is required.');
}
