export async function register() {
  // Opt-in chart schedule for long-running self-hosted servers. Vercel deployments use vercel.json crons.
  if (process.env.NEXT_RUNTIME !== "nodejs" || process.env.VERCEL === "1") return;
  const hours = Number(process.env.VYBE_CHARTS_SCHEDULE_HOURS);
  if (!Number.isFinite(hours) || hours <= 0) return;
  const { startChartSchedule } = await import("./lib/music-charts/schedule.js");
  startChartSchedule(hours);
}
