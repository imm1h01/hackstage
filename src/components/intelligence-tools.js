import Link from "next/link";
import { ArrowUpRightIcon } from "@phosphor-icons/react/ssr";
import { displayValue, percent, readable } from "@/lib/intelligence-values";
import { ActivityChart } from "./activity-chart";
import { DataState, ForecastEvidence, RecommendationDetails } from "./analysis-details";
import { SelectedArtist } from "./artist-selection";
import styles from "./manager-insights.module.css";

export function ToolHeader({ title, description, demo, label }) {
  return <header className="page-intro"><div><p className="eyebrow">{label ?? "BREAKOUT INTELLIGENCE"}</p><h1>{title}</h1><p>{description}</p></div>
    {demo && <span className="demo-label"><i /> Synthetic music intelligence</span>}
  </header>;
}

function ArtistLink({ row }) {
  return <Link className="text-link" href={`/discover/${encodeURIComponent(row.id)}`}>{row.name}<ArrowUpRightIcon size={14} /></Link>;
}

function Table({ headers, children }) {
  return <div className="tool-table" tabIndex={0}><table><thead><tr>{headers.map((header) => <th key={header} scope="col">{header}</th>)}</tr></thead><tbody>{children}</tbody></table></div>;
}

export function Rankings({ data }) {
  return <>
    <ToolHeader title="Artist rankings" description="Explore standout artists by Breakout and momentum. Breakout is a descriptive heuristic scored out of 100." demo />
    <div className="tools-stack">
      {[["breakout", "Breakout potential"], ["momentum", "Momentum"], ["predictive", "Predictive discovery · 14 days"]].map(([key, title]) => {
        const result = data[key];
        return <section className="panel" key={key}><h2>{title}</h2>
          {key === "predictive" && <p className="tool-note">Ranked by experimental projected growth in simulated daily streams.</p>}
          {!result ? <Link className="secondary-button" prefetch={false} href="/rankings?predictive=1">Load predictive ranking</Link>
            : result.rows.length ? <Table headers={["Rank", "Artist", "Genre", key === "predictive" ? "Projected growth" : "Score", "As of"]}>
              {result.rows.map((row) => <tr key={row.id}><td>{displayValue(row.rank)}</td><td><ArtistLink row={row} /></td>
                <td>{displayValue(row.genre)}</td><td><strong>{displayValue(row.rankingScore, key === "predictive" ? "%" : "/100")}</strong>
                  {row.explanation && <details><summary>Evidence</summary><p>{row.explanation}</p></details>}</td><td>{displayValue(row.as_of)}</td>
              </tr>)}
            </Table> : <DataState result={result} href={key === "predictive" ? "/rankings?predictive=1" : "/rankings"} />}
        </section>;
      })}
    </div>
  </>;
}

function CohortTable({ result, countries }) {
  return result.data?.items.length ? <Table headers={[countries ? "Artist country" : "Genre", "Artists", "Opportunity", "Aggregate growth", "Median artist growth", "Growth breadth", "HHI"]}>
    {result.data.items.map((row) => <tr key={row.cohort}>
      <th scope="row">{countries ? row.cohort : <Link className="text-link" prefetch={false} href={`/market?genre=${encodeURIComponent(row.cohort)}`}>{row.cohort}</Link>}</th>
      <td>{row.artist_count}</td><td>{displayValue(row.opportunity_score?.final_score, "/100")}</td>
      <td>{displayValue(row.aggregate_growth_pct, "%")}</td><td>{displayValue(row.artist_growth_pct.median, "%")}</td>
      <td>{percent(row.positive_growth_breadth)}</td><td>{displayValue(row.catalog_concentration.hhi)}</td>
    </tr>)}
  </Table> : <DataState result={result} href="/market" />;
}

export function Market({ data }) {
  const genre = data.detail?.data?.item;
  const trend = data.trends.data;
  return <>
    <ToolHeader title="Market Opportunity Radar" description="Compare genre opportunities within the fictional catalog and inspect the underlying activity." demo />
    <div className="tools-stack">
      {data.detail && <section className="panel"><h2>{genre?.cohort ?? "Genre detail"}</h2>
        {genre ? <>
          <p>As of {data.detail.data.as_of} · {data.detail.data.window_days}-day window · Catalog coverage {percent(genre.observation_coverage)}</p>
          <div className="profile-metrics">
            <span><strong>{displayValue(genre.opportunity_score?.final_score, "/100")}</strong>Relative opportunity</span>
            <span><strong>{displayValue(genre.aggregate_growth_pct, "%")}</strong>Comparable aggregate growth</span>
            <span><strong>{displayValue(genre.artist_growth_pct.median, "%")}</strong>Median artist growth</span>
            <span><strong>{genre.growing_artists} / {genre.artist_count}</strong>Growing artists</span>
            <span><strong>{percent(genre.catalog_concentration.top_artist_share)}</strong>Largest artist share</span>
          </div>
          <ul className="analysis-list">{genre.signals.map((row) => <li key={row.category}><strong>{readable(row.category)}</strong> · {row.kind}
            <p>{Object.entries(row.evidence).map(([name, value]) => `${readable(name)} ${displayValue(value)}`).join(" · ")}</p></li>)}</ul>
          <Link className="primary-button" href={`/discover?mode=synthetic&genre=${encodeURIComponent(genre.cohort)}`}>Discover {genre.cohort} artists</Link>
        </> : <DataState result={data.detail} href="/market" />}
      </section>}
      <section className="panel"><h2>Observed activity {genre && `· ${genre.cohort}`}</h2>
        {trend ? <ActivityChart cutoff={trend.as_of} title="Observed synthetic streams" source="Synthetic streams per day"
          points={trend.points.map(({ date, observed_streams }) => ({ date, actual: observed_streams, predicted: null, lowerBound: null, upperBound: null }))} />
          : <DataState result={data.trends} href="/market" />}</section>
      <section className="panel"><h2>Leading genre opportunities</h2><CohortTable result={data.opportunities} /></section>
      <section className="panel"><h2>Genre cohorts</h2><CohortTable result={data.genres} /></section>
      <section className="panel"><h2>Artist countries</h2><p className="tool-note">Groups use each artist’s country in the catalog.</p>
        <CohortTable result={data.countries} countries /></section>
    </div>
  </>;
}

function ChooseArtist({ artists, action, selected, submitLabel, children }) {
  return <form action={action} className="panel tool-form artist-tool-form">
    <label className="artist-tool-choice">Select an artist
    <select name="artist" id="tool-artist" required defaultValue={selected ?? ""}>
      <option value="" disabled>Choose an artist</option>
      {artists.map(({ id, name }) => <option value={id} key={id}>{name}</option>)}
    </select></label>
    {children}
    <button className="primary-button" type="submit">{submitLabel}</button>
    {!artists.length && <DataState result={{ status: "unavailable", reason: "The artist catalog could not be loaded." }} href={action} />}
  </form>;
}

export function Compare({ artists, selected, rows, result, map, demo }) {
  const ready = rows.length >= 2 && rows.length === selected.length;
  const metrics = [
    ["Breakout score", (row) => row.breakout_score], ["Momentum", (row) => row.metrics.momentum],
    ["Acceleration", (row) => row.metrics.acceleration], ["Consistency", (row) => row.metrics.consistency],
  ];
  const plot = map?.data;
  const coordinates = plot?.items ?? [];
  const bound = (key) => Math.max(0.01, ...coordinates.map((point) => Math.abs(point[key])));
  const x = bound("x");
  const y = bound("y");
  return <>
    <ToolHeader title="Compare artists" description="Compare two to five artists over the same analysis window." demo={demo} />
    <form action="/compare" className="panel tool-form tool-form--wide">
      {Array.from({ length: 5 }, (_, index) => (
        <label key={index}>Artist {index + 1}<select name="artist" defaultValue={selected[index] ?? ""} required={index < 2}>
          <option value="">Select an artist</option>{artists.map(({ id, name }) => <option value={id} key={id}>{name}</option>)}
        </select></label>
      ))}
      <button className="primary-button" type="submit">Compare selected</button>
    </form>
    <section className="panel tool-result"><h2>Comparison</h2>
      {!ready ? <DataState result={result} href="/compare" empty="Choose at least two distinct artists available in the catalog." /> : <>
        <p className="tool-note">{result.data.window_days} days ending {result.data.as_of}</p>
        <Table headers={["Metric", ...rows.map(({ name }) => name)]}>
          <tr><th scope="row">Genre</th>{rows.map((artist) => <td key={artist.id}>{displayValue(artist.genre)}</td>)}</tr>
          <tr><th scope="row">Country</th>{rows.map((artist) => <td key={artist.id}>{displayValue(artist.country)}</td>)}</tr>
          {metrics.map(([label, read]) => <tr key={label}><th scope="row">{label}</th>{rows.map((artist) => (
            <td key={artist.id}>{displayValue(read(artist), "/100")}</td>
          ))}</tr>)}
        </Table>
      </>}
    </section>
    <section className="panel tool-result"><h2>Behavioral PCA map</h2>
      {!map ? <Link className="secondary-button" prefetch={false} href={`/compare?${new URLSearchParams([["map", "1"], ...selected.map((id) => ["artist", id])])}`}>Load map</Link>
        : coordinates.length ? <>
          <p className="tool-note">Two principal components of synthetic behavioral data · Explained variance {plot.explained_variance_ratio.map(percent).join(" and ")}</p>
          <figure className="activity-figure"><svg viewBox="0 0 640 330" role="group" aria-label="Behavioral PCA scatter plot">
            <path d="M30 165H610M320 25V305" stroke="currentColor" opacity=".25" />
            {coordinates.map((point) => <a key={point.artist.artist_id} href={`/discover/${point.artist.artist_id}`} aria-label={point.artist.name}>
              <circle cx={320 + 285 * point.x / x} cy={165 - 138 * point.y / y} r={selected.includes(point.artist.artist_id) ? 7 : 4} fill="var(--chart-observed)">
                <title>{point.artist.name}</title></circle></a>)}
          </svg></figure>
        </> : <DataState result={map} href="/compare?map=1" empty={readable(plot?.unavailable_reason) || "No eligible map points."} />}
    </section>
  </>;
}

export function Forecast({ artists, selected, history, forecast, points, cutoff, horizon, interval, context }) {
  const name = artists.find(({ id }) => id === selected)?.name;
  const href = `/forecast?${new URLSearchParams({ artist: selected ?? "", horizon, interval, ...(cutoff ? { asOf: cutoff } : {}) })}`;
  return <>
    <ToolHeader title="Forecast explorer" description="Compare an artist’s recent streams with projected activity over the next 7, 14 or 30 days." demo />
    {context && <SelectedArtist context={context} />}
    <ChooseArtist artists={artists} selected={selected} action="/forecast" submitLabel="View forecast">
      <label>Forecast period <select name="horizon" defaultValue={horizon}>{[7, 14, 30].map((days) => <option key={days} value={days}>{days} days</option>)}</select></label>
      <label>Prediction range <select name="interval" defaultValue={interval}><option value="80">80% (narrower)</option><option value="95">95% (wider)</option></select></label>
      <label>Include data through <input type="date" name="asOf" defaultValue={cutoff ?? ""} /></label>
    </ChooseArtist>
    {selected && <section className={`panel tool-result ${styles.results}`} aria-labelledby="outlook-title">
      <header className={styles.resultHeader}>
        <h2 id="outlook-title">{horizon}-day outlook{name && ` · ${name}`}</h2>
        <Link className="text-link" href={`/discover/${selected}${cutoff ? `?asOf=${cutoff}` : ""}`}>Artist profile <ArrowUpRightIcon size={16} aria-hidden="true" /></Link>
      </header>
      {history && history.status !== "ready" && <DataState result={history} href={href} />}
      <ForecastEvidence result={forecast} series={points} cutoff={cutoff} source="Synthetic streams per day" href={href} brief>
        {!!points.length && <Table headers={["Date", "Observed", "Projected", "Range low", "Range high"]}>
          {points.map((row) => <tr key={row.date}><th scope="row">{row.date}</th><td>{displayValue(row.actual)}</td><td>{displayValue(row.predicted)}</td>
            <td>{displayValue(row.lowerBound)}</td><td>{displayValue(row.upperBound)}</td></tr>)}
        </Table>}
      </ForecastEvidence>
    </section>}
  </>;
}

export function Recommendations({ artists, selected, result, context, priority }) {
  const name = artists.find(({ id }) => id === selected)?.name;
  const href = `/recommendations?${new URLSearchParams({ artist: selected ?? "", ...(priority ? { priority } : {}),
    ...(context?.asOf ? { asOf: context.asOf } : {}) })}`;
  return <>
    <ToolHeader title="Recommendations" description="See what to review first for an artist and which signals need a closer look." demo />
    {context && <SelectedArtist context={context} />}
    <ChooseArtist artists={artists} selected={selected} action="/recommendations" submitLabel="View actions">
      {context?.asOf && <input type="hidden" name="asOf" value={context.asOf} />}
      <label>Priority <select name="priority" defaultValue={priority ?? ""}>
        <option value="">All priorities</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option></select></label>
    </ChooseArtist>
    {selected && <section className={`panel tool-result ${styles.results}`} aria-labelledby="actions-title">
      <h2 id="actions-title">Suggested actions{name && ` · ${name}`}</h2>
      <RecommendationDetails result={result} href={href} />
      <div><Link className="secondary-button" prefetch={false} href={`/studio?artist=${selected}${context?.asOf ? `&asOf=${context.asOf}` : ""}`}>Open artist in AI Studio <ArrowUpRightIcon size={16} aria-hidden="true" /></Link></div>
    </section>}
  </>;
}
