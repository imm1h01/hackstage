import { Suspense } from "react";
import { PopularMarket } from "@/components/market-intelligence";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../loading";

export const metadata = { title: "Trend Radar · VYBE" };

async function RadarData({ searchParams }) {
  await requirePlatformSession();
  return <PopularMarket query={await searchParams} />;
}

export default function RadarPage({ searchParams }) {
  return <Suspense fallback={<Loading />}><RadarData searchParams={searchParams} /></Suspense>;
}
