// Collect the configured Apple Music, Deezer and YouTube charts once and refresh the stored rankings.
// Usage: npm run charts:collect [-- --regions=ro,global] [-- --json]
// Schedule it with cron, Windows Task Scheduler or GitHub Actions on hosts without Vercel Cron.
import { loadEnvFile } from "node:process";
import { collectCharts, collectionTargets } from "../src/lib/music-charts/collector.js";
import { createStoreFromEnv } from "../src/lib/music-charts/store.js";

try {
  loadEnvFile(new URL("../.env.local", import.meta.url));
} catch (error) {
  if (error.code !== "ENOENT") throw error;
}

const options = Object.fromEntries(process.argv.slice(2).map((argument) => {
  const [name, value = "true"] = argument.replace(/^--/, "").split("=");
  return [name, value];
}));
const env = options.regions ? { ...process.env, VYBE_CHART_REGIONS: options.regions } : process.env;

const store = await createStoreFromEnv(env);
const report = await collectCharts({ store, env, trigger: "cli", targets: collectionTargets(env), logger: options.json ? null : console });

if (options.json) {
  console.log(JSON.stringify(report, null, 2));
} else {
  console.log(`Store: ${JSON.stringify(report.store)}`);
  for (const result of report.results) {
    const detail = result.status === "ok" ? `${result.entryCount} entries, ${result.attempts} attempt(s)${result.changed ? "" : ", unchanged"}`
      : `${result.error?.code}: ${result.error?.message}${result.lastSuccessAt ? ` (keeping ${result.lastSuccessAt})` : ""}`;
    console.log(`${result.status.padEnd(14)} ${result.target.padEnd(15)} ${detail}`);
  }
  for (const [scope, summary] of Object.entries(report.scopes)) {
    console.log(`scope ${scope.padEnd(7)} ${summary.status}: ${summary.charts} charts, ${summary.artists} artists, ${summary.measuredGrowth} with measured growth`);
  }
}
process.exitCode = report.counts.ok + report.counts.stale > 0 ? 0 : 1;
