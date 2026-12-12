/** @typedef {"streams" | "public_interest_views"} ChartMetric */
/** @typedef {{date: string, streams?: number | null, public_interest_views?: number | null}} Observation */
/** @typedef {{date: string, predicted: number | null, lowerBound?: number | null, upperBound?: number | null}} Prediction */
/** @typedef {"actual" | "predicted" | "lowerBound" | "upperBound"} ChartValue */
/** @typedef {{date: string, metric: ChartMetric, provenance: unknown} & Record<ChartValue, number | null>} ChartPoint */

/** @param {number | null | undefined} value */
function measured(value) {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

/** @param {import("./contracts/intelligence").ArtistForecast | undefined} response */
export function syntheticPredictions(response) {
  if (response?.metric !== "streams" || response.availability !== "available") return [];
  return response.forecast_points.map((point) => ({
    date: point.date, predicted: point.predicted_value,
    lowerBound: response.prediction_intervals.available ? point.lower_bound : null,
    upperBound: response.prediction_intervals.available ? point.upper_bound : null,
  }));
}

/** @param {import("./contracts/intelligence").PublicInterestForecast | undefined} response */
export function publicInterestPredictions(response) {
  return response?.metric === "public_interest_views" && response.availability.status === "available"
    ? response.points.map(({ date, value }) => ({ date, predicted: value })) : [];
}

/** @param {import("./contracts/intelligence").RealForecast | undefined} response */
export function realStreamingPredictions(response) {
  return response?.metric === "streams" && response.availability.status === "available"
    ? response.points.map(({ date, value }) => ({ date, predicted: value })) : [];
}

/**
 * @param {Observation[]} observations
 * @param {Prediction[]} predictions
 * @param {{cutoff?: string | null, metric: ChartMetric, provenance: unknown}} context
 * @returns {ChartPoint[]}
 */
export function chartPoints(observations, predictions, { cutoff, metric, provenance }) {
  /** @type {Map<string, {date: string} & Partial<Record<ChartValue, number | null>>>} */
  const points = new Map();
  const datePattern = /^\d{4}-\d{2}-\d{2}$/;
  for (const point of observations) {
    if (!datePattern.test(point.date) || (cutoff && point.date > cutoff)) continue;
    points.set(point.date, { date: point.date, actual: measured(point[metric]) });
  }
  for (const point of predictions) {
    if (!datePattern.test(point.date) || (cutoff && point.date <= cutoff) || points.has(point.date)) continue;
    points.set(point.date, { date: point.date, predicted: measured(point.predicted),
      lowerBound: measured(point.lowerBound), upperBound: measured(point.upperBound) });
  }
  return [...points.values()].sort((a, b) => a.date.localeCompare(b.date))
    .map((point) => ({ actual: null, predicted: null, lowerBound: null, upperBound: null, ...point, metric, provenance }));
}

/** @param {ChartPoint[]} points @param {...ChartValue} keys */
export function chartSegments(points, ...keys) {
  /** @type {ChartPoint[][]} */
  const segments = [];
  /** @type {ChartPoint[]} */
  let segment = [];
  for (const point of points) {
    const previous = segment.at(-1);
    if (previous && Date.parse(point.date) - Date.parse(previous.date) !== 86_400_000) {
      segments.push(segment);
      segment = [];
    }
    if (keys.every((key) => point[key] !== null)) segment.push(point);
    else if (segment.length) {
      segments.push(segment);
      segment = [];
    }
  }
  if (segment.length) segments.push(segment);
  return segments;
}
