import { Suspense } from "react";
import Link from "next/link";
import { ArrowUpRightIcon, ChartLineUpIcon, LightningIcon, UsersThreeIcon, WaveformIcon } from "@phosphor-icons/react/ssr";
import { ActivityChart } from "@/components/activity-chart";
import { DataState } from "@/components/analysis-details";
import { intelligenceRequest } from "@/lib/intelligence-api";
import { getOverview, getCapabilities, overviewSections, readSection } from "@/lib/intelligence";
import { displayValue, percent, readable } from "@/lib/intelligence-values";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../loading";
import styles from "./dashboard.module.css";

export const metadata = { title: "Dashboard · VYBE" };

function DashboardHeader({ overview }) {
  const { dataset, as_of: asOf, window_days: windowDays } = overview ?? {};
  return <header className={styles.intro}>
    <div>
      <div className={styles.context}><span className="eyebrow">MUSIC INTELLIGENCE</span><span className="demo-label">Synthetic catalog</span></div>
      <h1>Catalog overview</h1>
      {dataset && <p><time dateTime={dataset.start_date}>{dataset.start_date}</time> to <time dateTime={dataset.end_date}>{dataset.end_date}</time>
        <span> · </span>{windowDays}-day window ending <time dateTime={asOf}>{asOf}</time></p>}
    </div>
    <Link className="primary-button" href="/discover">Explore artists <ArrowUpRightIcon size={16} aria-hidden="true" /></Link>
  </header>;
}

function CatalogMetrics({ overview }) {
  const { dataset, activity } = overview;
  const metrics = [
    { label: "Observed streams", value: displayValue(activity.observed_streams), note: "Across the analysis window", icon: WaveformIcon },
    { label: "Artists tracked", value: displayValue(dataset.artist_count), note: "Synthetic artist catalog", icon: UsersThreeIcon },
    { label: "Aggregate growth", value: displayValue(activity.comparable_growth_pct, "%"), note: "Comparable artist cohort", icon: LightningIcon },
    { label: "Data coverage", value: percent(activity.observation_coverage), note: "Observed artist-days", icon: ChartLineUpIcon },
  ];
  return <dl className={styles.metrics} aria-label="Key catalog metrics">
    {metrics.map(({ label, value, note, icon: Icon }) => <div key={label} className={styles.metric}>
      <dt>{label}<Icon size={19} weight="duotone" aria-hidden="true" /></dt>
      <dd><strong>{value}</strong><span>{note}</span></dd>
    </div>)}
  </dl>;
}

async function DashboardActivity({ overview }) {
  const trends = await intelligenceRequest("/market/trends", { as_of: overview.as_of });
  return <section className={`panel ${styles.activity}`} aria-labelledby="catalog-activity">
    <header className={styles.panelHeading}><h2 id="catalog-activity">Observed catalog activity</h2><Link className="text-link" href="/radar">Trend Radar <ArrowUpRightIcon size={14} aria-hidden="true" /></Link></header>
    {trends.data ? <ActivityChart cutoff={overview.as_of} source="Synthetic streams per day" title="Observed synthetic catalog streams"
      points={trends.data.points.map(({ date, observed_streams }) => ({ date, actual: observed_streams, predicted: null, lowerBound: null, upperBound: null }))} />
      : <DataState result={trends} href="/dashboard" />}
  </section>;
}

async function DashboardSignals({ overview }) {
  const detail = await overviewSections(overview.as_of, ["breakout", "market"]);
  const match = detail?.dataset_revision === overview.dataset_revision ? detail : null;
  const leaders = readSection(match?.breakout);
  const market = readSection(match?.market);
  return <div className={styles.signalGrid}>
    <section className="panel" aria-labelledby="genre-opportunities">
      <header className={styles.panelHeading}><h2 id="genre-opportunities">Leading genre opportunities</h2><Link className="text-link" href="/market">All markets <ArrowUpRightIcon size={14} aria-hidden="true" /></Link></header>
      {market?.length ? <>
        <p className={styles.hint}>Opportunity score estimates growth potential.</p>
        <ul className={styles.signalList}>{market.map((row) => {
          const growth = row.aggregate_growth_pct;
          return <li key={row.cohort}>
            <Link href={`/market?genre=${encodeURIComponent(row.cohort)}`}>{row.cohort}</Link>
            <div className={styles.signalValues}>
              <span><strong>{displayValue(row.opportunity_score?.final_score, "/100")}</strong><small>Opportunity</small></span>
              <span><strong data-direction={Number.isFinite(growth) ? Math.sign(growth) : undefined}>{growth > 0 ? "+" : ""}{displayValue(growth, "%")}</strong><small>Growth</small></span>
            </div>
          </li>;
        })}</ul>
      </> : <DataState result={match?.market ?? { status: "unavailable" }} href="/dashboard" />}
    </section>
    <section className="panel" aria-labelledby="artists-to-watch">
      <header className={styles.panelHeading}><h2 id="artists-to-watch">Artists to watch</h2><Link className="text-link" href="/rankings">View rankings <ArrowUpRightIcon size={14} aria-hidden="true" /></Link></header>
      {leaders?.length ? <ul className={styles.signalList}>{leaders.map(({ artist, final_score }) => <li key={artist.artist_id}>
        <div><Link href={`/discover/${encodeURIComponent(artist.artist_id)}`}>{artist.name}</Link><small>{artist.genre}</small></div>
        <span><strong>{displayValue(final_score, "/100")}</strong><small>Breakout</small></span>
      </li>)}</ul> : <DataState result={match?.breakout ?? { status: "unavailable" }} href="/dashboard" />}
    </section>
  </div>;
}

async function CatalogLifecycle({ overview }) {
  const detail = await overviewSections(overview.as_of, ["lifecycle"]);
  const section = detail?.dataset_revision === overview.dataset_revision ? detail.lifecycle : null;
  const lifecycle = readSection(section);
  return <section className="panel"><h2>Lifecycle distribution</h2>
    {lifecycle ? <dl className={styles.distribution}>{Object.entries(lifecycle).map(([stage, count]) => <div key={stage}><dt>{readable(stage)}</dt><dd>{count}</dd></div>)}</dl>
      : <DataState result={section ?? { status: "unavailable" }} href="/dashboard" />}
  </section>;
}

async function CatalogCapabilities({ overview }) {
  const capabilities = await getCapabilities();
  return <details className={`panel ${styles.capabilities}`}><summary>Catalog capabilities</summary>
    {capabilities.data?.dataset_revision === overview.dataset_revision
      ? <ul>{Object.entries(capabilities.data.modules).map(([name, item]) => <li key={name}>{readable(name)} · {item.status}{item.experimental && " · experimental"}</li>)}</ul>
      : <DataState result={capabilities.data ? { status: "unavailable" } : capabilities} href="/dashboard" />}
  </details>;
}

async function DashboardData() {
  await requirePlatformSession();
  const result = await getOverview();
  const overview = result.data;
  return <div className={styles.dashboard}>
    <DashboardHeader overview={overview} />
    {overview ? <>
      <div className={styles.top}>
        <CatalogMetrics overview={overview} />
        <Suspense fallback={<section className={`panel ${styles.activity} ${styles.loading}`} role="status">Loading catalog activity…</section>}>
          <DashboardActivity overview={overview} />
        </Suspense>
      </div>
      <Suspense fallback={<div className="panel" role="status">Loading genres and artists…</div>}><DashboardSignals overview={overview} /></Suspense>
      <Suspense fallback={<div className="panel" role="status">Loading lifecycle distribution…</div>}><CatalogLifecycle overview={overview} /></Suspense>
      <Suspense fallback={<div className="panel" role="status">Loading catalog capabilities…</div>}><CatalogCapabilities overview={overview} /></Suspense>
    </> : <section className="panel"><DataState result={result} href="/dashboard" empty="The synthetic catalog is unavailable." /></section>}
  </div>;
}

export default function DashboardPage() {
  return <Suspense fallback={<Loading />}><DashboardData /></Suspense>;
}
