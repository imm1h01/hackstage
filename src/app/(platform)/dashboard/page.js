import { Suspense } from "react";
import Link from "next/link";
import { ArrowUpRightIcon } from "@phosphor-icons/react/ssr";
import {
  ArtistOpportunities, MarketCharts, MarketIntro, marketHref, marketParameters, marketQuery,
} from "@/components/market-intelligence";
import { intelligenceRequest } from "@/lib/intelligence-api";
import { displayValue } from "@/lib/intelligence-values";
import { requirePlatformSession } from "@/lib/require-session";
import styles from "@/components/market-intelligence.module.css";
import Loading from "../loading";

export const metadata = { title: "Dashboard · VYBE" };

async function DashboardData({ searchParams }) {
  await requirePlatformSession();
  const { country } = marketQuery(await searchParams);
  const scope = marketParameters({ country });
  const [chart, opportunities, catalog] = await Promise.all([
    intelligenceRequest("/real/market/trends", scope),
    intelligenceRequest("/real/market/opportunities", { ...scope, limit: 6 }),
    intelligenceRequest("/real/niche/artists", { limit: 1 }),
  ]);
  const metrics = [
    ["Verified niche artists", catalog.data?.catalog_total],
    ["Artists in listening benchmark", chart.data?.status === "available" ? chart.data.benchmark_size : null],
    ["Niche artists matching chart genres", opportunities.data?.status === "available" ? opportunities.data.matched_count : null],
  ].filter(([, value]) => Number.isFinite(value));
  return <div className={styles.page}>
    <MarketIntro title="Catalog overview" country={chart.data?.market ?? country}>
      See what listeners are playing and how underground artists fit those trends.
    </MarketIntro>
    {metrics.length > 0 && <dl className={styles.metrics}>
      {metrics.map(([label, count]) => <div key={label}><dt>{label}</dt><dd>{displayValue(count)}</dd></div>)}
    </dl>}
    <MarketCharts result={chart} href={marketHref("/dashboard", { country })} compact />
    <div className="profile-actions">
      <Link className="secondary-button" href={marketHref("/radar", { country })}>Open Trend Radar <ArrowUpRightIcon size={16} aria-hidden="true" /></Link>
      <Link className="primary-button" href="/discover">Explore underground artists <ArrowUpRightIcon size={16} aria-hidden="true" /></Link>
    </div>
    <ArtistOpportunities result={opportunities} filters={{ country }} compact />
  </div>;
}

export default function DashboardPage({ searchParams }) {
  return <Suspense fallback={<Loading />}><DashboardData searchParams={searchParams} /></Suspense>;
}
