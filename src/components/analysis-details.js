import Link from "next/link";
import { ActivityChart } from "./activity-chart";
import { displayValue, percent, readable } from "@/lib/intelligence-values";

export function DataState({ result, href, empty = "No data returned." }) {
  const available = !result || ["ready", "available"].includes(result.status);
  return <p className="empty" role={available ? undefined : "status"}>
    {available ? empty : readable(result.reason) || "This analysis is currently unavailable."}
    {href && !available && <><br /><a className="text-link" href={href}>Retry</a></>}
  </p>;
}

export function Evidence({ rows }) {
  return !!rows?.length && <ul className="analysis-list">{rows.map((entry) =>
    <li key={entry.metric + entry.reference_date + entry.source}>
      {readable(entry.metric)} · {typeof entry.value === "number" ? displayValue(entry.value) : String(entry.value)} {readable(entry.unit)}
      {entry.reference_date && ` · ${entry.reference_date}`}
    </li>)}</ul>;
}

export function RecommendationDetails({ result, href }) {
  const data = result?.data;
  if (!data) return <DataState result={result} href={href} />;
  return <>
    <p className="tool-note">As of {data.as_of} · {data.window_days} days · {data.methodology_version}</p>
    <div className="overview-grid">
      <section><h3>Observed evidence</h3><Evidence rows={data.observed_evidence} /></section>
      <section><h3>Experimental forecast evidence</h3>
        {data.forecast_evidence ? <>
          <p>Projected {data.forecast_evidence.horizon_days}-day growth {displayValue(data.forecast_evidence.predicted_growth_pct, "%")} · {readable(data.forecast_evidence.model_id)}</p>
          <p>{data.forecast_evidence.interval_level}% interval {displayValue(data.forecast_evidence.growth_lower_pct, "%")} to {displayValue(data.forecast_evidence.growth_upper_pct, "%")}</p>
          {data.forecast_evidence.reliability_warnings.map((warning) => <p key={warning} className="tool-note">{readable(warning)}</p>)}
        </> : <p>{readable(data.forecast_unavailable_reason) || "Unavailable"}</p>}
      </section>
    </div>
    {!data.items.length && <DataState empty="No actions met the recommendation conditions." />}
    <ul className="analysis-list">{data.items.map((row) => <li key={row.recommendation_id}>
      <strong>{row.title}</strong> <span className="stage">{row.priority} priority</span>
      <p>{readable(row.category)} · {readable(row.urgency)} · {row.time_horizon_days} days</p>
      <p>{row.suggested_action.instruction}</p><p>{row.rationale}</p><Evidence rows={row.evidence} />
      {row.related_risks?.length > 0 && <p>Related risks {row.related_risks.map(readable).join(", ")}</p>}
      {row.limitations.map((line) => <small key={line}>{line}</small>)}
    </li>)}</ul>
    <h3>Risks</h3>
    {data.risks.length ? <ul className="analysis-list">{data.risks.map((row) => <li key={row.recommendation_id}>
      <strong>{row.title}</strong> <span className="stage">{row.priority}</span><Evidence rows={row.evidence} />
    </li>)}</ul> : <p className="tool-note">No risks met the rule conditions.</p>}
    <ul>{[...data.assumptions, ...data.limitations].map((line, index) => <li key={index}>{line}</li>)}</ul>
  </>;
}

export function ForecastEvidence({ result, series, cutoff, source, href }) {
  const data = result?.data;
  const forecast = data?.availability === "available" || data?.availability?.status === "available";
  const reason = data?.unavailable_reason ?? data?.availability?.reason ?? result?.reason;
  const model = data?.model_id ?? data?.model;
  const fallback = data?.model_selection ?? data;
  return <>
    <ActivityChart points={series} cutoff={cutoff} title={source} source={source} />
    {result && (!forecast ? <DataState result={{ ...result, status: "unavailable", reason }} href={href} />
      : <div className="tool-note">
        <p>Experimental {data.horizon_days}-day forecast · Model {readable(model)}
          {data.ets_configuration && ` · ${data.ets_configuration}`}
          {fallback?.fallback_used && ` · Fallback ${readable(fallback.fallback_reason) || "used"}`}</p>
        {data.prediction_intervals?.available && <p>{data.prediction_intervals.nominal_level}% nominal prediction interval</p>}
        {data.prediction_interval_reason && <p>Prediction interval unavailable · {readable(data.prediction_interval_reason)}</p>}
        {data.data_quality && <p>Observed history {data.data_quality.observed_days} / {data.data_quality.history_days} days</p>}
        {[...new Set([data.interpretation, ...(data.warnings ?? []), ...(data.reliability?.reliability_warnings ?? []),
          ...(data.reliability?.validation_limitations ?? []), ...(data.limitations ?? [])].filter(Boolean))]
          .map((line) => <p key={line}>{readable(line)}</p>)}
      </div>)}
  </>;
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
