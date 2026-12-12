import { chartSegments } from "@/lib/forecast-chart";

const integer = new Intl.NumberFormat("en", { maximumFractionDigits: 0 });

export function ActivityChart({ points, cutoff, title, source }) {
  const values = points.flatMap(({ actual, predicted, upperBound }) => [actual, predicted, upperBound]).filter(Number.isFinite);
  if (!values.length) return <p className="empty">No measured values are available for this period.</p>;
  const times = points.map(({ date }) => Date.parse(date));
  const first = times[0];
  const timeRange = (times.at(-1) - first) || 86_400_000;
  const max = Math.max(1, ...values);
  const x = (date) => 70 + 680 * ((Date.parse(date) - first) / timeRange);
  const y = (value) => 223 - 198 * (value / max);
  const line = (segment, key) => segment.map((point) => `${x(point.date)},${y(point[key])}`).join(" ");
  const lineSeries = (key, color) => chartSegments(points, key).map((segment) => segment.length === 1
    ? <circle key={segment[0].date} cx={x(segment[0].date)} cy={y(segment[0][key])} r="3" fill={color} />
    : <polyline key={segment[0].date} points={line(segment, key)} fill="none" stroke={color} strokeWidth="2.5"
      strokeDasharray={key === "predicted" ? "7 5" : undefined} />);
  const showCutoff = cutoff && Date.parse(cutoff) >= first && Date.parse(cutoff) < times.at(-1);
  return <figure className="activity-figure">
    <svg viewBox="0 0 770 255" role="img" aria-label={title}>
      {[0, 0.25, 0.5, 0.75, 1].map((fraction) => <g key={fraction}>
        <line x1="70" x2="750" y1={y(max * fraction)} y2={y(max * fraction)} stroke="currentColor" opacity=".16" />
        <text x="62" y={y(max * fraction) + 4} textAnchor="end" fill="currentColor" fontSize="11">{integer.format(max * fraction)}</text>
      </g>)}
      {chartSegments(points, "lowerBound", "upperBound").map((segment) => <polygon key={segment[0].date}
        points={`${line(segment, "upperBound")} ${line([...segment].reverse(), "lowerBound")}`} fill="#9672ed" opacity=".28" />)}
      {showCutoff && <line x1={x(cutoff)} x2={x(cutoff)} y1="25" y2="223" stroke="currentColor" strokeDasharray="3 4" opacity=".65" />}
      {lineSeries("actual", "#507128")}
      {lineSeries("predicted", "#7049b5")}
      <text x="70" y="245" fill="currentColor" fontSize="11">{points[0].date}</text>
      <text x="750" y="245" textAnchor="end" fill="currentColor" fontSize="11">{points.at(-1).date}</text>
    </svg>
    <figcaption>{source} · Solid line for observations{points.some((point) => point.predicted !== null) && " · Dashed line for experimental forecasts"}
      {points.some((point) => point.lowerBound !== null && point.upperBound !== null) && " · Shaded prediction interval"}
      {cutoff && ` · Cutoff ${cutoff}`}</figcaption>
  </figure>;
}
