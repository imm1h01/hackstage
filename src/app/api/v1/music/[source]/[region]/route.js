import { chartAccess, denied, limitParameter, reply } from "@/lib/music-charts/access";
import { REGIONS, SOURCES, sourceRegion } from "@/lib/music-charts/config";
import { chartTarget, getChart } from "@/lib/music-charts/server";

export const maxDuration = 30;

// GET /api/v1/music/apple/ro, /api/v1/music/deezer/global, /api/v1/music/youtube/ro ...
export async function GET(request, { params }) {
  if (!await chartAccess(request)) return denied();
  const { source, region } = await params;
  if (!chartTarget(source, region)) {
    const supported = Object.keys(SOURCES).flatMap((id) => Object.keys(REGIONS).filter((code) => sourceRegion(id, code) !== null).map((code) => `${id}/${code}`));
    return reply({ error: "Unsupported source or region.", supported }, 404);
  }
  const limit = limitParameter(request.nextUrl.searchParams.get("limit"), 100, 100);
  if (limit === null) return reply({ error: "limit must be an integer from 1 to 100." }, 400);
  const chart = await getChart(source, region, { signal: request.signal });
  if (chart.status === "unavailable") return reply(chart, chart.error?.code === "not_configured" ? 503 : 502);
  return reply({ ...chart, entries: chart.entries.slice(0, limit) });
}
