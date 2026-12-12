import { Suspense } from "react";
import { Discover } from "@/components/intelligence";
import { demoMode, getCatalog } from "@/lib/intelligence";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../loading";

export const metadata = { title: "Discover · VYBE" };

async function DiscoverData({ searchParams }) {
  await requirePlatformSession();
  const [{ q }, catalog] = await Promise.all([searchParams, getCatalog()]);
  const query = typeof q === "string" ? q.slice(0, 100) : "";
  return <Discover key={query} {...catalog} demo={demoMode} initialQuery={query} />;
}

export default function DiscoverPage({ searchParams }) {
  return <Suspense fallback={<Loading />}><DiscoverData searchParams={searchParams} /></Suspense>;
}
