/**
 * Simulated daily streams for artists without a supplied stream export. These are not observations: the series is a
 * deterministic scenario seeded by the artist id and scaled by the artist's real follower count, so the forecast tools
 * can be demonstrated. Pages must label every value from here as simulated.
 */
export const SIMULATION_VERSION = "vybe-simulated-streams-1";
const DAY = 86_400_000;

function seeded(text) {
  let state = 2166136261;
  for (const char of String(text)) state = Math.imul(state ^ char.charCodeAt(0), 16777619);
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let value = Math.imul(state ^ (state >>> 15), 1 | state);
    value = (value + Math.imul(value ^ (value >>> 7), 61 | value)) ^ value;
    return ((value ^ (value >>> 14)) >>> 0) / 4294967296;
  };
}

function normal(random) {
  return Math.sqrt(-2 * Math.log(1 - random())) * Math.cos(2 * Math.PI * random());
}

const iso = (time) => new Date(time).toISOString().slice(0, 10);

/** 365 simulated days ending at `end` (YYYY-MM-DD) and a projection for `horizon` days after it. */
export function simulateStreams(id, { followers = null, end, horizon = 30, days = 365 } = {}) {
  const random = seeded(`${SIMULATION_VERSION}:${id}`);
  const last = Date.parse(`${end}T00:00:00Z`);
  const base = Math.max(3, 0.08 * (Number.isFinite(followers) ? followers : 200) + 5);
  const releases = Array.from({ length: 2 + Math.floor(random() * 3) }, () => Math.floor(random() * days));
  const drift = (random() - 0.4) * 0.002;
  let level = 0;
  const history = [];
  for (let index = 0; index < days; index++) {
    const time = last - (days - 1 - index) * DAY;
    level += drift + 0.01 * normal(random);
    const weekday = new Date(time).getUTCDay();
    const weekly = weekday === 0 || weekday === 6 ? 1.15 : 1;
    const bump = releases.reduce((sum, day) => sum + (index >= day ? 2.5 * Math.exp(-(index - day) / 9) : 0), 0);
    const value = base * Math.exp(level) * weekly * (1 + bump) * Math.exp(0.12 * normal(random));
    history.push({ date: iso(time), streams: Math.max(0, Math.round(value)) });
  }
  // Projection: log-linear trend of the last 90 days, intervals from the residual spread.
  const recent = history.slice(-90).map(({ streams }) => Math.log(1 + streams));
  const mean = recent.reduce((sum, value) => sum + value, 0) / recent.length;
  const centre = (recent.length - 1) / 2;
  let numerator = 0;
  let denominator = 0;
  recent.forEach((value, index) => { numerator += (index - centre) * (value - mean); denominator += (index - centre) ** 2; });
  const slope = numerator / denominator;
  const spread = Math.sqrt(recent.reduce((sum, value, index) => sum + (value - (mean + slope * (index - centre))) ** 2, 0) / recent.length);
  const predictions = Array.from({ length: horizon }, (_, step) => {
    const centreValue = mean + slope * (recent.length - 1 - centre + step + 1);
    const width = 1.64 * spread * Math.sqrt(1 + (step + 1) / 30);
    const back = (value) => Math.max(0, Math.round(Math.exp(value) - 1));
    return { date: iso(last + (step + 1) * DAY), predicted: back(centreValue), lowerBound: back(centreValue - width), upperBound: back(centreValue + width) };
  });
  return { version: SIMULATION_VERSION, history, predictions };
}
