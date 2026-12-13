import { Suspense } from "react";
import Link from "next/link";
import { ArrowUpRightIcon } from "@phosphor-icons/react/ssr";
import { LiveChartsOverview } from "@/components/live-charts";
import { ArtistOpportunities, MarketIntro, marketQuery } from "@/components/market-intelligence";
import { ScopePreference } from "@/components/market-preference";
import { getChartFitRanking } from "@/lib/chart-fit";
import { intelligenceRequest } from "@/lib/intelligence-api";
import { displayValue } from "@/lib/intelligence-values";
import { requirePlatformSession } from "@/lib/require-session";
import { labelCountry } from "@/lib/label-country";
import { marketName } from "@/lib/market-preference";
import styles from "@/components/market-intelligence.module.css";
import Loading from "../loading";

export const metadata = { title: "Dashboard · VYBE" };

async function DashboardData({ searchParams }) {
  await requirePlatformSession();
  const [{ scope }, country] = await Promise.all([searchParams.then(marketQuery), labelCountry()]);
  const [opportunities, catalog] = await Promise.all([
    getChartFitRanking({ scope, artistCountry: country, limit: 6 }),
    intelligenceRequest("/real/niche/artists", country ? { limit: 1, country } : { limit: 1 }),
  ]);
  const metrics = [
    country ? [`Underground artists you can sign in ${marketName(country)}`, catalog.data?.total] : ["Verified niche artists", catalog.data?.catalog_total],
    [`Niche artists matching ${opportunities.label ?? "chart"} genres`, opportunities.status === "available" ? opportunities.matchedCount : null],
  ].filter(([, value]) => Number.isFinite(value));
  return <div className={styles.page}>
    <ScopePreference />
    <MarketIntro title="Catalog overview">
      Follow who leads and who is rising in the live music charts, then find underground artists that fit.
    </MarketIntro>
    <LiveChartsOverview />
    <div className="profile-actions">
      <Link className="secondary-button" href="/radar">Open Trend Radar <ArrowUpRightIcon size={16} aria-hidden="true" /></Link>
      <Link className="primary-button" href="/discover">Explore underground artists <ArrowUpRightIcon size={16} aria-hidden="true" /></Link>
    </div>
    {metrics.length > 0 && <dl className={styles.metrics}>
      {metrics.map(([label, count]) => <div key={label}><dt>{label}</dt><dd>{displayValue(count)}</dd></div>)}
    </dl>}
    <ArtistOpportunities result={opportunities} filters={{ scope }} compact />
  </div>;
}

export default function DashboardPage({ searchParams }) {
  return <Suspense fallback={<Loading />}><DashboardData searchParams={searchParams} /></Suspense>;
}
