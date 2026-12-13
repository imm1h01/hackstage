import { Suspense } from "react";
import Link from "next/link";
import { DiscoveryMode } from "@/components/artist-selection";
import RealArtistSearch from "@/components/real-artist-search";
import NicheCatalog from "@/components/niche-catalog";
import { intelligenceRequest } from "@/lib/intelligence-api";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../loading";

export const metadata = { title: "Discover · VYBE" };

async function DiscoverData({ searchParams }) {
  await requirePlatformSession();
  const params = await searchParams;
  const { mode } = params;
  const text = (value) => typeof value === "string" ? value.trim().slice(0, 100) : "";
  const query = text(params.q);
  const nicheFilters = Object.fromEntries(["q", "region", "country", "genre", "tier", "platform",
    "history", "forecast", "sort"].map((key) => [key, text(params[key])]));
  nicheFilters.offset = /^\d{1,7}$/.test(params.offset) ? Number(params.offset) : 0;
  const niche = mode !== "real"
    ? await intelligenceRequest("/real/niche/artists", nicheFilters) : null;
  const chosen = mode === "real" ? "real" : "niche";
  return <>
    <DiscoveryMode real />
    {chosen !== "niche" && <header className="page-intro"><div>
      <h1>Discover artists</h1>
      <p>Find verified artist identities and explore available listening and public-interest data.</p>
    </div></header>}
    <nav className="discover-modes" aria-label="Artist catalog">
      {[["niche", "Underground artists"], ["real", "Live artist search"]]
        .map(([value, name]) => <Link key={value} href={`/discover?mode=${value}`}
          aria-current={chosen === value ? "page" : undefined}>{name}</Link>)}
      <Link href="/rankings">Rank by chart fit</Link>
    </nav>
    {chosen === "niche" ? <NicheCatalog page={niche?.data} error={niche?.reason} filters={nicheFilters} />
      : <RealArtistSearch key={query} initialQuery={query} />}
  </>;
}

export default function DiscoverPage({ searchParams }) {
  return <Suspense fallback={<Loading />}><DiscoverData searchParams={searchParams} /></Suspense>;
}
