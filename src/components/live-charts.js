import Link from "next/link";
import { ArrowDownRightIcon, ArrowUpRightIcon, MinusIcon, SparkleIcon } from "@phosphor-icons/react/ssr";
import { getScopeSummary } from "@/lib/music-charts/server";
import { SCOPES } from "@/lib/music-charts/config";
import { displayValue, readable } from "@/lib/intelligence-values";
import { DataState } from "./analysis-details";
import { ScopePreference } from "./market-preference";
import TrendRadar from "./trend-radar";
import styles from "./live-charts.module.css";

const timeFormat = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" });
const compact = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 });
const statusLabels = {
  live: "Live", stored: "Stored", stale: "Stale · last good data", failed: "Failed", not_configured: "Not configured", missing: "Not collected yet",
};
const signalLabels = {
  new_entry: "New entry", rank_climb: "Climbing", view_surge: "View surge", multi_source: "Multi-platform", local_only: "Local only",
};
const sourceShort = { apple: "Apple", deezer: "Deezer", youtube: "YouTube" };
const sourceNames = { apple: "Apple Music", deezer: "Deezer", youtube: "YouTube" };

// "Apple Music and Deezer" for the sources that feed the scores of a summary.
function scoredSourceList(summary) {
  const names = (summary?.scoredSources ?? ["apple", "deezer"]).map((id) => sourceNames[id] ?? id);
  return names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : names[0] ?? "";
}

export function discoverHref(name) {
  return `/discover?mode=real&q=${encodeURIComponent(name)}`;
}

function Time({ value }) {
  const time = Date.parse(value);
  return Number.isFinite(time) ? <time dateTime={value}>{timeFormat.format(time)} UTC</time> : null;
}

export function ScopeNav({ path, scope, query = {} }) {
  const href = (id) => `${path}?${new URLSearchParams(Object.entries({ ...query, scope: id }).filter(([, value]) => value != null && value !== ""))}`;
  return <nav className="discover-modes" aria-label="Chart market">
    {Object.values(SCOPES).map(({ id, label }) => <Link key={id} href={href(id)} aria-current={scope === id ? "page" : undefined}>{label}</Link>)}
  </nav>;
}

function chartLabel(chart) {
  return `${sourceShort[chart.source] ?? chart.source}${chart.region === "global" ? " Worldwide" : " " + chart.region.toUpperCase()}`;
}

function Movement({ entry }) {
  if (entry.isNewEntry) return <span className={styles.new}>New</span>;
  const change = entry.positionChange;
  if (!Number.isFinite(change)) return <span className={styles.flat} aria-label="No earlier observation">·</span>;
  const Icon = change > 0 ? ArrowUpRightIcon : change < 0 ? ArrowDownRightIcon : MinusIcon;
  return <span className={styles.move} data-direction={Math.sign(change)} aria-label={change ? `${change > 0 ? "Up" : "Down"} ${Math.abs(change)} places` : "Unchanged"}>
    <Icon size={13} weight="bold" aria-hidden="true" />{change ? Math.abs(change) : ""}
  </span>;
}

export function SourceStatus({ summary }) {
  const sources = summary.sources ?? [];
  if (!sources.length) return null;
  return <section className="panel" aria-labelledby={`sources-${summary.scope}`}>
    <header className={styles.heading}><div><h2 id={`sources-${summary.scope}`}>Data sources</h2>
      <p>Observed public chart positions. {summary.asOf ? <>Latest collection <Time value={summary.asOf} />.</> : "No collection has completed yet."}</p></div>
    </header>
    <ul className={styles.sources}>{sources.map((source) => <li key={source.target} data-status={source.status}>
      <strong>{source.sourceLabel} · {source.regionLabel}</strong>
      <span className={styles.badge} data-status={source.status}>{statusLabels[source.status] ?? readable(source.status)}</span>
      <small>{source.fetchedAt ? <>{displayValue(source.entryCount)} entries · <Time value={source.fetchedAt} /></> : source.chart}</small>
      {source.scored === false && <small>Shown as published, not used in scores</small>}
      {source.error && <small className={styles.error}>{source.error.message}</small>}
    </li>)}</ul>
    {sources.some((source) => source.scored === false) && <p className={styles.note}>
      YouTube charts are shown as published and kept for at most 30 days. YouTube&apos;s API policies forbid derived metrics without Google&apos;s approval, so they do not feed the scores.
    </p>}
    {summary.store && !summary.store.durable && <p className={styles.note}>This deployment stores charts in temporary storage. Configure Firebase storage to keep history between runs.</p>}
  </section>;
}

function Signals({ item }) {
  const signals = item.signals.filter((signal) => signal !== "local_only" || item.nicheEmergent);
  return signals.length ? <span className={styles.signals}>{signals.map((signal) => <span key={signal} data-signal={signal}>{signalLabels[signal] ?? readable(signal)}</span>)}</span> : null;
}

function Presence({ item }) {
  return <span className={styles.presence}>{item.charts.slice(0, 4).map((chart) => <span key={chart.target}>
    {chartLabel(chart)} #{chart.bestPosition}{chart.isNewEntry ? " new" : Number.isFinite(chart.positionChange) && chart.positionChange ? ` ${chart.positionChange > 0 ? "▲" : "▼"}${Math.abs(chart.positionChange)}` : ""}
  </span>)}{item.charts.length > 4 && <span>+{item.charts.length - 4}</span>}</span>;
}

const columns = {
  leaders: [["leaderScore", "Leader"], ["growthScore", "Growth"]],
  emerging: [["emergingScore", "Emerging"], ["growthScore", "Growth"], ["leaderScore", "Leader"]],
  breakout: [["breakoutScore", "Breakout"], ["leaderScore", "Leader"], ["growthScore", "Growth"]],
};

export function ArtistScores({ items, ranking, empty }) {
  if (!items.length) return <DataState empty={empty} />;
  return <div className="tool-table" tabIndex={0}><table className={styles.table}>
    <thead><tr><th scope="col">#</th><th scope="col">Artist</th>{columns[ranking].map(([, label]) => <th scope="col" key={label}>{label}</th>)}<th scope="col">Charts</th></tr></thead>
    <tbody>{items.map((item) => <tr key={item.artistId}>
      <td>{item.rank}</td>
      <th scope="row"><Link className={styles.artist} href={discoverHref(item.artistName)}>{item.artistName}</Link>
        {item.genres.length > 0 && <small>{item.genres.slice(0, 2).join(" · ")}</small>}<Signals item={item} /></th>
      {columns[ranking].map(([key]) => <td key={key} className={key === columns[ranking][0][0] ? styles.primaryScore : undefined}>{displayValue(item[key])}</td>)}
      <td><Presence item={item} /></td>
    </tr>)}</tbody>
  </table></div>;
}

export function ChartList({ chart, limit = 10 }) {
  return <section className={styles.chart} aria-label={`${chart.sourceLabel} ${chart.regionLabel}`}>
    <header><h3>{chart.sourceLabel} · {chart.regionLabel}</h3><small>{chart.chart} · <Time value={chart.fetchedAt} /></small></header>
    <ol>{chart.entries.slice(0, limit).map((entry) => <li key={entry.chartPosition + entry.songTitle}>
      <span className={styles.position}>{entry.chartPosition}</span>
      <Movement entry={entry} />
      <span className={styles.track}><strong>{entry.url ? <a href={entry.url} target="_blank" rel="noopener noreferrer">{entry.songTitle}</a> : entry.songTitle}</strong>
        <Link href={discoverHref(entry.artistName)}>{entry.artistCredit ?? entry.artistName}</Link></span>
      {Number.isFinite(entry.viewCount) && <small className={styles.metric}>{compact.format(entry.viewCount)} views</small>}
    </li>)}</ol>
  </section>;
}

export function Methodology({ summary }) {
  const method = summary.methodology;
  if (!method) return null;
  return <details className={styles.details}><summary>How the scores work · {method.version}</summary>
    <dl>{[["Leader score", method.leaderScore], ["Growth score", method.growthScore], ["Emerging score", method.emergingScore],
      ["Breakout index", method.breakoutScore], ["Niche emergent", method.nicheEmergent], ["Artist matching", method.identity],
      ["Genre categories", method.genres], ["YouTube data", method.youtube]]
      .filter(([, text]) => text).map(([term, text]) => <div key={term}><dt>{term}</dt><dd>{text}</dd></div>)}</dl>
  </details>;
}

function Unavailable({ summary, href }) {
  return <section className="panel"><h2>No chart data yet</h2>
    <p className={styles.note}>{summary.message ?? "Run the collector to store the first Apple Music, Deezer and YouTube charts."}</p>
    <p className={styles.note}>Run <code>npm run charts:collect</code> locally, or let the scheduled job call <code>/api/cron/collect-charts</code>.</p>
    <a className="text-link" href={href}>Retry</a>
  </section>;
}

function Intro({ title, children, summary }) {
  return <header className="page-intro"><div><p className="eyebrow">LIVE CHART INTELLIGENCE</p><h1>{title}</h1><p>{children}</p></div>
    {summary?.asOf && <span className="demo-label"><i /> Observed · <Time value={summary.asOf} /></span>}
  </header>;
}

export async function LiveTrendRadar({ scope }) {
  const summary = await getScopeSummary(scope);
  const available = summary.status === "available";
  return <div className={styles.page}>
    <Intro title="Trend Radar" summary={summary}>Genres, rising artists and local breakouts from the {scoredSourceList(summary)} charts.</Intro>
    <ScopePreference />
    <ScopeNav path="/radar" scope={scope} />
    {!available ? <Unavailable summary={summary} href={`/radar?scope=${scope}`} /> : <>
      <TrendRadar genres={summary.genres.items} scopeLabel={summary.label} />
      <div className={styles.grid}>
        <section className="panel" aria-labelledby="emerging-title">
          <header className={styles.heading}><div><h2 id="emerging-title"><SparkleIcon size={18} aria-hidden="true" /> Emerging artists</h2>
            <p>Chart movement since about 24 hours earlier, discounted for artists who already lead the charts.</p></div></header>
          <ArtistScores items={summary.emerging.slice(0, 12)} ranking="emerging"
            empty="Growth needs a second collection at least 6 hours after the first." />
        </section>
        <section className="panel" aria-labelledby="breakout-title">
          <header className={styles.heading}><div><h2 id="breakout-title">Breakout index</h2>
            <p>0.6 × leader score + 0.4 × growth score. A heuristic of observed strength and movement, not a forecast.</p></div></header>
          <ArtistScores items={summary.breakout.slice(0, 12)} ranking="breakout" empty="The breakout index needs a measured growth score." />
        </section>
      </div>
      {summary.local && <section className="panel" aria-labelledby="niche-title">
        <header className={styles.heading}><div><h2 id="niche-title">Niche emergent · {summary.label}</h2>
          <p>Rising artists who chart only in this market, with no position in the worldwide chart or in other markets&apos; charts.</p></div></header>
        <ArtistScores items={summary.niche.slice(0, 12)} ranking="emerging" empty="No local-only risers in the latest collection." />
      </section>}
      <section className="panel" aria-labelledby="leaders-title">
        <header className={styles.heading}><div><h2 id="leaders-title">Chart leaders · {summary.label}</h2>
          <p>Position strength across {displayValue(summary.coverage.availableCharts)} of {displayValue(summary.coverage.configuredCharts)} charts.</p></div></header>
        <ArtistScores items={summary.leaders.slice(0, 15)} ranking="leaders" empty="No chart positions are stored." />
      </section>
      <SourceStatus summary={summary} />
      <Methodology summary={summary} />
    </>}
  </div>;
}

export async function LiveMarketCharts({ scope }) {
  const summary = await getScopeSummary(scope);
  const available = summary.status === "available";
  return <div className={styles.page}>
    <Intro title="Popular music by market" summary={summary}>
      Current Apple Music, Deezer and YouTube charts. {scoredSourceList(summary)} show movement since the previous day.
    </Intro>
    <ScopePreference />
    <ScopeNav path="/market" scope={scope} />
    {!available ? <Unavailable summary={summary} href={`/market?scope=${scope}`} /> : <>
      <div className={styles.charts}>{summary.charts.map((chart) => <ChartList key={chart.target} chart={chart} limit={15} />)}</div>
      <section className="panel" aria-labelledby="market-leaders">
        <header className={styles.heading}><div><h2 id="market-leaders">Leaders across these charts</h2>
          <p>Artists ranked by their best position in each chart, averaged over the charts available for {summary.label}.</p></div></header>
        <ArtistScores items={summary.leaders.slice(0, 20)} ranking="leaders" empty="No chart positions are stored." />
      </section>
      <SourceStatus summary={summary} />
      <Methodology summary={summary} />
    </>}
  </div>;
}

export async function LiveChartsOverview() {
  const [global, romania] = await Promise.all([getScopeSummary("global"), getScopeSummary("ro")]);
  const available = global.status === "available" || romania.status === "available";
  if (!available) return <Unavailable summary={global} href="/dashboard" />;
  const collected = [...global.sources, ...romania.sources].filter((source, index, all) =>
    ["live", "stored", "stale"].includes(source.status) && all.findIndex((item) => item.target === source.target) === index);
  const liveCharts = collected.length;
  const youtube = collected.find((source) => source.source === "youtube");
  return <>
    <dl className={styles.metrics}>
      <div><dt>Charts collected</dt><dd>{displayValue(liveCharts)}</dd></div>
      <div><dt>Artists in the global mix</dt><dd>{displayValue(global.coverage.artists)}</dd></div>
      <div><dt>Artists in Romanian charts</dt><dd>{displayValue(romania.coverage.artists)}</dd></div>
      <div><dt>Local-only risers in Romania</dt><dd>{displayValue(romania.niche.length)}</dd></div>
    </dl>
    <div className={styles.grid}>
      <section className="panel" aria-labelledby="overview-leaders">
        <header className={styles.heading}><div><h2 id="overview-leaders">Global leaders</h2><p>Strongest positions across the global mix.</p></div>
          <Link className="text-link" href="/radar?scope=global">Open Trend Radar <ArrowUpRightIcon size={14} aria-hidden="true" /></Link></header>
        <ArtistScores items={global.leaders.slice(0, 5)} ranking="leaders" empty="No global chart positions are stored." />
      </section>
      <section className="panel" aria-labelledby="overview-emerging">
        <header className={styles.heading}><div><h2 id="overview-emerging">Emerging in Romania</h2><p>Fastest risers in the Romanian charts.</p></div>
          <Link className="text-link" href="/radar?scope=ro">See Romania <ArrowUpRightIcon size={14} aria-hidden="true" /></Link></header>
        <ArtistScores items={romania.emerging.slice(0, 5)} ranking="emerging"
          empty="Growth needs a second collection at least 6 hours after the first." />
      </section>
    </div>
    <p className={styles.note}>Latest collection {global.asOf ? <Time value={global.asOf} /> : "unavailable"} · Sources: Apple Music RSS, Deezer Charts playlists{youtube ? `, YouTube Data API${youtube.scored ? "" : " (shown, not scored)"}` : ""}.</p>
  </>;
}
