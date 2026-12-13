import { chartAccess, denied, reply } from "@/lib/music-charts/access";
import { getScopeSummary, isScope, chartScopes } from "@/lib/music-charts/server";

// Full ranking bundle of one scope: leaders, emerging, breakout, niche alerts, genre trends and source status.
export async function GET(request) {
  if (!await chartAccess(request)) return denied();
  const scope = request.nextUrl.searchParams.get("scope") ?? "global";
  if (!isScope(scope)) return reply({ error: "Unsupported scope.", scopes: chartScopes() }, 400);
  return reply(await getScopeSummary(scope));
}
