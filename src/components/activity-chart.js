import { useId } from "react";
import { chartSegments } from "@/lib/forecast-chart";
import styles from "./activity-chart.module.css";

const quantity = new Intl.NumberFormat("en", { maximumFractionDigits: 0 });
const scaled = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 });
const dayFormat = new Intl.DateTimeFormat("en", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
const timeFormat = new Intl.DateTimeFormat("en", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: "UTC", timeZoneName: "short" });
// Daily series carry dates; series with one point per collection carry full timestamps and show the time.
const chartDate = { format: (value) => (new Date(value).getUTCHours() || new Date(value).getUTCMinutes() ? timeFormat : dayFormat).format(value) };

export function ActivityChart({ points, cutoff, title, source, fillObserved = false, modelled = false }) {
  const fillId = useId();
  const values = points.flatMap(({ actual, predicted, upperBound }) => [actual, predicted, upperBound]).filter(Number.isFinite);
  if (!values.length) return <p className="empty" role="status">No measured values are available for this period.</p>;
  const times = points.map(({ date }) => Date.parse(date));
  const first = times[0];
  const timeRange = (times.at(-1) - first) || 86_400_000;
  const max = Math.max(1, ...values);
  const x = (date) => 3 + 674 * ((Date.parse(date) - first) / timeRange);
  const y = (value) => 217 - 214 * (value / max);
  const line = (segment, key) => segment.map((point) => `${x(point.date)},${y(point[key])}`).join(" ");
  const lineSeries = (key, className) => chartSegments(points, key).map((segment) => segment.length === 1
    ? <circle className={className} key={segment[0].date} cx={x(segment[0].date)} cy={y(segment[0][key])} r="3" fill="currentColor" />
    : <polyline className={className} key={segment[0].date} points={line(segment, key)} fill="none" stroke="currentColor" strokeWidth="2.5"
      strokeLinecap="round" strokeLinejoin="round" vectorEffect="non-scaling-stroke" strokeDasharray={key === "predicted" ? "7 5" : undefined} />);
  const ticks = [1, .75, .5, .25, 0];
  const bands = chartSegments(points, "lowerBound", "upperBound");
  const forecast = points.some((point) => Number.isFinite(point.predicted));
  const last = points.findLast((point) => Number.isFinite(point.actual));
  const firstObserved = points.find((point) => Number.isFinite(point.actual));
  const trend = firstObserved && firstObserved !== last
    ? ` ${modelled ? "Modelled" : "Observed"} values went from ${quantity.format(firstObserved.actual)} to ${quantity.format(last.actual)}.` : "";
  const showCutoff = cutoff && Date.parse(cutoff) >= first && Date.parse(cutoff) < times.at(-1);
  return <figure className={styles.figure}>
    <div className={styles.chart}>
      <div className={styles.scale} aria-hidden="true">{ticks.map((fraction) => <span key={fraction}>{scaled.format(max * fraction)}</span>)}</div>
      <svg className={styles.graphic} viewBox="0 0 680 220" preserveAspectRatio="none" role="img" aria-label={`${title}.${trend}`}>
        {fillObserved && <defs><linearGradient id={fillId} x2="0" y2="100%">
          <stop offset="0%" stopColor="currentColor" stopOpacity=".34" />
          <stop offset="100%" stopColor="currentColor" stopOpacity=".025" />
        </linearGradient></defs>}
        {ticks.map((fraction) => <line key={fraction} x1="3" x2="677" y1={y(max * fraction)} y2={y(max * fraction)}
          className={styles.grid} vectorEffect="non-scaling-stroke" />)}
        {bands.map((segment) => <polygon key={segment[0].date}
          points={`${line(segment, "upperBound")} ${line([...segment].reverse(), "lowerBound")}`} className={styles.band} />)}
        {showCutoff && <line x1={x(cutoff)} x2={x(cutoff)} y1="3" y2="217" stroke="currentColor" strokeDasharray="3 4" opacity=".65" vectorEffect="non-scaling-stroke" />}
        {fillObserved && chartSegments(points, "actual").filter((segment) => segment.length > 1).map((segment) =>
          <polygon key={segment[0].date} points={`${x(segment[0].date)},217 ${line(segment, "actual")} ${x(segment.at(-1).date)},217`} fill={`url(#${fillId})`} />)}
        {lineSeries("actual", styles.observed)}
        {lineSeries("predicted", styles.forecast)}
      </svg>
      <div className={styles.dates}>
        <time dateTime={points[0].date}>{chartDate.format(first)}</time>
        {points.length > 1 && <time dateTime={points.at(-1).date}>{chartDate.format(times.at(-1))}</time>}
      </div>
    </div>
    <figcaption className={styles.caption}>
      {source && <span>{source}</span>}
      {last && <span className={styles.observedKey}>{modelled ? "Modelled baseline" : "Observed"} <strong>{quantity.format(last.actual)}</strong> on <time dateTime={last.date}>{chartDate.format(Date.parse(last.date))}</time></span>}
      {forecast && <span className={styles.forecastKey}>{modelled ? "Scenario projection (dashed)" : "Experimental forecast (dashed)"}</span>}
      {bands.length > 0 && <span className={styles.bandKey}>{modelled ? "Scenario interval (shaded)" : "Prediction interval (shaded)"}</span>}
      {cutoff && <span>Cutoff <time dateTime={cutoff}>{cutoff}</time></span>}
    </figcaption>
  </figure>;
}
