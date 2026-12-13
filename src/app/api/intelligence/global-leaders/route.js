import { chartAccess, denied, limitParameter, reply } from "@/lib/music-charts/access";
import { scopeResponse } from "@/lib/music-charts/responses";
import { getScopeSummary } from "@/lib/music-charts/server";

// Artists leading the global mix of Deezer Top Worldwide and the Apple and YouTube charts of US, UK, DE and FR.
export async function GET(request) {
  if (!await chartAccess(request)) return denied();
  const limit = limitParameter(request.nextUrl.searchParams.get("limit"));
  if (limit === null) return reply({ error: "limit must be an integer from 1 to 40." }, 400);
  return reply(scopeResponse(await getScopeSummary("global"), "leaders", limit));
}
