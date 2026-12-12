import { calculateBudget } from './budget.js';
import { isObject } from './input.js';
import { EVALUATION_CRITERIA } from './schema.js';

const hasText = (value) => typeof value === 'string' && Boolean(value.trim());
const some = (array, predicate) => Array.isArray(array) && array.some(predicate);

function assess(present, valid, positive, improvement, missing) {
  return present ? valid ? { assessment: 'strong', explanation: positive }
    : { assessment: 'needs_work', explanation: improvement }
    : { assessment: 'missing', explanation: missing };
}

export function evaluateStrategy({ strategy, artist, campaign }) {
  const { identity, audience, budget, channel_strategy: channels, creative_direction: creative, execution, kpis, risks } = strategy;
  const planned = Array.isArray(channels) ? channels.filter(isObject).map((item) => item.channel) : [];
  const allowed = campaign.channels;
  const requestedAudience = campaign.target_audience;
  const duration = campaign.duration_days;
  const total = campaign.budget ?? budget?.total;
  const currency = campaign.currency ?? budget?.currency;
  let budgetValid = false;
  try {
    if (Number.isFinite(total) && total >= 0 && typeof currency === 'string') {
      const expected = calculateBudget(budget.allocations, total, currency, allowed);
      budgetValid = expected.every((item, index) => planned.includes(item.channel) &&
        (budget.allocations[index].amount == null || budget.allocations[index].amount === item.amount));
      if (campaign.budget != null && budget.total != null && budget.total !== campaign.budget) budgetValid = false;
      if (campaign.currency && budget.currency && budget.currency !== campaign.currency) budgetValid = false;
    }
  } catch {
    // Invalid proposals become actionable findings.
  }
  const taskDatesValid = Array.isArray(execution) && execution.length > 0 && execution.every((item) =>
    isObject(item) && Number.isInteger(item.start_day) && Number.isInteger(item.end_day) &&
    item.start_day > 0 && item.start_day <= item.end_day && item.end_day <= duration && planned.includes(item.channel));
  const indicatorNames = Array.isArray(kpis) ? kpis.filter(isObject).map((item) => item.name) : [];
  const objective = campaign.objective ?? identity?.main_objective;
  const evaluation = {
    strategic_coherence: assess(hasText(objective) && isObject(identity),
      hasText(identity?.rationale) && hasText(identity?.main_objective) &&
      identity.main_objective.toLowerCase().trim() === objective?.toLowerCase().trim(),
      'The campaign identity states the objective and gives a strategic rationale.',
      'Tie the written rationale and main objective to the campaign brief.',
      'Supply the main objective and campaign identity.'),
    audience_fit: assess(isObject(audience), hasText(audience?.primary_segment) && hasText(audience?.messaging) &&
      (!requestedAudience || audience.primary_segment.toLowerCase().includes(requestedAudience.toLowerCase())),
      'The proposal defines a primary audience and a message to test' + (artist ? ' for ' + artist.name : '') + '.',
      'Connect the primary segment and audience message to the listeners in the brief.',
      'Name a primary segment and propose a message to test.'),
    budget_efficiency: assess(Array.isArray(budget?.allocations) && total != null && currency != null, budgetValid,
      'Allocations sum to 100%, match the brief and use planned, available channels.',
      'Reconcile the budget and currency with the brief, then allocate exactly 100% across planned channels.',
      'Supply the budget, currency and channel allocations.'),
    channel_alignment: assess(planned.length > 0, Array.isArray(channels) && planned.length === channels.length &&
      new Set(planned).size === planned.length && channels.every((item) =>
        allowed.includes(item.channel) && hasText(item.rationale) && hasText(item.execution) && hasText(item.objective)),
      'The recommended channels are available and have implementation notes.',
      'Give each available channel one recommendation with an objective, rationale and an execution plan.',
      'Add the chosen channels and explain their role.'),
    creative_consistency: assess(isObject(creative), [creative?.concept, creative?.visual_direction, creative?.storytelling].every(hasText) &&
      (!identity?.name || creative.identity === identity.name),
      'The creative direction includes a visual treatment and a story connected to the campaign identity.',
      'Align the storytelling and visual direction with the campaign identity.',
      'Add a concept, visual approach and story.'),
    timeline_feasibility: assess(duration != null && Array.isArray(execution) && execution.length > 0,
      taskDatesValid && some(execution, (item) => item.start_day <= campaign.release_day && item.end_day >= campaign.release_day),
      'Activities fit the stated campaign duration and include work on the planned launch day.',
      'Schedule work on launch day and keep all activity ranges inside the brief using planned channels.',
      'Provide the campaign duration and activity dates.'),
    kpi_relevance: assess(indicatorNames.length > 0,
      planned.length > 0 && kpis.every((item) => isObject(item) && hasText(item.name) &&
        hasText(item.measures) && hasText(item.why_it_matters) && hasText(item.monitoring)) &&
      channels.every((item) => some(item?.kpis, (name) => indicatorNames.includes(name))),
      'Each channel has at least one KPI supported by a definition and a monitoring plan.',
      'Tie each channel to at least one monitored KPI and define how it is measured.',
      'Add a measurement framework and a channel KPI for each planned channel.'),
    risk_management: assess(isObject(risks), some(risks?.risks, hasText) && some(risks?.mitigations, hasText) &&
      some(risks?.dependencies, hasText) && some(risks?.assumptions, hasText),
      'The plan documents risks, mitigations, assumptions and dependencies.',
      'Document risks, assumptions and dependencies, then assign concrete mitigations.',
      'Add the known risks and planned mitigations.'),
  };
  const notes = (assessment) => EVALUATION_CRITERIA.filter((key) => evaluation[key].assessment === assessment)
    .map((key) => evaluation[key].explanation);
  return {
    evaluation,
    strengths: notes('strong'),
    weaknesses: notes('needs_work'),
    improvement_recommendations: [...notes('needs_work'), ...notes('missing')],
    missing_information: notes('missing'),
  };
}
