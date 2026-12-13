import "server-only";

import { intelligenceRequest } from "./intelligence-api";
import { fitArtist, fitBenchmark, publicBenchmark, rankFit, scoreFit } from "./music-charts/fit";
import { getScopeSummary } from "./music-charts/server";

/** Underground catalog artists ranked by genre overlap with the scope's collected charts. */
export async function getChartFitRanking({ scope, artistCountry = null, limit = 24, offset = 0 }) {
  if (!artistCountry) {
    return { status: "unavailable", reason: "Choose an artist country to rank artists with a shared local market.", items: [] };
  }
  const [summary, catalog] = await Promise.all([getScopeSummary(scope), intelligenceRequest("/real/niche/catalog-summary")]);
  const benchmark = fitBenchmark(summary);
  const rows = catalog?.data?.items;
  if (!Array.isArray(rows)) {
    return { ...publicBenchmark(benchmark), status: "error", reason: catalog?.reason ?? "The underground catalog is unavailable.",
      total: 0, evaluatedCount: 0, matchedCount: 0, nextOffset: null, items: [] };
  }
  return { ...publicBenchmark(benchmark), ...rankFit(rows, benchmark, { artistCountry, limit, offset }) };
}

/** One underground catalog record (from /real/niche/artists/{id}) compared with the scope's collected charts. */
export async function getArtistChartFit(scope, record) {
  const artist = fitArtist(record);
  if (!artist) return null;
  const benchmark = fitBenchmark(await getScopeSummary(scope));
  return { ...publicBenchmark(benchmark), item: scoreFit(artist, benchmark) };
}
