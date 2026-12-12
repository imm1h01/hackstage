import { Suspense } from "react";
import Link from "next/link";
import { Dashboard } from "@/components/intelligence";
import { ActivityChart } from "@/components/activity-chart";
import { DataState } from "@/components/analysis-details";
import { UndergroundSpotlight } from "@/components/niche-catalog";
import { intelligenceRequest } from "@/lib/intelligence-api";
import { getOverview, getCapabilities, overviewSections, readSection } from "@/lib/intelligence";
import { displayValue, readable } from "@/lib/intelligence-values";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../loading";

async function DashboardAnalytics({ overview }) {
  const [detail, capabilities, trends] = await Promise.all([
    overviewSections(overview.as_of, ["breakout", "market"]), getCapabilities(),
    intelligenceRequest("/market/trends", { as_of: overview.as_of }),
  ]);
  const match = detail?.dataset_revision === overview.dataset_revision ? detail : null;
  const leaders = readSection(match?.breakout);
  const market = readSection(match?.market);
  return <div className="overview-grid">
    <section className="panel"><h2>Observed catalog activity</h2>
      {trends.data ? <ActivityChart cutoff={overview.as_of} source="Synthetic streams per day" title="Observed synthetic catalog streams"
        points={trends.data.points.map(({ date, observed_streams }) => ({ date, actual: observed_streams, predicted: null, lowerBound: null, upperBound: null }))} />
        : <DataState result={trends} href="/dashboard" />}
    </section>
    <section className="panel signal-panel"><h2>Leading genre opportunities</h2>
      {market?.length ? <ul className="analysis-list">{market.map((row) => <li key={row.cohort}>
        <Link className="text-link" href={`/market?genre=${encodeURIComponent(row.cohort)}`}>{row.cohort}</Link>
        <p>Opportunity {displayValue(row.opportunity_score?.final_score, "/100")} · Aggregate growth {displayValue(row.aggregate_growth_pct, "%")}</p>
      </li>)}</ul> : <DataState result={match?.market ?? { status: "unavailable" }} href="/dashboard" />}
      <Link className="text-link" href="/market">Explore Market Radar</Link>
    </section>
    <section className="panel"><header className="panel-heading"><h2>Artists to watch</h2><Link className="text-link" href="/rankings">View rankings</Link></header>
      {leaders?.length ? <ul className="analysis-list">{leaders.map(({ artist, final_score }) => <li key={artist.artist_id}>
        <Link className="text-link" href={`/discover/${artist.artist_id}`}>{artist.name}</Link>
        <p>{artist.genre} · {displayValue(final_score, "/100")}</p>
      </li>)}</ul> : <DataState result={match?.breakout ?? { status: "unavailable" }} href="/dashboard" />}
    </section>
    <Suspense fallback={<section className="panel" role="status">Loading lifecycle distribution…</section>}>
      <CatalogLifecycle overview={overview} />
    </Suspense>
    <section className="panel"><h2>Catalog capabilities</h2>
      {capabilities.data?.dataset_revision === overview.dataset_revision
        ? <ul>{Object.entries(capabilities.data.modules).map(([name, item]) => <li key={name}>{readable(name)} · {item.status}{item.experimental && " · experimental"}</li>)}</ul>
        : <DataState result={capabilities} href="/dashboard" />}
    </section>
  </div>;
}

async function CatalogLifecycle({ overview }) {
  const detail = await overviewSections(overview.as_of, ["lifecycle"]);
  const section = detail?.dataset_revision === overview.dataset_revision ? detail.lifecycle : null;
  const lifecycle = readSection(section);
  return <section className="panel genre-panel"><h2>Lifecycle distribution</h2>
    {lifecycle ? <div className="profile-metrics">{Object.entries(lifecycle).map(([stage, count]) => <span key={stage}><strong>{count}</strong>{readable(stage)}</span>)}</div>
      : <DataState result={section ?? { status: "unavailable" }} href="/dashboard" />}
  </section>;
}

async function DashboardData() {
  await requirePlatformSession();
  const [{ data, status, reason }, niche] = await Promise.all([
    getOverview(), intelligenceRequest("/real/niche/artists", { limit: 6 }),
  ]);
  const spotlight = niche.data?.items.length ? <UndergroundSpotlight page={niche.data} /> : null;
  return <Dashboard overview={data} status={status} reason={reason} spotlight={spotlight}>
    {data && <Suspense fallback={<Loading />}><DashboardAnalytics overview={data} /></Suspense>}
  </Dashboard>;
}

export default function DashboardPage() {
  return <Suspense fallback={<Loading />}><DashboardData /></Suspense>;
}
