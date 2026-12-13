import { collectCharts } from "./collector.js";
import { createStoreFromEnv } from "./store.js";

const key = Symbol.for("vybe.music-charts.schedule");

/**
 * In-process schedule for long-running self-hosted servers (Docker Compose, `next start`).
 * Vercel uses Vercel Cron instead, because serverless instances do not keep timers alive.
 */
export function startChartSchedule(hours, { env = process.env, logger = console } = {}) {
  if (globalThis[key]) return globalThis[key];
  const interval = Math.max(1, Math.min(24, hours)) * 3_600_000;
  let running = false;
  async function run(trigger) {
    if (running) return;
    running = true;
    try {
      const store = await createStoreFromEnv(env);
      const latest = (await store.read("runs"))?.runs?.[0];
      // Skip the start-up run when a recent collection already exists, e.g. after a restart.
      if (trigger === "startup" && latest && Date.now() - Date.parse(latest.finishedAt) < interval) return;
      await collectCharts({ store, env, trigger, logger });
    } catch (error) {
      logger.error?.("[music-charts] scheduled collection failed", error);
    } finally {
      running = false;
    }
  }
  const startup = setTimeout(() => run("startup"), 15_000);
  const timer = setInterval(() => run("internal-schedule"), interval);
  startup.unref?.();
  timer.unref?.();
  logger.info?.(`[music-charts] collecting every ${interval / 3_600_000} h inside this server`);
  globalThis[key] = { startup, timer, interval };
  return globalThis[key];
}
