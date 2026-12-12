const LABELS = {
  momentum: 'Momentum', acceleration: 'Acceleration', consistency: 'Consistency',
  platform_diversity: 'Platform diversity', audience_fit: 'Audience fit', saturation_risk: 'Saturation risk',
};

const SIGNALS = {
  momentum: ['Build the creative around a recent release or asset that can be traced to the momentum signal.',
    'Use a small creative pilot to establish whether reach converts into release interest.'],
  acceleration: ['Check whether the latest creative improved interest before widening its distribution.',
    'Introduce a new opening and compare completion against the first cut.'],
  consistency: ['Keep a repeatable publishing format and compare performance across posts.',
    'Batch the first assets before launch to reduce schedule slippage.'],
  platform_diversity: ['Adapt the strongest story for two channels and track referrals separately.',
    'Keep one primary channel and test a second with a repurposed asset.'],
  audience_fit: ['Lead with sound and listening context, then verify the message with the intended listeners.',
    'Test two audience-facing messages before committing to distribution.'],
  saturation_risk: ['Retain the strongest creative angle and review whether repeat exposure affects response.',
    'Rotate assets and limit repeat exposure where supporting platform controls are available.'],
};

export function artistLimitations(context) {
  const { artist, synthetic } = context;
  const missing = Object.keys(LABELS).filter((key) => artist.metrics[key] == null);
  const limitations = [];
  if (missing.length) limitations.push('Missing metrics: ' + missing.map((key) => LABELS[key]).join(', ') + '.');
  if (artist.breakout_score == null) limitations.push('Breakout Potential was not supplied.');
  if (!artist.history.length) limitations.push('Historical artist metrics were not supplied.');
  if (!artist.positioning) limitations.push('Existing artist positioning was not supplied.');
  if (synthetic) limitations.push('Artist analysis uses simulated demonstration data.');
  if (context.source_evidence?.metric === 'public_interest_views') limitations.push('Wikimedia measures English Wikipedia article attention.');
  if (context.source_evidence?.communityListening) limitations.push('ListenBrainz supplies cumulative community activity at retrieval. Daily listening history and global streaming totals are unavailable.');
  if (context.source_evidence?.dataMode === 'real_metadata' && !context.source_evidence.communityListening) {
    limitations.push('The brief contains artist metadata. Listening and public-interest history are unavailable.');
  }
  return limitations;
}

export function analyzeArtist(context) {
  const { artist, simulator } = context;
  const strengths = [];
  const weaknesses = [];
  const opportunities = [];
  const risks = [];
  for (const [key, value] of Object.entries(artist.metrics)) {
    const favorable = key === 'saturation_risk' ? value <= 35 : value >= 70;
    const unfavorable = key === 'saturation_risk' ? value >= 60 : value <= 40;
    const label = LABELS[key];
    if (favorable) strengths.push(label + ' supports a focused test. ' + SIGNALS[key][0]);
    if (unfavorable) {
      weaknesses.push(label + ' warrants caution in the initial rollout. ' + SIGNALS[key][1]);
      if (key === 'saturation_risk') risks.push('Repeated exposure could fatigue the audience. Rotate the creative.');
    }
    opportunities.push(SIGNALS[key][favorable ? 0 : 1]);
  }
  const history = artist.history.filter((sample) => sample.metrics.momentum != null);
  if (history.length > 1) {
    const first = history[0];
    const last = history.at(-1);
    const difference = last.metrics.momentum - first.metrics.momentum;
    opportunities.unshift('Supplied momentum ' + (difference === 0 ? 'was unchanged' : difference > 0 ? 'rose' : 'fell') +
      ' between ' + first.date + ' and ' + last.date + '. Review which releases or activities coincided with that period.');
  }
  if (simulator) {
    opportunities.push('Use the supplied simulator outputs to select a channel scenario to pilot, then compare it against real results.');
    for (const insight of simulator.insights.slice(0, 3)) {
      opportunities.push('Simulator observation to verify against live results: ' + insight);
    }
    const indicator = Object.keys(simulator.performance)[0];
    if (indicator) opportunities.push('Include the simulated ' + indicator + ' indicator in the pilot review if a comparable live measure is available.');
  }
  for (const action of context.source_evidence?.actions?.slice(0, 3) ?? []) {
    if (action.suggested_action?.instruction) opportunities.push(action.suggested_action.instruction);
  }
  for (const risk of context.source_evidence?.risks?.slice(0, 3) ?? []) if (risk.title) risks.push(risk.title);
  if (context.source_evidence?.metric === 'public_interest_views') {
    opportunities.unshift('Review the dates of Wikipedia pageview changes and validate any release hypothesis with a campaign measurement.');
  }
  const audience = artist.genre === 'Undocumented genre' ? 'a small test audience' : 'listeners of ' + artist.genre;
  if (!opportunities.length) opportunities.push('Review the opening of two artist-owned clips with ' + audience + ' to establish a baseline.');
  return {
    overall_assessment: artist.name + ' can use ' + (artist.positioning ?? (artist.genre === 'Undocumented genre'
      ? 'artist-owned material' : 'its ' + artist.genre + ' identity')) +
      ' as the starting point for ' + (context.campaign.objective ?? 'a focused audience test') + '.',
    strengths, weaknesses, growth_opportunities: opportunities, risks,
    strategic_recommendations: opportunities.slice(0, 4), data_limitations: artistLimitations(context),
  };
}

export function artistSource({ artist, synthetic, simulator, source_evidence }) {
  return {
    id: artist.id, genre: artist.genre, country: artist.country, positioning: artist.positioning,
    metrics: artist.metrics, breakout_score: artist.breakout_score, history: artist.history,
    synthetic, intelligence: source_evidence ?? null, simulator: simulator ? { ...simulator, simulated: true } : null,
  };
}

export function analyzeTrends(context) {
  const market = context.campaign.target_market ?? context.artist.country;
  const genre = context.artist.genre.toLowerCase();
  const match = (a, b) => a.trim().toLowerCase() === b.trim().toLowerCase();
  return {
    insights: context.trends.map((trend, index) => {
      const genreFit = trend.related_genres.some((candidate) => match(candidate, genre));
      const conflict = market && trend.markets.length && !trend.markets.some((candidate) => match(candidate, market));
      const lifecycle = trend.lifecycle?.toLowerCase();
      const caution = conflict || trend.metrics.saturation_risk >= 60 || ['saturated', 'declining', 'fading'].includes(lifecycle);
      const signal = trend.metrics.momentum >= 65 || trend.metrics.acceleration >= 65 || ['emerging', 'growing', 'rising'].includes(lifecycle);
      const observations = [
        trend.related_genres.length ? (genreFit ? 'The supplied genres include the artist’s genre.' : 'The supplied genres have no direct match.') : 'Genre coverage is missing.',
      ];
      if (trend.lifecycle) observations.push('Supplied lifecycle: ' + trend.lifecycle + '.');
      if (trend.metrics.saturation_risk >= 60) observations.push('The supplied saturation score warrants caution.');
      if (conflict) observations.push('The supplied markets omit the target market.');
      if (signal && !caution) observations.push('The supplied lifecycle or momentum signals justify a limited test.');
      return {
        index,
        relevance: caution ? 'caution' : genreFit && signal ? 'relevant' : 'potential',
        explanation: observations.join(' '),
        creative_opportunity: caution
          ? 'Review examples privately and retain the artist’s current direction until local fit is confirmed.'
          : 'Test a single artist-owned clip inspired by the theme and compare engagement with the current creative.',
        market_conflict: conflict ? 'Validate adoption in ' + market + ' before using the trend in paid creative.'
          : !market || !trend.markets.length ? 'Market match is unverified with the current brief.' : 'The supplied trend markets include ' + market + '.',
      };
    }),
    data_limitations: context.trends.length ? [] : ['No trend records were supplied.'],
  };
}

export function trendSource(context) {
  return {
    simulated_data: context.synthetic || context.trends.some((trend) => trend.synthetic),
    disclosure: context.synthetic || context.trends.some((trend) => trend.synthetic)
      ? 'This analysis includes simulated demonstration data.' : null,
  };
}
