import Link from "next/link";
import { ArrowDownRightIcon, ArrowUpRightIcon, MinusIcon, SparkleIcon } from "@phosphor-icons/react/ssr";
import { chartSources, getScopeSummary } from "@/lib/music-charts/server";
import { positionScore } from "@/lib/music-charts/scoring";
import { displayValue, readable } from "@/lib/intelligence-values";
import { DataState } from "./analysis-details";
import { ScopeSelector } from "./market-preference";
import TrendRadar from "./trend-radar";
import styles from "./live-charts.module.css";

const timeFormat = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" });
const signalLabels = {
  new_entry: "New entry", rank_climb: "Climbing", view_surge: "View surge", multi_source: "On several charts", local_only: "Local only",
};
// How the chart scores work, worded for the product. The API returns the full methodology with its sources.
const methodology = [
  ["Leader score", "Average over the market's charts of 100 × (1 − ln(best position) / ln(chart size + 1)). A chart where the artist is absent counts as 0."],
  ["Growth score", "100 × (M_now − M_base) / M_now, clipped to 0–100, where M is the play proxy 1 / position and the baseline is the collection closest to 24 hours earlier, at least 1 hour old. Changes over less than a day are not extrapolated. A new entry climbs from chart size + 1. The artist's value is the mean over charts with a measurable change."],
  ["Emerging score", "Growth score × (1 − leader score / 200). Established chart leaders keep at most half of their growth, so rising artists rank ahead of superstars with similar movement."],
  ["Breakout index", "0.6 × leader score + 0.4 × growth score. A heuristic index of observed chart strength and movement. It is not a forecast."],
  ["Niche emergent", "Charting only in this market, absent from the worldwide chart and other markets' charts, and showing a new entry, a climb of at least 10 places or a growth score of at least 50."],
  ["Genre categories", "Track and album genres are mapped to VYBE genre categories, the same ones VYBE gives catalog artists. A track without a genre takes its artist's most frequent category in the other charts. A category's share is its part of the chart's position weight, averaged over the market's charts."],
];

function Time({ value }) {
  const time = Date.parse(value);
  return Number.isFinite(time) ? <time dateTime={value}>{timeFormat.format(time)} UTC</time> : null;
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

function Signals({ item }) {
  const signals = item.signals.filter((signal) => signal !== "local_only" || item.nicheEmergent);
  return signals.length ? <span className={styles.signals}>{signals.map((signal) => <span key={signal} data-signal={signal}>{signalLabels[signal] ?? readable(signal)}</span>)}</span> : null;
}

function Presence({ item }) {
  const best = item.charts[0];
  if (!best) return null;
  const change = best.isNewEntry ? " new" : Number.isFinite(best.positionChange) && best.positionChange ? ` ${best.positionChange > 0 ? "▲" : "▼"}${Math.abs(best.positionChange)}` : "";
  return <span className={styles.presence}><span>#{best.bestPosition}{change}</span>
    {item.charts.length > 1 && <span>{item.charts.length} charts</span>}</span>;
}

const columns = {
  leaders: [["leaderScore", "Leader"], ["growthScore", "Growth"]],
  emerging: [["emergingScore", "Emerging"], ["growthScore", "Growth"], ["leaderScore", "Leader"]],
  breakout: [["breakoutScore", "Breakout"], ["leaderScore", "Leader"], ["growthScore", "Growth"]],
};

export function ArtistScores({ items, ranking, empty }) {
  if (!items.length) return <DataState empty={empty} />;
  return <div className="tool-table" tabIndex={0}><table className={styles.table}>
    <thead><tr><th scope="col">#</th><th scope="col">Artist</th>{columns[ranking].map(([, label]) => <th scope="col" key={label}>{label}</th>)}<th scope="col">Best position</th></tr></thead>
    <tbody>{items.map((item) => <tr key={item.artistId}>
      <td>{item.rank}</td>
      <th scope="row"><span className={styles.artist}>{item.artistName}</span>
        {item.genres.length > 0 && <small>{item.genres.slice(0, 2).join(" · ")}</small>}<Signals item={item} /></th>
      {columns[ranking].map(([key]) => <td key={key} className={key === columns[ranking][0][0] ? styles.primaryScore : undefined}>{displayValue(item[key])}</td>)}
      <td><Presence item={item} /></td>
    </tr>)}</tbody>
  </table></div>;
}

/** Tracks of the scored charts merged into one list: each track's position strength averaged over the charts. */
function topTracks(summary, limit) {
  const charts = summary.charts.filter((chart) => chart.scored);
  const tracks = new Map();
  for (const chart of charts) {
    for (const entry of chart.entries) {
      const title = entry.songTitle.toLowerCase().replace(/\s*[([].*?[)\]]/g, "").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
      const key = `${entry.artistId}|${title}`;
      const strength = positionScore(entry.chartPosition, chart.entryCount) ?? 0;
      const track = tracks.get(key);
      if (!track) tracks.set(key, { key, strength, entry });
      else {
        track.strength += strength;
        if (entry.chartPosition < track.entry.chartPosition) track.entry = entry;
      }
    }
  }
  return [...tracks.values()].map((track) => ({ ...track, strength: track.strength / charts.length }))
    .sort((first, second) => second.strength - first.strength || first.entry.chartPosition - second.entry.chartPosition).slice(0, limit);
}

function TopTracks({ summary, limit = 20 }) {
  const tracks = topTracks(summary, limit);
  if (!tracks.length) return <DataState empty="No chart positions are stored." />;
  return <ol className={styles.chart + " " + styles.merged}>{tracks.map(({ key, entry }, index) => <li key={key}>
    <span className={styles.position}>{index + 1}</span>
    <Movement entry={entry} />
    <span className={styles.track}><strong>{entry.songTitle}</strong><span>{entry.artistCredit ?? entry.artistName}</span></span>
    {entry.categoryLabel && <small className={styles.metric}>{entry.categoryLabel}</small>}
  </li>)}</ol>;
}

function Methodology() {
  return <details className={styles.details}><summary>How the scores work</summary>
    <dl>{methodology.map(([term, text]) => <div key={term}><dt>{term}</dt><dd>{text}</dd></div>)}</dl>
  </details>;
}

function Unavailable({ href }) {
  return <section className="panel"><h2>No chart data yet</h2>
    <p className={styles.note}>Charts for this market have not been collected yet.</p>
    <p className={styles.note}>Run <code>npm run charts:collect</code> locally, or let the scheduled job call <code>/api/cron/collect-charts</code>.</p>
    <a className="text-link" href={href}>Retry</a>
  </section>;
}

function Intro({ title, children, summary }) {
  return <header className="page-intro"><div><p className="eyebrow">LIVE CHART INTELLIGENCE</p><h1>{title}</h1><p>{children}</p></div>
    {summary?.asOf && <span className="demo-label"><i /> Updated · <Time value={summary.asOf} /></span>}
  </header>;
}

/** Overall trends or the trends of one scored source. */
function SourceToggle({ scope, source }) {
  const sources = chartSources();
  if (sources.length < 2) return null;
  const href = (id) => `/radar?${new URLSearchParams({ scope, ...(id ? { source: id } : {}) })}`;
  return <nav className="discover-modes" aria-label="Trend source">
    <Link href={href(null)} aria-current={!source ? "page" : undefined}>Overall</Link>
    {sources.map(({ id, label }) => <Link key={id} href={href(id)} aria-current={source === id ? "page" : undefined}>{label}</Link>)}
  </nav>;
}

export async function LiveTrendRadar({ scope, source = null }) {
  const summary = await getScopeSummary(scope, source);
  const available = summary.status === "available";
  return <div className={styles.page}>
    <Intro title="Trend Radar" summary={summary}>Genres, rising artists and local breakouts in today&apos;s charts.</Intro>
    <ScopeSelector path="/radar" scope={scope} query={{ source: summary.source }} />
    <SourceToggle scope={scope} source={summary.source} />
    {!available ? <Unavailable href={`/radar?scope=${scope}`} /> : <>
      <TrendRadar genres={summary.genres.items} scopeLabel={summary.label} />
      <div className={styles.grid}>
        <section className="panel" aria-labelledby="emerging-title">
          <header className={styles.heading}><div><h2 id="emerging-title"><SparkleIcon size={18} aria-hidden="true" /> Emerging artists</h2>
            <p>Chart movement since an earlier collection, ideally 24 hours before, discounted for artists who already lead the charts.</p></div></header>
          <ArtistScores items={summary.emerging.slice(0, 12)} ranking="emerging"
            empty="Growth needs a second collection at least 1 hour after the first." />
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
          <p>Position strength across {displayValue(summary.coverage.availableCharts)} charts.</p></div></header>
        <ArtistScores items={summary.leaders.slice(0, 15)} ranking="leaders" empty="No chart positions are stored." />
      </section>
      <Methodology />
    </>}
  </div>;
}

export async function LiveMarketCharts({ scope }) {
  const summary = await getScopeSummary(scope);
  const available = summary.status === "available";
  return <div className={styles.page}>
    <Intro title="Popular music by market" summary={summary}>What is playing most in {summary.label} today, with movement since the previous day.</Intro>
    <ScopeSelector path="/market" scope={scope} />
    {!available ? <Unavailable href={`/market?scope=${scope}`} /> : <>
      <section className="panel" aria-labelledby="market-tracks">
        <header className={styles.heading}><div><h2 id="market-tracks">Top tracks · {summary.label}</h2>
          <p>Each track&apos;s position strength averaged over this market&apos;s charts.</p></div></header>
        <TopTracks summary={summary} />
      </section>
      <section className="panel" aria-labelledby="market-leaders">
        <header className={styles.heading}><div><h2 id="market-leaders">Leading artists</h2>
          <p>Artists ranked by their best position in each chart, averaged over the charts available for {summary.label}.</p></div></header>
        <ArtistScores items={summary.leaders.slice(0, 20)} ranking="leaders" empty="No chart positions are stored." />
      </section>
      <Methodology />
    </>}
  </div>;
}

export async function LiveChartsOverview() {
  const [global, romania] = await Promise.all([getScopeSummary("global"), getScopeSummary("ro")]);
  const available = global.status === "available" || romania.status === "available";
  if (!available) return <Unavailable href="/dashboard" />;
  const collected = [...global.sources, ...romania.sources].filter((source, index, all) =>
    source.scored && ["live", "stored", "stale"].includes(source.status) && all.findIndex((item) => item.target === source.target) === index);
  return <>
    <dl className={styles.metrics}>
      <div><dt>Charts collected</dt><dd>{displayValue(collected.length)}</dd></div>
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
          empty="Growth needs a second collection at least 1 hour after the first." />
      </section>
    </div>
    <p className={styles.note}>Latest collection {global.asOf ? <Time value={global.asOf} /> : "unavailable"}.</p>
  </>;
}
