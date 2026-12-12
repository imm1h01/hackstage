import { Suspense } from "react";
import { TrendRadar } from "@/components/intelligence";
import { demoMode, getArtists, getTrends } from "@/lib/intelligence";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../loading";

export const metadata = { title: "Trend Radar · VYBE" };

async function RadarData({ searchParams }) {
  await requirePlatformSession();
  const [{ trend }, { status, trends }, artists] = await Promise.all([searchParams, getTrends(), getArtists()]);
  const selectedId = typeof trend === "string" ? trend : undefined;
  return <TrendRadar key={selectedId} trends={trends} selectedId={selectedId} status={status} artists={artists} demo={demoMode} />;
}

export default function RadarPage({ searchParams }) {
  return <Suspense fallback={<Loading />}><RadarData searchParams={searchParams} /></Suspense>;
}
