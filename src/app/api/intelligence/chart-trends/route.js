import { chartAccess, denied, reply } from "@/lib/music-charts/access";
import { chartSources, getScopeSummary, isScope, chartScopes } from "@/lib/music-charts/server";

// Full ranking bundle of one scope: leaders, emerging, breakout, niche alerts, genre trends and source status.
// With ?source=, the rankings and genre trends use that scored source's charts only.
export async function GET(request) {
  if (!await chartAccess(request)) return denied();
  const params = request.nextUrl.searchParams;
  const scope = params.get("scope") ?? "global";
  if (!isScope(scope)) return reply({ error: "Unsupported scope.", scopes: chartScopes() }, 400);
  const source = params.get("source");
  const sources = chartSources().map(({ id }) => id);
  if (source !== null && !sources.includes(source)) return reply({ error: "Unsupported source.", sources }, 400);
  return reply(await getScopeSummary(scope, source));
}
