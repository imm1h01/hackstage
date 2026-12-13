import { Suspense } from "react";
import { DiscoveryMode } from "@/components/artist-selection";
import NicheCatalog from "@/components/niche-catalog";
import { intelligenceRequest } from "@/lib/intelligence-api";
import { isCategory, labelsInCategory } from "@/lib/music-charts/genres";
import { requirePlatformSession } from "@/lib/require-session";
import { labelCountry } from "@/lib/label-country";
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
  const [params, country] = await Promise.all([searchParams, labelCountry()]);
  const text = (value) => typeof value === "string" ? value.trim().slice(0, 100) : "";
  const filters = Object.fromEntries(["q", "region", "country", "genre", "platform"].map((key) => [key, text(params[key])]));
  filters.offset = /^\d{1,7}$/.test(params.offset) ? Number(params.offset) : 0;
  // A label signs only artists from its primary market.
  const niche = await nicheCatalog(country ? { ...filters, country, region: "" } : filters);
  return <>
    <DiscoveryMode real />
    <NicheCatalog page={niche?.data} error={niche?.reason} filters={country ? { ...filters, country: "", region: "" } : filters} labelCountry={country} />
  </>;
}

export default function DiscoverPage({ searchParams }) {
  return <Suspense fallback={<Loading />}><DiscoverData searchParams={searchParams} /></Suspense>;
}
