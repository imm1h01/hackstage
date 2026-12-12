import { Suspense } from "react";
import Link from "next/link";
import { Discover } from "@/components/intelligence";
import { DiscoveryMode } from "@/components/artist-selection";
import RealArtistSearch from "@/components/real-artist-search";
import { demoMode, getCatalog } from "@/lib/intelligence";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../loading";

export const metadata = { title: "Discover · VYBE" };

async function DiscoverData({ searchParams }) {
  await requirePlatformSession();
  const { q, genre, country, mode } = await searchParams;
  const query = typeof q === "string" ? q.slice(0, 100) : "";
  const real = mode === "real";
  const filters = {
    q: query || undefined,
    genre: typeof genre === "string" ? genre.slice(0, 100) : undefined,
    country: typeof country === "string" ? country.slice(0, 100) : undefined,
  };
  return <>
    <DiscoveryMode real={real} />
    <header className="page-intro"><div>
      <h1>Discover artists</h1>
      <p>{real ? "Find artist identities with Wikipedia pageviews or authorized music data."
        : "Search the synthetic catalog and compare artists by breakout potential."}</p>
    </div></header>
    <nav className="discover-modes" aria-label="Artist catalog">
      <Link href="/discover" aria-current={!real ? "page" : undefined}>Synthetic artists</Link>
      <Link href="/discover?mode=real" aria-current={real ? "page" : undefined}>Real artists</Link>
    </nav>
    {real ? <RealArtistSearch key={query} initialQuery={query} />
      : <Discover key={JSON.stringify(filters)} {...await getCatalog()} demo={demoMode} initialFilters={filters} />}
  </>;
}

export default function DiscoverPage({ searchParams }) {
  return <Suspense fallback={<Loading />}><DiscoverData searchParams={searchParams} /></Suspense>;
}
