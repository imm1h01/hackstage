import { Suspense } from "react";
import Link from "next/link";
import { ArrowDownRightIcon, ArrowUpRightIcon, ChartLineUpIcon, LightningIcon, MusicNotesIcon, UsersThreeIcon, WaveformIcon } from "@phosphor-icons/react/ssr";
import { ActivityChart } from "@/components/activity-chart";
import { DataState } from "@/components/analysis-details";
import { UndergroundSpotlight } from "@/components/niche-catalog";
import { intelligenceRequest } from "@/lib/intelligence-api";
import { getOverview, getCapabilities, overviewSections, readSection } from "@/lib/intelligence";
import { displayValue, percent, readable } from "@/lib/intelligence-values";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../loading";
import styles from "./dashboard.module.css";

export const metadata = { title: "Dashboard · VYBE" };

const date = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeZone: "UTC" });
const compact = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 2 });

function DashboardHeader({ overview }) {
  const { as_of: asOf, window_days: windowDays } = overview ?? {};
  return <header className={styles.intro}>
    <div>
      <h1>Catalog overview</h1>
      <div className={styles.context}><span className="demo-label"><i /> Synthetic catalog</span>
        {asOf && <p>{windowDays}-day analysis ending <time dateTime={asOf}>{date.format(new Date(asOf))}</time></p>}
      </div>
    </div>
    <Link className="primary-button" href="/discover">Explore artists <ArrowUpRightIcon size={16} aria-hidden="true" /></Link>
  </header>;
}

function CatalogMetrics({ overview }) {
  const { dataset, activity } = overview;
  const streamCount = displayValue(activity.observed_streams);
  const abbreviate = Number.isFinite(activity.observed_streams) && streamCount.length > 7;
  const metrics = [
    { label: "Observed streams", value: abbreviate ? compact.format(activity.observed_streams) : streamCount,
      note: abbreviate ? `${streamCount} total` : "During the analysis window", icon: WaveformIcon, tone: "violet" },
    { label: "Artists tracked", value: displayValue(dataset.artist_count), note: "In the catalog", icon: UsersThreeIcon, tone: "blue" },
    { label: "Aggregate growth", value: displayValue(activity.comparable_growth_pct, "%"), note: "Among comparable artists", icon: LightningIcon, tone: "green" },
    { label: "Data coverage", value: percent(activity.observation_coverage), note: "Observed artist-days", icon: ChartLineUpIcon, tone: "gold" },
  ];
  return <dl className={styles.metrics} aria-label="Key catalog metrics">
    {metrics.map(({ label, value, note, icon: Icon, tone }) => <div key={label} className={styles.metric} data-tone={tone}>
      <dt><span className={styles.metricIcon}><Icon size={19} weight="duotone" aria-hidden="true" /></span>{label}</dt>
      <dd><strong>{value}</strong><span>{note}</span></dd>
    </div>)}
  </dl>;
}

async function DashboardActivity({ overview }) {
  const trends = await intelligenceRequest("/market/trends", { as_of: overview.as_of, window_days: overview.window_days });
  return <section className={`panel ${styles.activity}`} aria-labelledby="catalog-activity">
    <header className={styles.panelHeading}><div><h2 id="catalog-activity">Observed catalog activity</h2><p className={styles.hint}>Synthetic streams per day</p></div><Link className="text-link" href="/radar">Trend Radar <ArrowUpRightIcon size={14} aria-hidden="true" /></Link></header>
    {trends.data ? <ActivityChart fillObserved title="Daily streams in the synthetic catalog"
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
        <ul className={styles.signalList}>{market.slice(0, 5).map((row) => {
          const growth = row.aggregate_growth_pct;
          const GrowthIcon = growth > 0 ? ArrowUpRightIcon : ArrowDownRightIcon;
          return <li key={row.cohort}>
            <Link href={`/market?genre=${encodeURIComponent(row.cohort)}`}><span className={styles.genreIcon}><MusicNotesIcon size={16} aria-hidden="true" /></span>{row.cohort}</Link>
            <div className={styles.signalValues}>
              <span><strong>{displayValue(row.opportunity_score?.final_score, "/100")}</strong><small>Opportunity</small></span>
              <span><strong data-direction={Number.isFinite(growth) ? Math.sign(growth) : undefined}>
                {Number.isFinite(growth) && growth !== 0 && <GrowthIcon size={13} weight="bold" aria-hidden="true" />}
                {growth > 0 ? "+" : ""}{displayValue(growth, "%")}</strong><small>Growth</small></span>
            </div>
          </li>;
        })}</ul>
      </> : <DataState result={match?.market ?? { status: "unavailable" }} href="/dashboard" />}
    </section>
    <section className="panel" aria-labelledby="artists-to-watch">
      <header className={styles.panelHeading}><h2 id="artists-to-watch">Artists to watch</h2><Link className="text-link" href="/rankings">View rankings <ArrowUpRightIcon size={14} aria-hidden="true" /></Link></header>
      {leaders?.length ? <ul className={styles.signalList}>{leaders.slice(0, 5).map(({ artist, final_score }) => <li key={artist.artist_id}>
        <Link href={`/discover/${encodeURIComponent(artist.artist_id)}`}><span className={styles.artistIcon} aria-hidden="true">{Array.from(artist.name)[0]}</span>
          <span>{artist.name}<small>{artist.genre}</small></span></Link>
        <span className={styles.artistScore}><strong>{displayValue(final_score, "/100")}</strong><small>Breakout</small></span>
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
  const [result, niche] = await Promise.all([
    getOverview(), intelligenceRequest("/real/niche/artists", { limit: 6 }),
  ]);
  const overview = result.data;
  return <div className={styles.dashboard}>
    <UndergroundSpotlight page={niche.data} />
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
