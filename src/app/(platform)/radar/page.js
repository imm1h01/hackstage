import { Suspense } from "react";
import { LiveTrendRadar } from "@/components/live-charts";
import { chartScope } from "@/lib/music-charts/config";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../loading";

export const metadata = { title: "Trend Radar · VYBE" };

async function RadarData({ searchParams }) {
  await requirePlatformSession();
  const { scope } = await searchParams;
  return <LiveTrendRadar scope={chartScope(scope)} />;
}

export default function RadarPage({ searchParams }) {
  return <Suspense fallback={<Loading />}><RadarData searchParams={searchParams} /></Suspense>;
}
