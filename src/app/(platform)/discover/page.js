import { Suspense } from "react";
import Link from "next/link";
import { Discover } from "@/components/intelligence";
import { DiscoveryMode } from "@/components/artist-selection";
import RealArtistSearch from "@/components/real-artist-search";
import NicheCatalog from "@/components/niche-catalog";
import { intelligenceRequest } from "@/lib/intelligence-api";
import { demoMode, getCatalog } from "@/lib/intelligence";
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
    "history", "forecast", "breakout", "sort"].map((key) => [key, text(params[key])]));
  nicheFilters.offset = /^\d{1,7}$/.test(params.offset) ? Number(params.offset) : 0;
  const niche = mode !== "synthetic" && mode !== "real"
    ? await intelligenceRequest("/real/niche/artists", nicheFilters) : null;
  const emptyCatalog = niche?.data?.catalog_total === 0;
  const chosen = mode === "real" ? "real" : mode === "synthetic" || (mode !== "niche" && emptyCatalog) ? "synthetic" : "niche";
  const real = chosen !== "synthetic";
  const filters = {
    q: query || undefined,
    genre: text(params.genre) || undefined,
    country: text(params.country) || undefined,
  };
  return <>
    <DiscoveryMode real={real} />
    <nav className="profile-actions" aria-label="Artist data mode">
      {[["niche", "Real Underground Artists"], ["real", "Live Artist Search"], ["synthetic", "Synthetic Demo Catalog"]]
        .map(([value, name]) => <Link key={value} className={chosen === value ? "primary-button" : "secondary-button"}
          href={`/discover?mode=${value}`} aria-current={chosen === value ? "page" : undefined}>{name}</Link>)}
    </nav>
    {chosen === "niche" ? <NicheCatalog page={niche?.data} error={niche?.reason} filters={nicheFilters} />
      : chosen === "real" ? <RealArtistSearch key={query} initialQuery={query} />
      : <Discover key={JSON.stringify(filters)} {...await getCatalog(filters)} demo={demoMode} initialQuery={query} />}
  </>;
}

export default function DiscoverPage({ searchParams }) {
  return <Suspense fallback={<Loading />}><DiscoverData searchParams={searchParams} /></Suspense>;
}
