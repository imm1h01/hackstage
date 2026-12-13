import { Suspense } from "react";
import Link from "next/link";
import { DiscoveryMode } from "@/components/artist-selection";
import RealArtistSearch from "@/components/real-artist-search";
import NicheCatalog from "@/components/niche-catalog";
import { intelligenceRequest } from "@/lib/intelligence-api";
import { isCategory, labelsInCategory } from "@/lib/music-charts/genres";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../loading";

export const metadata = { title: "Discover · VYBE" };

/**
 * The catalog stores each artist's source genres. A VYBE category filter is sent as the catalog genres that map to it,
 * read from the catalog's own genre list.
 */
async function nicheCatalog(filters) {
  if (!isCategory(filters.genre)) return intelligenceRequest("/real/niche/artists", filters);
  const facets = await intelligenceRequest("/real/niche/artists", { limit: 1 });
  if (!facets.data) return facets;
  const genres = labelsInCategory(facets.data.genres, filters.genre);
  if (!genres.length) return { ...facets, data: { ...facets.data, items: [], total: 0, next_offset: null } };
  return intelligenceRequest("/real/niche/artists", { ...filters, genre: genres });
}

async function DiscoverData({ searchParams }) {
  await requirePlatformSession();
  const params = await searchParams;
  const { mode } = params;
  const text = (value) => typeof value === "string" ? value.trim().slice(0, 100) : "";
  const query = text(params.q);
  const nicheFilters = Object.fromEntries(["q", "region", "country", "genre", "tier", "platform",
    "history", "forecast", "sort"].map((key) => [key, text(params[key])]));
  nicheFilters.offset = /^\d{1,7}$/.test(params.offset) ? Number(params.offset) : 0;
  const niche = mode !== "real" ? await nicheCatalog(nicheFilters) : null;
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
