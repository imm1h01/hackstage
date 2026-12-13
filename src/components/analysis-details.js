import Link from "next/link";
import { ArrowDownRightIcon, ArrowUpRightIcon, MinusIcon } from "@phosphor-icons/react/ssr";
import { ActivityChart } from "./activity-chart";
import { displayValue, percent, readable } from "@/lib/intelligence-values";
import styles from "./manager-insights.module.css";

const shortDate = new Intl.DateTimeFormat("en", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
const count = new Intl.NumberFormat("en", { maximumFractionDigits: 0 });
const priorityOrder = { high: 0, medium: 1, low: 2 };
const kinds = { opportunity: "Opportunity", risk: "Risk", monitoring: "Monitoring", evidence: "Evidence check" };
const urgency = { soon: "Review soon", next_review: "Next review", routine: "Routine review" };

function DateLabel({ value }) {
  const date = Date.parse(value);
  return Number.isFinite(date) ? <time dateTime={value}>{shortDate.format(date)}</time> : null;
}

function signedPercentage(value) {
  return Number.isFinite(value) ? `${value > 0 ? "+" : ""}${displayValue(value, "%")}` : "Unavailable";
}

export function DataState({ result, href, empty = "No data returned." }) {
  const available = !result || ["ready", "available"].includes(result.status);
  return <p className="empty" role={available ? undefined : "status"}>
    {available ? empty : readable(result.reason) || "This analysis is currently unavailable."}
    {href && !available && <><br /><a className="text-link" href={href}>Retry</a></>}
  </p>;
}

export function Evidence({ rows }) {
  return !!rows?.length && <dl className={styles.evidence}>{rows.map((entry) => {
    let value = displayValue(entry.value);
    if (entry.unit === "fraction") value = percent(entry.value);
    else if (entry.unit === "score_0_to_100") value = displayValue(entry.value, "/100");
    else if (typeof entry.value === "boolean") value = entry.value ? "Yes" : "No";
    else if (typeof entry.value === "string") value = readable(entry.value);
    else if (entry.unit) value = `${value} ${readable(entry.unit)}`;
    return <div key={entry.metric + entry.reference_date + entry.source}>
      <dt>{readable(entry.metric)}{entry.reference_date && <small><DateLabel value={entry.reference_date} /></small>}</dt>
      <dd>{value}</dd>
    </div>;
  })}</dl>;
}

export function RecommendationDetails({ result, href }) {
  const data = result?.data;
  if (!data) return <DataState result={result} href={href} />;
  const actions = [...data.items].sort((a, b) => priorityOrder[a.priority] - priorityOrder[b.priority]);
  const displayed = new Set(actions.map((row) => row.recommendation_id));
  const additionalRisks = data.risks.filter((risk) => !displayed.has(risk.recommendation_id));
  const outlook = data.forecast_evidence;
  return <div className={styles.insightStack}>
    <p className={styles.context}>{data.window_days}-day analysis through <DateLabel value={data.as_of} /></p>
    {actions.length ? <ol className={styles.actions}>{actions.map((row) => <li key={row.recommendation_id}>
      <div className={styles.actionHeader}>
        <h3>{row.title}</h3>
        <span className={styles.priority} data-priority={row.priority}>{readable(row.priority)} priority</span>
      </div>
      <p>{row.suggested_action.instruction}</p>
      <p className={styles.context}>{[kinds[row.kind], urgency[row.urgency], row.time_horizon_days && `${row.time_horizon_days}-day window`].filter(Boolean).join(" · ")}</p>
      <details className={styles.details}>
        <summary>Why this action appeared</summary>
        {row.suggested_action.requires_validation && <p>Verify this signal against your own artist data before acting.</p>}
        <p>{row.rationale}</p>
        <Evidence rows={row.evidence} />
        {row.related_risks?.length > 0 && <p>Related risks · {row.related_risks.map(readable).join(", ")}</p>}
        {row.limitations.map((line) => <p key={line}>{line}</p>)}
      </details>
    </li>)}</ol> : <DataState empty="No actions matched this artist and priority filter." />}
    {additionalRisks.length > 0 && <section className={styles.risks} aria-labelledby="additional-risks">
      <h3 id="additional-risks">Other risks to review</h3>
      {additionalRisks.map((risk) => <details className={styles.details} key={risk.recommendation_id}>
        <summary>{risk.title} · {risk.priority} priority</summary>
        <Evidence rows={risk.evidence} />
      </details>)}
    </section>}
    <details className={styles.details}>
      <summary>Data, forecast and limitations</summary>
      <h3>Observed artist metrics</h3>
      <Evidence rows={data.observed_evidence} />
      <h3>Experimental forecast</h3>
      {outlook ? <>
        <p>{outlook.horizon_days}-day projected growth {signedPercentage(outlook.predicted_growth_pct)}
          {Number.isFinite(outlook.growth_lower_pct) && Number.isFinite(outlook.growth_upper_pct)
            && ` · ${outlook.interval_level}% model range ${signedPercentage(outlook.growth_lower_pct)} to ${signedPercentage(outlook.growth_upper_pct)}`}</p>
        <p>Model {readable(outlook.model_id) || "unavailable"}</p>
        {[...new Set([...outlook.reliability_warnings, ...outlook.limitations])].map((line) => <p key={line}>{readable(line)}</p>)}
      </> : <p>{readable(data.forecast_unavailable_reason) || "No forecast available."}</p>}
      <h3>Method and assumptions</h3>
      <p>{data.methodology_version}</p>
      <ul className={styles.limitations}>{[...new Set([...data.assumptions, ...data.limitations])].map((line) => <li key={line}>{line}</li>)}</ul>
    </details>
  </div>;
}

export function ForecastEvidence({ result, series, cutoff, source, href, brief = false, children }) {
  const data = result?.data;
  const forecast = data?.availability === "available" || data?.availability?.status === "available";
  const reason = data?.unavailable_reason ?? data?.availability?.reason ?? result?.reason;
  const model = data?.model_id ?? data?.model;
  const fallback = data?.model_selection ?? data;
  const method = forecast && <>
        <p>Experimental {data.horizon_days}-day forecast · Model {readable(model)}
          {data.ets_configuration && ` · ${data.ets_configuration}`}
          {fallback?.fallback_used && ` · Fallback ${readable(fallback.fallback_reason) || "used"}`}</p>
        {data.prediction_intervals?.available && <p>{data.prediction_intervals.nominal_level}% nominal prediction interval</p>}
        {data.prediction_interval_reason && <p>Prediction interval unavailable · {readable(data.prediction_interval_reason)}</p>}
        {data.data_quality && <p>Observed history {data.data_quality.observed_days} / {data.data_quality.history_days} days</p>}
        {[...new Set([data.interpretation, ...(data.warnings ?? []), ...(data.reliability?.reliability_warnings ?? []),
          ...(data.reliability?.validation_limitations ?? []), ...(data.limitations ?? [])].filter(Boolean))]
          .map((line) => <p key={line}>{readable(line)}</p>)}
  </>;
  return <>
    {brief && forecast && data.forecast_summary && <ForecastBrief data={data} />}
    {brief && result && !forecast && <DataState result={{ ...result, status: "unavailable", reason }} href={href} />}
    <ActivityChart points={series} cutoff={cutoff} title={source} source={source} />
    {brief ? (method || children) && <details className={styles.details}>
      <summary>Daily values and forecast method</summary>
      {children}
      {method}
    </details> : result && (forecast ? <div className="tool-note">{method}</div>
      : <DataState result={{ ...result, status: "unavailable", reason }} href={href} />)}
  </>;
}

function ForecastBrief({ data }) {
  const summary = data.forecast_summary;
  const baseline = data.historical_baseline;
  const growth = summary.expected_growth_pct;
  const hasRange = Number.isFinite(summary.growth_lower_pct) && Number.isFinite(summary.growth_upper_pct);
  const level = data.prediction_intervals?.nominal_level;
  const crossesZero = hasRange && summary.growth_lower_pct < 0 && summary.growth_upper_pct > 0;
  const DirectionIcon = growth > 0 ? ArrowUpRightIcon : growth < 0 ? ArrowDownRightIcon : MinusIcon;
  return <div className={styles.insightStack}>
    <p className={styles.context}><DateLabel value={data.forecast_start_date} /> – <DateLabel value={data.forecast_end_date} /> · Experimental forecast</p>
    <dl className={styles.metrics}>
      <div>
        <dt>Recent daily streams</dt>
        <dd><strong>{Number.isFinite(baseline?.mean_daily_value) ? count.format(baseline.mean_daily_value) : "Unavailable"}</strong>
          <small>Average over the {baseline?.days ?? 7} days through <DateLabel value={data.as_of} /></small>
        </dd>
      </div>
      <div>
        <dt>Projected daily streams</dt>
        <dd><strong>{Number.isFinite(summary.end_block_mean) ? count.format(summary.end_block_mean) : "Unavailable"}</strong>
          <small>Average over the final seven forecast days</small>
        </dd>
      </div>
      <div>
        <dt>Projected change</dt>
        <dd><strong>{Number.isFinite(growth) && <DirectionIcon size={20} aria-hidden="true" />}{signedPercentage(growth)}</strong>
          <small>Final forecast week vs. recent average</small>
        </dd>
      </div>
    </dl>
    <p className={styles.range}>
      {hasRange ? <>
        <strong>{level ? `${level}% model range` : "Model range"} · {signedPercentage(summary.growth_lower_pct)} to {signedPercentage(summary.growth_upper_pct)}</strong>
        <span>{crossesZero ? "The range includes both gains and declines." : "Use this range when comparing planning scenarios."}</span>
      </> : <strong>The forecast does not include a growth range.</strong>}
    </p>
  </div>;
}

export function SimilarityDetails({ data, comparison, artistId, path, mode, href }) {
  if (!data) return <DataState result={{ status: "unavailable", reason: "Similarity is unavailable." }} href={href} />;
  return <>
    <p className="tool-note">{data.methodology_version} · {data.window_days} days · {data.as_of}</p>
    <nav className="profile-actions" aria-label="Similarity mode">
      {["behavioral", "trajectory", "hybrid"].map((item) => <Link className={item === mode ? "primary-button" : "secondary-button"}
        key={item} prefetch={false} href={path({ mode: item })}>{readable(item)}</Link>)}
    </nav>
    <ul className="analysis-list">{data.items.map(({ artist, similarity }) => <li key={artist.artist.artist_id}>
      <strong><Link href={`/discover/${artist.artist.artist_id}`}>{artist.artist.name}</Link></strong>
      <p>Similarity {displayValue(similarity.overall_similarity, "/100")} · Feature coverage {percent(similarity.feature_coverage)}</p>
      {[...similarity.strongest_shared_characteristics, ...similarity.largest_observed_differences].map((item, index) =>
        <p key={item.name + index}>{item.explanation}</p>)}
      <Link className="text-link" prefetch={false} href={path({ mode, compare: artist.artist.artist_id })}>Compare evidence</Link>
    </li>)}</ul>
    {!data.items.length && <DataState empty="No eligible comparables for this mode." />}
    {comparison && <section><h3>Pair comparison</h3>{comparison.data ? <>
      <p>Similarity {displayValue(comparison.data.similarity.overall_similarity, "/100")}</p>
      <ul>{comparison.data.comparable_features.map((row) => <li key={row.name}>{row.explanation}</li>)}</ul>
    </> : <DataState result={comparison} href={href} />}</section>}
    <Link className="text-link" prefetch={false} href={`/compare?map=1&artist=${artistId}`}>Open behavioral PCA map</Link>
  </>;
}
