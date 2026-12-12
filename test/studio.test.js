import assert from 'node:assert/strict';
import test from 'node:test';
import { calculateBudget } from '../src/features/ai-studio/budget.js';
import { createApiHandler } from '../src/features/ai-studio/http.js';
import { createStudio } from '../src/features/ai-studio/index.js';
import { normalizeInput } from '../src/features/ai-studio/input.js';
import { generateFallbackCampaign, phaseFor } from '../src/features/ai-studio/planning.js';
import { configuredProvider } from '../src/features/ai-studio/provider.js';
import { sectionSchemas } from '../src/features/ai-studio/schema.js';

const brief = {
  artist: {
    id: 'artist_001', name: 'NOVA', genre: 'Alternative Pop', country: 'Romania',
    metrics: { momentum: 92, acceleration: 88, platform_diversity: 84, audience_fit: 91, saturation_risk: 13 },
    breakout_score: 87,
  },
  campaign: {
    objective: 'Launch a new single', budget: 15000, currency: 'EUR', duration_days: 30,
    target_audience: 'Listeners of alternative pop', target_market: 'Romania',
  },
  constraints: { available_channels: ['short_form_content', 'creator_collaborations', 'organic_social'] },
};
const offline = createStudio({ provider: null });
const rawCampaign = () => generateFallbackCampaign(normalizeInput(brief, 'campaign'));
const request = (body, headers = { 'content-type': 'application/json' }) =>
  new Request('http://localhost/api/ai-studio', { method: 'POST', headers, body });

test('campaign returns all nine sections, keeps source metrics and uses only available channels', async () => {
  const { data, meta } = await offline.generateCampaignStrategy(brief);
  assert.deepEqual(Object.keys(data), Object.keys(sectionSchemas));
  assert.equal(data.identity.main_objective, brief.campaign.objective);
  assert.deepEqual(data.artist_analysis.source.metrics, brief.artist.metrics);
  assert.equal(data.artist_analysis.source.breakout_score, 87);
  assert.match(data.artist_analysis.data_limitations.join(' '), /Historical/);
  assert.equal(data.creative_direction.identity, data.identity.name);
  assert.ok(data.execution.every(({ channel, start_day, end_day }) =>
    brief.constraints.available_channels.includes(channel) && start_day > 0 && end_day <= 30));
  assert.equal(data.budget.allocations.reduce((sum, item) => sum + item.percentage, 0), 100);
  assert.equal(data.budget.allocations.reduce((sum, item) => sum + Math.round(item.amount * 100), 0), 1500000);
  assert.equal(meta.ai_generated, false);
  assert.equal(meta.status, 'fallback_success');
  assert.deepEqual((await offline.generateCampaignStrategy(brief)).data, data);
});

test('missing or malformed brief essentials are rejected', async (t) => {
  for (const [label, change] of Object.entries({
    artist: (input) => { delete input.artist; },
    objective: (input) => { delete input.campaign.objective; },
    negative: (input) => { input.campaign.budget = -1; },
    string: (input) => { input.campaign.budget = '10'; },
    subCent: (input) => { input.campaign.budget = 9.001; },
    duration: (input) => { input.campaign.duration_days = 0; },
    currency: (input) => { input.campaign.currency = 'ZZZ'; },
    channel: (input) => { input.constraints.available_channels = ['unknown']; },
  })) {
    await t.test(label, async () => {
      const bad = structuredClone(brief);
      change(bad);
      await assert.rejects(offline.generateCampaignStrategy(bad), { name: 'InputError' });
    });
  }
});

test('zero budget, exact minor-unit rounding and unsupported allocations', async () => {
  const zero = await offline.generateCampaignStrategy({
    ...brief, campaign: { ...brief.campaign, budget: 0 },
  });
  assert.ok(zero.data.budget.allocations.every((item) => item.amount === 0));
  const parts = [{ channel: 'a', percentage: 33 }, { channel: 'b', percentage: 34 }, { channel: 'c', percentage: 33 }];
  assert.deepEqual(calculateBudget(parts, 0.02, 'EUR', ['a', 'b', 'c']).map((item) => item.amount), [0.01, 0.01, 0]);
  assert.deepEqual(calculateBudget(parts, 2, 'JPY', ['a', 'b', 'c']).map((item) => item.amount), [1, 1, 0]);
  assert.deepEqual(calculateBudget(parts, 0.002, 'KWD', ['a', 'b', 'c']).map((item) => item.amount), [0.001, 0.001, 0]);
  assert.throws(() => calculateBudget(parts.slice(0, 2), 0.02, 'EUR', ['a', 'b']));
  assert.throws(() => calculateBudget(parts, 0.02, 'EUR', ['a', 'b']));
});

test('concept selection feeds strategy and content covers all selected platforms', async () => {
  const { data: { concepts } } = await offline.generateCampaignConcepts(brief);
  assert.equal(concepts.length, 3);
  assert.equal(new Set(concepts.map((item) => item.storytelling)).size, 3);
  const selected_concept = concepts[1];
  const { data } = await offline.generateCampaignStrategy({ ...brief, selected_concept });
  assert.equal(data.identity.name, selected_concept.name);
  assert.equal(data.creative_direction.visual_direction, selected_concept.visual_direction);
  const content = await offline.generateContentIdeas({ ...brief, platforms: ['TikTok'], selected_concept });
  assert.ok(content.data.ideas.every((idea) => idea.platform === 'TikTok' && idea.hook && idea.call_to_action));
  assert.ok(new Set(content.data.ideas.map((idea) => idea.format)).size > 1);
  const all = await offline.generateContentIdeas(brief);
  assert.equal(new Set(all.data.ideas.map((idea) => idea.platform)).size, 6);
});

test('calendar anchors supplied dates and handles one-day and end-day launches', async () => {
  const { data } = await offline.generateReleaseCalendar({
    artist: brief.artist,
    campaign: { objective: 'Release the single', duration_days: 12, start_date: '2028-02-25', release_date: '2028-02-29' },
    constraints: { available_channels: ['organic_social'] },
  });
  assert.equal(data.duration_days, 12);
  assert.equal(data.release_day, 5);
  assert.deepEqual(new Set(data.tasks.map((item) => item.phase)), new Set(['pre_launch', 'launch', 'post_launch']));
  assert.equal(data.tasks.find((item) => item.phase === 'launch').date, '2028-02-29');
  assert.ok(data.tasks.every((item) => item.day >= 1 && item.day <= 12 && item.phase === phaseFor(item.day, 5)));
  const one = await offline.generateReleaseCalendar({
    ...brief, campaign: { ...brief.campaign, duration_days: 1, release_date: '2028-02-29' },
  });
  assert.deepEqual(one.data.tasks.map((item) => item.phase), ['launch']);
  const end = await offline.generateReleaseCalendar({ ...brief, campaign: { ...brief.campaign, duration_days: 2, release_day: 2 } });
  assert.deepEqual(end.data.tasks.map((item) => item.phase), ['pre_launch', 'launch']);
  await assert.rejects(offline.generateReleaseCalendar({
    ...brief, campaign: { ...brief.campaign, release_date: '2027-02-29' },
  }), { name: 'InputError' });
});

test('artist, trend and simulator inputs remain attributed to the supplied evidence', async () => {
  const input = {
    ...brief, synthetic: true,
    artist: { ...brief.artist, history: [{ date: '2026-11-30', metrics: { momentum: 92 } },
      { date: '2026-10-30', metrics: { momentum: 63 } }] },
    trends: [{ name: 'Room Sessions', lifecycle: 'emerging', momentum: 78,
      related_genres: ['Alternative Pop'], markets: ['Romania'] },
    { name: 'Fading theme', lifecycle: 'declining', saturation_risk: 84, markets: ['Germany'] }],
    simulator: { performance: { clicks: 110 }, insights: ['Organic achieved the best engagement in this simulation.'] },
  };
  const { data, meta } = await offline.analyze(input);
  assert.equal(data.artist.source.history[0].date, '2026-10-30');
  assert.equal(data.artist.source.simulator.performance.clicks, 110);
  assert.equal(data.artist.source.simulator.simulated, true);
  assert.match(data.artist.growth_opportunities.join(' '), /momentum rose/);
  assert.match(data.artist.data_limitations.join(' '), /Consistency/);
  assert.deepEqual(data.trends.insights.map((item) => [item.name, item.relevance]), [['Room Sessions', 'relevant'], ['Fading theme', 'caution']]);
  assert.equal(data.trends.simulated_data, true);
  assert.match(meta.simulator_disclosure, /virtual/);
  assert.deepEqual((await offline.generateTrendInsights(brief)).data.insights, []);
});

test('audience and channels, evaluation, and single-section regeneration', async () => {
  assert.equal((await offline.generateAudiencePositioning(brief)).data.primary_segment, brief.campaign.target_audience);
  assert.ok((await offline.generateChannelRecommendations(brief)).data.channels.every((item) => item.kpis.length));
  const strategy = (await offline.generateCampaignStrategy(brief)).data;
  const snapshot = structuredClone(strategy);
  const positive = await offline.evaluateCampaign({ ...brief, strategy });
  assert.ok(Object.values(positive.data.evaluation).every((item) => item.assessment === 'strong'));
  const incomplete = await offline.evaluateCampaign({ strategy: {} });
  assert.equal(incomplete.data.missing_information.length, 8);
  const invalid = structuredClone(strategy);
  invalid.execution[0].end_day = 100;
  invalid.budget.allocations[0].amount = 99999;
  const review = await offline.evaluateCampaign({ ...brief, strategy: invalid });
  assert.equal(review.data.evaluation.timeline_feasibility.assessment, 'needs_work');
  assert.equal(review.data.evaluation.budget_efficiency.assessment, 'needs_work');
  for (const section of Object.keys(sectionSchemas)) {
    const result = await offline.regenerateCampaignSection({ ...brief, strategy, section, instructions: 'Condense the section' });
    assert.ok(result.data);
    assert.deepEqual(strategy, snapshot);
    assert.notDeepEqual(result.data, strategy[section]);
    assert.match(result.meta.revision_note, /require an AI provider/);
    const combined = { ...strategy, [section]: result.data };
    for (const untouched of Object.keys(sectionSchemas).filter((key) => key !== section)) {
      assert.deepEqual(combined[untouched], snapshot[untouched]);
    }
  }
  await assert.rejects(offline.regenerateCampaignSection({ ...brief, strategy, section: 'unknown' }), { name: 'InputError' });
});

test('valid provider JSON is used and invalid data is corrected once or falls back', async (t) => {
  for (const [caseName, bad] of Object.entries({
    syntax: () => 'no JSON',
    missing: () => { const data = rawCampaign(); delete data.kpis; return data; },
    wrongType: () => { const data = rawCampaign(); data.identity.name = 10; return data; },
    badTotal: () => { const data = rawCampaign(); data.budget.allocations[0].percentage = 0; return data; },
    badDay: () => { const data = rawCampaign(); data.execution[0].start_day = 0; return data; },
    extras: () => ({ ...rawCampaign(), random: 'invalid' }),
  })) {
    await t.test(caseName, async () => {
      const calls = [];
      const studio = createStudio({ provider: { generate: async ({ correction }) => {
        calls.push(correction);
        return bad();
      } } });
      assert.equal((await studio.generateCampaignStrategy(brief)).meta.generation_mode, 'fallback');
      assert.equal(calls.length, 2);
      assert.match(calls[1], /validation/);
    });
  }
  let calls = 0;
  const retry = createStudio({ provider: { generate: async () => ++calls === 1 ? '{}' : JSON.stringify(rawCampaign()) } });
  const result = await retry.generateCampaignStrategy(brief);
  assert.equal(result.meta.generation_mode, 'ai');
  assert.equal(calls, 2);
  assert.ok(result.data.budget.allocations.every((item) => Number.isFinite(item.amount)));
});

test('missing key, timeouts, outage and provider throttling fall back without exposing credentials', async () => {
  assert.equal(configuredProvider({}), null);
  const timeout = createStudio({ provider: { timeoutMs: 10, generate: () => new Promise(() => {}) } });
  assert.equal((await timeout.generateCampaignStrategy(brief)).meta.status, 'fallback_success');
  for (const status of [429, 503]) {
    const secret = 'example-credential';
    const provider = configuredProvider({ OPENAI_API_KEY: secret }, async (_, options) => {
      assert.equal(options.headers.Authorization, 'Bearer ' + secret);
      assert.equal(JSON.parse(options.body).response_format.json_schema.strict, true);
      return Response.json({ error: secret }, { status });
    });
    const output = await createStudio({ provider }).generateCampaignStrategy(brief);
    assert.equal(output.meta.generation_mode, 'fallback');
    assert.doesNotMatch(JSON.stringify(output), /example-credential/);
  }
});

test('array-valued regeneration uses an object provider schema and returns only the array', async () => {
  const strategy = (await offline.generateCampaignStrategy(brief)).data;
  const replacement = structuredClone(strategy.execution);
  replacement[0].name = 'Review the artist’s launch take';
  const studio = createStudio({ provider: { generate: async ({ schema }) => {
    assert.equal(schema.type, 'object');
    assert.equal(schema.properties.section.type, 'array');
    return { section: replacement };
  } } });
  const result = await studio.regenerateCampaignSection({ ...brief, strategy, section: 'execution' });
  assert.equal(result.meta.generation_mode, 'ai');
  assert.deepEqual(result.data, replacement);
});

test('Gemini sends strict JSON instructions and keeps its server credential out of results', async () => {
  const key = 'fake-gemini-credential';
  let requests = 0;
  const provider = configuredProvider({ GEMINI_API_KEY: key, OPENAI_API_KEY: 'unused' }, async (url, options) => {
    requests += 1;
    assert.match(url, /^https:\/\/generativelanguage\.googleapis\.com\/v1beta\/models\/gemini-/);
    assert.ok(!url.includes(key));
    assert.equal(options.headers['x-goog-api-key'], key);
    assert.equal(options.redirect, 'error');
    const body = JSON.parse(options.body);
    assert.equal(body.generationConfig.responseMimeType, 'application/json');
    assert.deepEqual(body.generationConfig.responseJsonSchema.required, Object.keys(sectionSchemas));
    assert.equal(JSON.parse(body.contents[0].parts[0].text).action, 'campaign');
    if (requests === 2) assert.match(body.systemInstruction.parts.at(-1).text, /validation/);
    return Response.json({
      candidates: [{ finishReason: 'STOP', content: { parts: [
        { thought: true, text: key }, { text: requests === 1 ? '{}' : JSON.stringify(rawCampaign()) },
      ] } }],
    });
  });
  const result = await createStudio({ provider }).generateCampaignStrategy(brief);
  assert.equal(requests, 2);
  assert.equal(result.meta.generation_mode, 'ai');
  assert.doesNotMatch(JSON.stringify(result), /fake-gemini-credential/);
});

test('API validates media type and streamed size and applies HTTP status codes', async () => {
  const api = createApiHandler({ studio: offline });
  const valid = await api(request(JSON.stringify(brief)), 'campaign');
  assert.equal(valid.status, 200);
  assert.equal((await valid.json()).success, true);
  assert.equal((await api(request('{}'), 'campaign')).status, 400);
  assert.equal((await api(request('{'), 'campaign')).status, 400);
  assert.equal((await api(request('{}', {}), 'campaign')).status, 415);
  assert.equal((await api(request(' '.repeat(200 * 1024)), 'campaign')).status, 413);
  assert.equal((await api(request('{}'), 'constructor')).status, 404);
  const broken = createApiHandler({ studio: { generateCampaignStrategy: () => { throw new Error('test-secret'); } } });
  const masked = await broken(request('{}'), 'campaign');
  assert.equal(masked.status, 500);
  assert.doesNotMatch(await masked.text(), /test-secret/);
});

test('API throttling resets after the request window', async () => {
  let time = 0;
  const api = createApiHandler({ studio: offline, now: () => time });
  for (let index = 0; index < 40; index += 1) assert.equal((await api(request('{}'), 'campaign')).status, 400);
  const limited = await api(request('{}'), 'campaign');
  assert.equal(limited.status, 429);
  assert.equal(limited.headers.get('Retry-After'), '60');
  time = 60001;
  assert.equal((await api(request('{}'), 'campaign')).status, 400);
});
