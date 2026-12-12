import { CHANNELS, PHASES, PLATFORMS, PRIORITIES } from './contracts.js';

const string = { type: 'string' };
const integer = { type: 'integer' };
const list = (items = string) => ({ type: 'array', items });
const oneOf = (values) => ({ type: 'string', enum: values });
const object = (properties) => ({
  type: 'object', properties, required: Object.keys(properties), additionalProperties: false,
});
const textFields = (...fields) => Object.fromEntries(fields.map((field) => [field, string]));
const channel = oneOf(Object.keys(CHANNELS));
const priority = oneOf(PRIORITIES);

export const artistSchema = object({
  overall_assessment: string, strengths: list(), weaknesses: list(),
  growth_opportunities: list(), risks: list(), strategic_recommendations: list(), data_limitations: list(),
});

export const audienceSchema = object({
  ...textFields('primary_segment', 'secondary_segment', 'messaging'), interests: list(),
  discovery_habits: list(), platforms: list(),
});

export const channelSchema = list(object({
  channel, priority, ...textFields('rationale', 'objective', 'execution'), kpis: list(),
}));

export const sectionSchemas = {
  identity: object(textFields('name', 'tagline', 'main_objective', 'concept', 'positioning', 'rationale')),
  artist_analysis: artistSchema,
  audience: audienceSchema,
  creative_direction: object(textFields('concept', 'visual_direction', 'tone', 'storytelling', 'identity', 'recurring_format')),
  channel_strategy: channelSchema,
  budget: object({
    allocations: list(object({ channel, percentage: integer })),
    ...textFields('rationale', 'trade_offs'),
  }),
  execution: list(object({
    ...textFields('name', 'description'), channel, start_day: integer, end_day: integer, priority,
    resources: list(), ...textFields('objective', 'measurement'),
  })),
  kpis: list(object(textFields('name', 'measures', 'why_it_matters', 'monitoring'))),
  risks: object({
    risks: list(), limitations: list(), dependencies: list(), assumptions: list(), mitigations: list(),
  }),
};

const concept = object({
  ...textFields('name', 'tagline', 'concept', 'visual_direction', 'storytelling', 'target_audience', 'strategic_rationale'),
  content_formats: list(),
});

const idea = object({
  ...textFields('title', 'format', 'hook', 'concept', 'execution', 'objective', 'call_to_action'),
  platform: oneOf(PLATFORMS),
});

const calendarTask = object({
  day: integer, phase: oneOf(PHASES), ...textFields('title', 'description', 'objective'), channel, priority,
});

export const EVALUATION_CRITERIA = [
  'strategic_coherence', 'audience_fit', 'budget_efficiency', 'channel_alignment',
  'creative_consistency', 'timeline_feasibility', 'kpi_relevance', 'risk_management',
];

const criterion = object({
  assessment: oneOf(['strong', 'needs_work', 'missing']), explanation: string,
});

const trend = object({
  index: integer, relevance: oneOf(['relevant', 'potential', 'caution']),
  explanation: string, creative_opportunity: string, market_conflict: string,
});

export const regenerationSchema = (section) => object({ section: sectionSchemas[section] });

export const schemas = {
  campaign: object(sectionSchemas),
  concepts: object({ concepts: list(concept) }),
  content: object({ ideas: list(idea) }),
  calendar: object({ tasks: list(calendarTask) }),
  artist: artistSchema,
  trends: object({ insights: list(trend), data_limitations: list() }),
  audience: audienceSchema,
  channels: object({ channels: channelSchema }),
  evaluate: object({
    evaluation: object(Object.fromEntries(EVALUATION_CRITERIA.map((key) => [key, criterion]))),
    strengths: list(), weaknesses: list(), improvement_recommendations: list(), missing_information: list(),
  }),
};

const mayBeEmpty = new Set([
  'strengths', 'weaknesses', 'risks', 'growth_opportunities', 'data_limitations', 'missing_information',
  'improvement_recommendations', 'insights',
]);

/** Validate the local subset of JSON Schema used by the provider contracts. */
export function validateShape(schema, value, path = 'result', key = '') {
  function fail() { throw new Error('Invalid structured result at ' + path + '.'); }
  switch (schema.type) {
    case 'object': {
      if (!value || typeof value !== 'object' || Array.isArray(value)) fail();
      const keys = Object.keys(value);
      if (keys.length !== schema.required.length) fail();
      for (const field of schema.required) {
        if (!Object.hasOwn(value, field)) fail();
        validateShape(schema.properties[field], value[field], path + '.' + field, field);
      }
      break;
    }
    case 'array':
      if (!Array.isArray(value) || (!value.length && !mayBeEmpty.has(key)) || value.length > 40) fail();
      value.forEach((entry, index) => validateShape(schema.items, entry, path + '[' + index + ']'));
      break;
    case 'string':
      if (typeof value !== 'string' || !value.trim() || value.length > 6000 ||
          (schema.enum && !schema.enum.includes(value))) fail();
      break;
    case 'integer':
      if (!Number.isSafeInteger(value)) fail();
      break;
    default:
      fail();
  }
}
