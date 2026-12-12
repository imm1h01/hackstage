import { Suspense } from "react";
import { notFound } from "next/navigation";
import { Compare, Forecast, Market, Rankings, Recommendations } from "@/components/intelligence-tools";
import { intelligenceRequest } from "@/lib/intelligence-api";
import { chartPoints, syntheticPredictions } from "@/lib/forecast-chart";
import {
  asOfDate, getArtistModule, getArtists, getCompare, getMarket, getRankings, getSyntheticHistory,
  horizonDays, syntheticProfile,
} from "@/lib/intelligence";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../loading";

const tools = ["rankings", "compare", "forecast", "market", "recommendations"];

export function generateStaticParams() {
  return tools.map((tool) => ({ tool }));
}

async function ToolData({ params, searchParams }) {
  await requirePlatformSession();
  const [{ tool }, query] = await Promise.all([params, searchParams]);
  if (!tools.includes(tool)) notFound();
  if (tool === "rankings") return <Rankings data={await getRankings(query.predictive === "1")} />;
  if (tool === "market") return <Market data={await getMarket(typeof query.genre === "string" ? query.genre.slice(0, 100) : undefined)} />;

  const artists = await getArtists();
  const tokens = (Array.isArray(query.artist) ? query.artist : [query.artist]).filter(Boolean);
  const selected = [...new Set(tokens)].slice(0, 5).filter((id) => artists.some((artist) => artist.id === id));
  const asOf = asOfDate(query.asOf);
  if (tool === "compare") {
    const [comparison, map] = await Promise.all([
      selected.length >= 2 ? getCompare(selected) : null,
      query.map === "1" ? intelligenceRequest("/similarity/map", { as_of: asOf }) : null,
    ]);
    return <Compare artists={artists} selected={selected} rows={comparison?.rows ?? []} result={comparison} map={map} demo />;
  }

  const id = selected[0];
  const base = id ? await syntheticProfile(id, { as_of: asOf, include: ["activity"] }) : null;
  const cutoff = base?.data?.as_of ?? asOf;
  const context = base?.data ? {
    artistId: id, datasetId: base.data.dataset_id, datasetRevision: base.data.dataset_revision,
    dataMode: "synthetic", metric: "streams", asOf: cutoff, windowDays: base.data.window_days,
    forecastHorizon: horizonDays(query.horizon), intervalLevel: query.interval === "95" ? 95 : 80,
    provenance: base.data.provenance,
  } : null;

  if (tool === "forecast") {
    const horizon = horizonDays(query.horizon);
    const interval = query.interval === "95" ? 95 : 80;
    const [history, forecast] = id ? await Promise.all([
      getSyntheticHistory(id, cutoff),
      getArtistModule(id, "forecast", { as_of: cutoff, horizon_days: horizon, interval_level: interval, metric: "streams" }, { forecast: true }),
    ]) : [null, null];
    const chartCutoff = cutoff ?? forecast?.data?.as_of ?? history?.data?.items.at(-1)?.date;
    const matching = forecast?.data && (forecast.data.as_of !== chartCutoff
      || (context && forecast.data.dataset_id !== context.datasetId))
      ? { status: "unavailable", reason: "Forecast returned a different dataset or cutoff." } : forecast;
    const observations = context && history?.data?.provenance.dataset_id !== context.datasetId ? [] : history?.data?.items ?? [];
    const points = chartPoints(observations, syntheticPredictions(matching?.data), {
      cutoff: chartCutoff, metric: "streams", provenance: history?.data?.provenance,
    });
    return <Forecast artists={artists} selected={id} history={history} forecast={matching} points={points}
      cutoff={chartCutoff} horizon={horizon} interval={interval} context={context} />;
  }

  const priority = ["high", "medium", "low"].includes(query.priority) ? query.priority : undefined;
  const recommendation = id ? await getArtistModule(id, "recommendations", { as_of: cutoff, priority }) : null;
  return <Recommendations artists={artists} selected={id} result={recommendation} context={context} priority={priority} />;
}

export default function IntelligenceToolPage({ params, searchParams }) {
  return <Suspense fallback={<Loading />}><ToolData params={params} searchParams={searchParams} /></Suspense>;
}
