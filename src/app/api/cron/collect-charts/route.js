import { hasCronSecret, reply } from "@/lib/music-charts/access";
import { runChartCollection } from "@/lib/music-charts/server";

export const maxDuration = 60;

// Vercel Cron calls this path with "Authorization: Bearer <CRON_SECRET>". See vercel.json.
export async function GET(request) {
  if ((process.env.CRON_SECRET?.trim().length ?? 0) < 16) {
    return reply({ error: "Set CRON_SECRET (at least 16 characters) to enable chart collection." }, 503);
  }
  if (!hasCronSecret(request)) return reply({ error: "Invalid or missing CRON_SECRET bearer token." }, 401, { "WWW-Authenticate": "Bearer" });
  const trigger = request.headers.get("x-vercel-cron-schedule") ? "vercel-cron" : "http";
  try {
    const report = await runChartCollection(trigger, { signal: request.signal });
    return reply(report, report.counts.ok > 0 || report.counts.stale > 0 ? 200 : 502);
  } catch (error) {
    console.error("[music-charts] collection failed", error);
    return reply({ error: "Chart collection failed before completion.", code: error?.name ?? "Error" }, 500);
  }
}
