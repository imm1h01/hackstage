import { CHANNELS } from './contracts.js';
import { analyzeArtist, analyzeTrends } from './intelligence.js';
import { audienceFor, generateFallbackConcepts } from './creative.js';

function rankChannels({ artist, campaign }) {
  const acquisition = /discover|awareness|reach|grow|breakout|new audience/i.test(campaign.objective ?? '');
  return campaign.channels.map((channel, index) => {
    const profile = CHANNELS[channel];
    let weight = acquisition ? profile.discovery : profile.conversion;
    if (channel === 'live_activations' && /live|show|tour/i.test(campaign.objective ?? '')) weight += 4;
    if (channel === 'playlist_promotion' && /playlist|stream/i.test(campaign.objective ?? '')) weight += 3;
    if (channel === 'community_engagement' && /community|fan|retention/i.test(campaign.objective ?? '')) weight += 3;
    if (channel === 'creator_collaborations' && artist.metrics.saturation_risk >= 60) weight -= 1;
    if (campaign.budget === 0 && ['live_activations', 'creator_collaborations'].includes(channel)) weight = 1;
    return { channel, weight, index };
  }).sort((a, b) => b.weight - a.weight || a.index - b.index);
}

const FREE_ACTIONS = {
  live_activations: 'Use an already confirmed, no-cost rehearsal or livestream space for a short performance and share the release link.',
  creator_collaborations: 'Ask a creator with a genuine connection to the track about a voluntary collaboration using a cleared excerpt.',
  press_pr: 'Send a short personal pitch with an approved still and private preview through existing contact channels.',
};

export function channelsFor(context) {
  const { artist, campaign } = context;
  return rankChannels(context).map(({ channel, weight }, index) => {
    const profile = CHANNELS[channel];
    return {
      channel,
      priority: index === 0 ? 'high' : weight >= 3 ? 'medium' : 'low',
      rationale: profile.label + ' provides a way to measure ' + profile.kpis[0].toLowerCase() +
        ' for ' + artist.name + (campaign.target_market ? ' in ' + campaign.target_market : '') + '.',
      objective: campaign.objective ?? 'Test listener interest in ' + artist.name,
      execution: campaign.budget === 0 ? FREE_ACTIONS[channel] ?? profile.action : profile.action,
      kpis: campaign.budget === 0 && channel === 'creator_collaborations' ? ['Qualified visits', 'Verified referrals'] : profile.kpis,
    };
  });
}

function budgetFor(context, proposed = context.campaign.channels) {
  const ranked = rankChannels(context).filter(({ channel }) => proposed.includes(channel));
  const sum = ranked.reduce((total, { weight }) => total + weight, 0);
  const parts = ranked.map(({ channel, weight }) => ({
    channel, percentage: Math.floor(weight * 100 / sum), remainder: weight * 100 % sum,
  }));
  const remaining = 100 - parts.reduce((total, part) => total + part.percentage, 0);
  for (const part of [...parts].sort((a, b) => b.remainder - a.remainder).slice(0, remaining)) part.percentage += 1;
  return {
    allocations: parts.map(({ channel, percentage }) => ({ channel, percentage })),
    rationale: context.campaign.budget === 0
      ? 'The brief has zero cash budget. Use the percentages to prioritize existing resources and track all spend at zero.'
      : 'Reserve the largest share for ' + CHANNELS[ranked[0].channel].label + ' to support "' + context.campaign.objective + '".',
    trade_offs: ranked.length === 1
      ? 'Concentrating resources simplifies tracking. Collect feedback on this channel before widening the campaign.'
      : 'Keep secondary tests small until conversion or engagement data justifies shifting resources.',
  };
}

function conceptFor(context) {
  const fallback = generateFallbackConcepts(context).concepts[0];
  return { ...fallback, ...context.selected_concept };
}

export function executionFor(context, channels) {
  const { campaign } = context;
  const launch = campaign.release_day;
  const limit = campaign.duration_days;
  return channels.flatMap((item, index) => {
    const activity = {
      channel: item.channel, priority: item.priority, resources: ['Artist-cleared asset', 'Channel owner', 'Tracking or review log'],
      objective: item.objective, measurement: 'Review ' + item.kpis.join(' and ').toLowerCase() + ' in the channel log.',
    };
    const plan = [{
      ...activity, name: 'Run ' + CHANNELS[item.channel].label,
      description: item.execution, start_day: index === 0 ? launch : Math.min(limit, launch + 1), end_day: limit,
    }];
    if (index === 0 && launch > 1) {
      plan.unshift({
        ...activity, name: 'Prepare and test the main asset', start_day: 1, end_day: launch - 1,
        description: 'Clear the primary asset, test the link and check the opening with a small listener or team review.',
      });
    }
    return plan;
  });
}

function kpisFor(context, channels) {
  const names = [...new Set(channels.flatMap((item) => item.kpis))];
  const definitions = {
    'Completion rate': 'The share of started videos that played to the end.',
    'Release link clicks': 'Clicks on the tagged link to the release.',
    'Qualified visits': 'Tagged referrals that meet the engagement rule agreed before launch.',
    'Cost per qualified visit': 'Channel spend divided by qualified visits when visits are above zero.',
    'Saves': 'Saves of the campaign asset as reported by the selected channel.',
    'Attendance': 'People counted at the listening session or live activation.',
    'QR link visits': 'Visits associated with the activation’s tagged QR link.',
    'Qualified pitches': 'Pitches sent to curators whose editorial criteria fit the release.',
    'Verified placements': 'Confirmed playlist additions from independent outreach.',
    'Meaningful replies': 'Replies that provide feedback or respond to the campaign prompt.',
    'Returning participants': 'Opted-in participants who take part in more than one campaign activity.',
    'Collaborator referrals': 'Visits tagged with the collaborator’s link identifier.',
    'Editor replies': 'Replies received from editorial contacts.',
    'Referral visits': 'Visits attributed to tagged links in partner coverage.',
    'Verified referrals': 'Referrals verified against a creator-specific tracking link.',
  };
  return names.map((name) => {
    const related = channels.filter((item) => item.kpis.includes(name)).map((item) => CHANNELS[item.channel].label);
    return {
      name,
      measures: definitions[name] ?? 'Channel-reported or manually logged ' + name.toLowerCase() + '.',
      why_it_matters: 'Use this signal to decide whether to repeat or revise ' + related.join(' and ').toLowerCase() +
        ' for "' + context.campaign.objective + '".',
      monitoring: 'Record at each channel review with its source and date. Capture the baseline before launch when available.',
    };
  });
}

function risksFor(context) {
  const interpreted = analyzeTrends(context).insights;
  const caution = interpreted.find((item) => item.relevance === 'caution');
  const relevant = interpreted.find((item) => item.relevance === 'relevant');
  return {
    risks: ['Creative fatigue from repeating the same excerpt.', 'Incomplete attribution across platforms.',
      ...(caution ? ['Trend requiring a local fit check: ' + context.trends[caution.index].name + '. ' + caution.explanation] : [])],
    limitations: ['Channel-level baselines and quotes were not included in the brief.',
      ...(context.trends.length ? [] : ['No trend records were supplied.']),
      ...(context.synthetic || context.trends.some((trend) => trend.synthetic) ? ['Some supplied intelligence is simulated demonstration data.'] : []),
      ...(context.simulator ? ['Simulator outputs represent virtual campaign performance.'] : [])],
    dependencies: ['Artist approval and rights clearance for every published asset.', 'A campaign owner and an approved release link.'],
    assumptions: ['The team can prepare cleared assets within the available timeline.',
      ...(relevant ? ['Test the supplied ' + context.trends[relevant.index].name + ' trend on a small scale. ' + relevant.explanation] : [])],
    mitigations: ['Prepare a second opening before launch and compare early completion.', 'Set per-channel tracking links and record the baseline.',
      ...(caution ? [caution.creative_opportunity] : [])],
  };
}

/** Produce the requested campaign section using current brief and plan dependencies. */
export function fallbackSection(section, context, previous = null) {
  const currentChannels = () => previous?.channel_strategy ?? channelsFor(context);
  const chosen = () => conceptFor(context);
  switch (section) {
    case 'identity': {
      const idea = chosen();
      return {
        name: previous?.identity.name ?? idea.name,
        tagline: previous ? 'Follow the sound. Hear the story.' : idea.tagline,
        main_objective: context.campaign.objective,
        concept: previous?.creative_direction?.concept ?? idea.concept,
        positioning: context.artist.name + ' connects ' + audienceFor(context).primary_segment + ' to ' +
          (context.artist.positioning ?? 'the artist’s ' + context.artist.genre + ' sound') + '.',
        rationale: idea.strategic_rationale,
      };
    }
    case 'artist_analysis': {
      const analysis = analyzeArtist(context);
      if (previous) analysis.overall_assessment += ' Review the first campaign results before expanding distribution.';
      return analysis;
    }
    case 'audience': {
      const audience = audienceFor(context);
      if (previous) audience.messaging += ' Lead with the existing campaign hook and compare two calls to action.';
      return audience;
    }
    case 'creative_direction': {
      const idea = chosen();
      return {
        concept: previous?.identity.concept ?? idea.concept,
        visual_direction: previous
          ? 'Use one repeated frame, clear captions and approved close-ups that illustrate the campaign story.'
          : idea.visual_direction,
        tone: 'Specific, conversational and led by the artist’s own account of the music.',
        storytelling: previous
          ? 'Open with one moment from the existing concept, explain its context and close with a listening prompt.'
          : idea.storytelling,
        identity: previous?.identity.name ?? idea.name, recurring_format: idea.content_formats[0],
      };
    }
    case 'channel_strategy': {
      const channels = channelsFor(context);
      if (!previous) return channels;
      const used = new Set([...previous.budget.allocations, ...previous.execution].map((item) => item.channel));
      return channels.filter((item) => used.has(item.channel) || previous.channel_strategy.some((old) => old.channel === item.channel))
        .map((item) => ({ ...item, execution: item.execution + ' Compare the first two tracking windows before expanding.' }));
    }
    case 'budget': {
      const budget = budgetFor(context, currentChannels().map((item) => item.channel));
      if (previous) budget.trade_offs += ' Review the largest planned expense before committing the next tranche.';
      return budget;
    }
    case 'execution': {
      const activities = executionFor(context, currentChannels());
      if (previous) activities[0].description += ' Assign an owner to review the first results and record the next adjustment.';
      return activities;
    }
    case 'kpis': {
      const kpis = kpisFor(context, currentChannels());
      if (previous) kpis[0].monitoring += ' Agree on who reviews this KPI and when to review it.';
      return kpis;
    }
    case 'risks': {
      const risks = risksFor(context);
      if (previous) risks.mitigations.push('Assign one owner to mark dependencies ready before each activity begins.');
      return risks;
    }
    default: throw new Error('Unsupported section.');
  }
}

/** Build the complete campaign using deterministic artistic and planning rules. */
export function generateFallbackCampaign(context) {
  const sections = ['identity', 'artist_analysis', 'audience', 'creative_direction', 'channel_strategy', 'budget', 'execution', 'kpis', 'risks'];
  return Object.fromEntries(sections.map((section) => [section, fallbackSection(section, context)]));
}

export function phaseFor(day, launch) {
  return day < launch ? 'pre_launch' : day === launch ? 'launch' : 'post_launch';
}

/** Build a release calendar aligned to the requested launch day. */
export function generateFallbackCalendar(context) {
  const { campaign, strategy, artist } = context;
  const launch = campaign.release_day;
  const available = (item) => item && campaign.channels.includes(item.channel);
  const existing = Array.isArray(strategy?.channel_strategy) ? strategy.channel_strategy.find(available) : null;
  const primary = existing?.channel ?? rankChannels(context)[0].channel;
  const tasks = [];
  function add(day, title, description, channel = primary, priority = 'high') {
    tasks.push({ day, phase: phaseFor(day, launch), title, description, channel, priority, objective: campaign.objective });
  }
  if (launch > 1) add(1, 'Prepare the release assets', 'Clear the lead asset and test the release link. Confirm an owner for publishing.');
  add(launch, 'Launch ' + artist.name + '’s campaign', typeof existing?.execution === 'string' && existing.execution.trim()
    ? existing.execution.slice(0, 1000) : CHANNELS[primary].action);
  if (launch < campaign.duration_days) {
    const activities = Array.isArray(strategy?.execution) ? strategy.execution : [];
    for (const item of activities.filter(available).slice(0, 12)) {
      if (!Number.isInteger(item.start_day) || item.start_day <= launch || item.start_day > campaign.duration_days ||
          typeof item.name !== 'string' || !item.name.trim() || typeof item.description !== 'string' || !item.description.trim()) continue;
      add(item.start_day, item.name.slice(0, 160), item.description.slice(0, 1000), item.channel, 'medium');
    }
    add(campaign.duration_days, 'Review and follow up', 'Log the results, reply to listeners, and select one asset to reuse.', primary, 'medium');
  }
  return { tasks: tasks.sort((a, b) => a.day - b.day) };
}
