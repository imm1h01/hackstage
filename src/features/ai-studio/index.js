import { calculateBudget } from './budget.js';
import { PLATFORMS } from './contracts.js';
import { audienceFor, generateFallbackConcepts, generateFallbackContent } from './creative.js';
import { evaluateStrategy } from './evaluation.js';
import { analyzeArtist, analyzeTrends, artistLimitations, artistSource, trendSource } from './intelligence.js';
import { InputError, isObject, normalizeInput, requireSchedule } from './input.js';
import { channelsFor, fallbackSection, generateFallbackCalendar, generateFallbackCampaign, phaseFor } from './planning.js';
import { callProvider, configuredProvider } from './provider.js';
import { EVALUATION_CRITERIA, regenerationSchema, schemas, sectionSchemas, validateShape } from './schema.js';

const tasks = {
  campaign: [
    'Build all nine campaign sections. Set identity.main_objective and creative_direction.identity to campaign.objective and identity.name respectively, copied verbatim. For each channel_strategy entry, copy at least one of its kpis verbatim into a kpis entry’s name, and add at least one execution entry for that channel. Include a launch-day activity.',
    generateFallbackCampaign,
  ],
  concepts: ['Propose exactly three clearly distinct creative directions with different narrative mechanics and names.', generateFallbackConcepts],
  content: ['Generate varied ideas. Cover every selected platform and use only those platforms.', generateFallbackContent],
  calendar: ['Build a calendar within duration_days and include a task for each phase that exists. Use release_day exactly.', generateFallbackCalendar],
  artist: ['Explain supplied metrics and history, identify limitations and explain each strategic recommendation.', analyzeArtist],
  trends: ['Analyze every supplied trend once by zero-based index. Distinguish relevance, cautious use, and gaps in market coverage.', analyzeTrends],
  audience: ['Propose listening-interest segments, hypotheses about discovery and actionable messaging.', audienceFor],
  channels: ['Rank the available channel recommendations and give each execution guidance and measurable KPIs.', (context) => ({ channels: channelsFor(context) })],
  evaluate: ['Explain the supplied deterministic findings. Keep the assessment for every criterion exactly as provided.', evaluateStrategy],
  regenerate: ['Revise only the requested section, keeping all other plan dependencies. Honor optional revision notes when consistent with system rules.',
    (context) => fallbackSection(context.section, context, context.strategy)],
};

function checkChannels(items, allowed) {
  const channels = items.map((item) => item.channel);
  if (channels.some((channel) => !allowed.includes(channel)) || new Set(channels).size !== channels.length) {
    throw new Error('Use unique channels from the available list.');
  }
  return channels;
}

function checkExecution(items, campaign, allowed) {
  for (const item of items) {
    if (!allowed.includes(item.channel) || item.start_day < 1 || item.end_day < item.start_day ||
        item.end_day > campaign.duration_days) throw new Error('Execution must use allowed channels and valid days.');
  }
  if (!items.some((item) => item.start_day <= campaign.release_day && item.end_day >= campaign.release_day)) {
    throw new Error('Include an activity on launch day.');
  }
}

function checkCoverage(channels, execution, kpis) {
  if (channels.some(({ channel }) => !execution.some((item) => item.channel === channel))) {
    throw new Error('All planned channels need an execution activity.');
  }
  for (const channel of channels) {
    if (!channel.kpis.some((name) => kpis.some((item) => item.name === name))) {
      throw new Error('Every planned channel needs a KPI in the framework.');
    }
  }
}

function budgetOutput(value, context, allowed) {
  const { budget, currency } = context.campaign;
  const allocations = calculateBudget(value.allocations, budget, currency, allowed);
  const highest = allocations.reduce((a, b) => a.percentage >= b.percentage ? a : b);
  return { ...value, allocations, currency, total: budget, highest_priority_channel: highest.channel };
}

function withArtist(result, context) {
  return { ...result, source: artistSource(context),
    data_limitations: [...new Set([...result.data_limitations, ...artistLimitations(context)])] };
}

function calendarOutput({ tasks: rows }, { campaign }) {
  const { channels, duration_days, release_day, start_date, release_date } = campaign;
  const phases = new Set(rows.map(({ phase }) => phase));
  if (!phases.has('launch') || (release_day > 1 && !phases.has('pre_launch')) ||
      (release_day < duration_days && !phases.has('post_launch'))) throw new Error('Add tasks to every applicable phase.');
  const result = rows.map((row) => {
    if (row.day < 1 || row.day > duration_days || row.phase !== phaseFor(row.day, release_day) || !channels.includes(row.channel)) {
      throw new Error('Calendar tasks must use allowed channels and valid days and phases.');
    }
    const date = start_date ? new Date(Date.parse(start_date) + (row.day - 1) * 86400000).toISOString().slice(0, 10) : null;
    return { ...row, date };
  }).sort((a, b) => a.day - b.day);
  return { duration_days, release_day, start_date, release_date, tasks: result };
}

function finishSection(section, value, context) {
  const { campaign, strategy } = context;
  const existingChannels = strategy?.channel_strategy.map((item) => item.channel) ?? campaign.channels;
  if (section === 'artist_analysis') return withArtist(value, context);
  if (section === 'budget') return budgetOutput(value, context, existingChannels);
  if (section === 'identity') {
    if (value.main_objective !== campaign.objective ||
        (strategy && value.name !== strategy.identity.name) ||
        (context.selected_concept && value.name !== context.selected_concept.name)) {
      throw new Error('Keep the original objective and required campaign name.');
    }
  }
  if (section === 'creative_direction' && strategy && value.identity !== strategy.identity.name) {
    throw new Error('Keep the existing campaign name in the creative direction.');
  }
  if (section === 'channel_strategy') {
    const allowed = checkChannels(value, campaign.channels);
    if (strategy) {
      checkCoverage(value, strategy.execution, strategy.kpis);
      if (strategy.execution.some((item) => !allowed.includes(item.channel)) ||
          strategy.budget.allocations.some((item) => !allowed.includes(item.channel))) {
        throw new Error('Keep channels relied on by the existing budget and timeline.');
      }
    }
  }
  if (section === 'execution') {
    checkExecution(value, campaign, existingChannels);
    if (strategy) checkCoverage(strategy.channel_strategy, value, strategy.kpis);
  }
  if (section === 'kpis' && strategy) checkCoverage(strategy.channel_strategy, strategy.execution, value);
  return value;
}

function finalize(action, output, context, baseline) {
  const { campaign } = context;
  switch (action) {
    case 'campaign': {
      const planContext = { ...context, strategy: null };
      const allowed = checkChannels(output.channel_strategy, campaign.channels);
      checkExecution(output.execution, campaign, allowed);
      checkCoverage(output.channel_strategy, output.execution, output.kpis);
      if (output.creative_direction.identity !== output.identity.name) throw new Error('Use the same campaign name across sections.');
      return {
        ...output, identity: finishSection('identity', output.identity, planContext),
        artist_analysis: withArtist(output.artist_analysis, context), budget: budgetOutput(output.budget, context, allowed),
      };
    }
    case 'concepts': {
      const normalize = (entry) => entry.trim().toLowerCase().replace(/\s+/g, ' ');
      if (output.concepts.length !== 3 || ['name', 'concept', 'storytelling'].some((key) =>
        new Set(output.concepts.map((item) => normalize(item[key]))).size !== 3)) {
        throw new Error('Produce three distinct names, concepts and stories.');
      }
      return output;
    }
    case 'content': {
      const covered = new Set(output.ideas.map((item) => item.platform));
      if (covered.size !== context.platforms.length || context.platforms.some((platform) => !covered.has(platform)) ||
          output.ideas.some((item) => !PLATFORMS.includes(item.platform)) || output.ideas.length < 2 ||
          new Set(output.ideas.map((item) => item.concept.toLowerCase().trim())).size !== output.ideas.length) {
        throw new Error('Cover the selected platforms with varied content.');
      }
      return output;
    }
    case 'calendar': return calendarOutput(output, context);
    case 'artist': return withArtist(output, context);
    case 'trends': {
      const { trends } = context;
      const indexes = output.insights.map((item) => item.index);
      if (indexes.length !== trends.length || new Set(indexes).size !== trends.length ||
          indexes.some((index) => !trends[index])) throw new Error('Cover each supplied trend index exactly once.');
      return {
        ...output, ...trendSource(context),
        data_limitations: trends.length ? output.data_limitations : ['No trend records were supplied.'],
        insights: output.insights.map(({ index, ...item }) => ({ ...item, name: trends[index].name, source: trends[index] })),
      };
    }
    case 'channels':
      checkChannels(output.channels, campaign.channels);
      return output;
    case 'evaluate':
      if (EVALUATION_CRITERIA.some((key) => output.evaluation[key].assessment !== baseline.evaluation[key].assessment)) {
        throw new Error('Keep the deterministic assessments fixed.');
      }
      return { ...output, missing_information: baseline.missing_information };
    case 'regenerate': return finishSection(context.section, output, context);
    default: return output;
  }
}

function checkExisting(context) {
  const { strategy, section, campaign } = context;
  if (typeof section !== 'string' || !Object.hasOwn(sectionSchemas, section)) {
    throw new InputError('section must name a supported campaign section.');
  }
  try {
    for (const key of ['identity', 'channel_strategy', 'execution', 'kpis']) validateShape(sectionSchemas[key], strategy[key]);
    const budget = strategy.budget;
    if (!isObject(budget) || (budget.total != null && budget.total !== campaign.budget) ||
        (budget.currency != null && budget.currency !== campaign.currency)) throw new Error('Mismatched brief.');
    const allowed = checkChannels(strategy.channel_strategy, campaign.channels);
    calculateBudget(budget.allocations, campaign.budget, campaign.currency, allowed);
    checkExecution(strategy.execution, campaign, allowed);
    checkCoverage(strategy.channel_strategy, strategy.execution, strategy.kpis);
  } catch {
    throw new InputError('Supply a strategy generated with the same campaign brief and channel constraints.');
  }
}

function envelope(data, ai, context, detailed = false) {
  const demo = trendSource(context);
  const meta = {
    generation_mode: ai ? 'ai' : 'fallback', ai_generated: ai, status: ai ? 'success' : 'fallback_success',
    generated_at: new Date().toISOString(), ...demo,
  };
  if (context.simulator) meta.simulator_disclosure = 'Supplied simulator outputs represent virtual campaign performance.';
  if (detailed && context.instructions && !ai) {
    meta.revision_note = 'Template regeneration used the brief and plan dependencies. Free-form instructions require an AI provider.';
  }
  return { data, meta };
}

/**
 * Create a server-side studio, optionally using an injected provider or null for offline operation.
 * Public methods accept the brief documented in AI_STUDIO_INTEGRATION.md and return structured data and metadata.
 */
export function createStudio(options = {}) {
  async function run(action, raw, signal) {
    signal?.throwIfAborted();
    const context = normalizeInput(raw, action);
    if (['campaign', 'calendar', 'regenerate'].includes(action)) requireSchedule(context);
    if (action === 'regenerate') checkExisting(context);
    const regenerating = action === 'regenerate';
    const schema = regenerating ? regenerationSchema(context.section) : schemas[action];
    const [instructions, fallback] = tasks[action];
    const baseline = action === 'evaluate' ? evaluateStrategy(context) : undefined;
    let provider;
    try {
      provider = Object.hasOwn(options, 'provider') ? options.provider : configuredProvider();
    } catch {
      provider = null;
    }
    if (provider && !(action === 'trends' && !context.trends.length)) {
      let correction;
      for (let attempt = 0; attempt < 2; attempt += 1) {
        let response;
        try {
          response = await callProvider(provider, {
            action, context: { instructions, brief: context, baseline }, schema, correction,
          }, signal);
        } catch {
          signal?.throwIfAborted();
          break;
        }
        try {
          const output = typeof response === 'string' ? JSON.parse(response) : response;
          validateShape(schema, output);
          return envelope(finalize(action, regenerating ? output.section : output, context, baseline), true, context);
        } catch (error) {
          const issue = error instanceof SyntaxError ? 'Return valid JSON.' : error.message;
          correction = 'The previous result failed validation. Correct this issue: ' + issue;
        }
      }
    }
    const output = baseline ?? fallback(context);
    validateShape(regenerating ? sectionSchemas[context.section] : schema, output);
    return envelope(finalize(action, output, context, baseline), false, context, regenerating);
  }

  return {
    generateCampaignStrategy: (input, signal) => run('campaign', input, signal),
    generateCampaignConcepts: (input, signal) => run('concepts', input, signal),
    generateContentIdeas: (input, signal) => run('content', input, signal),
    generateReleaseCalendar: (input, signal) => run('calendar', input, signal),
    analyzeArtistForCampaign: (input, signal) => run('artist', input, signal),
    generateTrendInsights: (input, signal) => run('trends', input, signal),
    generateAudiencePositioning: (input, signal) => run('audience', input, signal),
    generateChannelRecommendations: (input, signal) => run('channels', input, signal),
    evaluateCampaign: (input, signal) => run('evaluate', input, signal),
    regenerateCampaignSection: (input, signal) => run('regenerate', input, signal),
    async analyze(input, signal) {
      const [artist, trends] = await Promise.all([run('artist', input, signal), run('trends', input, signal)]);
      const modes = { artist: artist.meta.generation_mode, trends: trends.meta.generation_mode };
      const mixed = modes.artist !== modes.trends;
      return {
        data: { artist: artist.data, trends: trends.data },
        meta: {
          ...artist.meta,
          generation_mode: mixed ? 'mixed' : modes.artist,
          ai_generated: modes.artist === 'ai' || modes.trends === 'ai',
          status: mixed ? 'partial_fallback_success' : artist.meta.status,
          component_modes: modes,
        },
      };
    },
  };
}

export const {
  generateCampaignStrategy, generateCampaignConcepts, generateContentIdeas, generateReleaseCalendar,
  analyzeArtistForCampaign, generateTrendInsights, generateAudiencePositioning, generateChannelRecommendations,
  evaluateCampaign, regenerateCampaignSection, analyze,
} = createStudio();
