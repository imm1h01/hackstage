import { Suspense } from "react";
import { notFound } from "next/navigation";
import { PopularMarket } from "@/components/market-intelligence";
import { ArtistComparison, ArtistForecast, ArtistRecommendations, NicheRankings } from "@/components/real-intelligence-tools";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../loading";

const tools = ["rankings", "compare", "forecast", "market", "recommendations"];

export function generateStaticParams() {
  return tools.map((tool) => ({ tool }));
}

async function ToolData({ params, searchParams }) {
  await requirePlatformSession();
  const [{ tool }, query] = await Promise.all([params, searchParams]);
  if (tool === "rankings") return <NicheRankings query={query} />;
  if (tool === "compare") return <ArtistComparison query={query} />;
  if (tool === "forecast") return <ArtistForecast query={query} />;
  if (tool === "market") return <PopularMarket query={query} path="/market" />;
  if (tool === "recommendations") return <ArtistRecommendations query={query} />;
  notFound();
}

export default function IntelligenceToolPage({ params, searchParams }) {
  return <Suspense fallback={<Loading />}><ToolData params={params} searchParams={searchParams} /></Suspense>;
}
