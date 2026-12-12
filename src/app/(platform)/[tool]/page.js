import { Suspense } from "react";
import { notFound } from "next/navigation";
import { Compare, Forecast, Market, Rankings, Recommendations } from "@/components/intelligence-tools";
import { normalizeNotes, number, payload, records, score, text } from "@/lib/intelligence-api";
import { demoMode, getArtistById, getArtistModule, getArtists, getMarket, getRankings } from "@/lib/intelligence";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../loading";

const tools = ["rankings", "compare", "forecast", "market", "recommendations"];

export function generateStaticParams() {
  return tools.map((tool) => ({ tool }));
}

function historyRows(result) {
  return (records(result.data, "history", "observations", "points") ?? []).flatMap((point) => {
    const date = text(point?.date);
    if (!date) return [];
    return [{ date, momentum: score(point.momentum ?? point.metrics?.momentum), streams: number(point.daily_streams ?? point.metrics?.daily_streams) }];
  });
}

function forecastRows(result) {
  const data = payload(result.data);
  const rows = (records(result.data, "predictions", "forecast", "points") ?? []).flatMap((point) => {
    const date = text(point?.date);
    return date ? [{ date, value: number(point.predicted_value ?? point.value), lower: number(point.lower_bound), upper: number(point.upper_bound) }] : [];
  });
  return { status: result.status, rows, metric: text(data?.metric), unit: text(data?.unit) };
}

async function ToolData({ params, searchParams }) {
  await requirePlatformSession();
  const { tool } = await params;
  if (!tools.includes(tool)) notFound();
  if (tool === "rankings") return <Rankings data={await getRankings()} demo={demoMode} />;
  if (tool === "market") return <Market data={await getMarket()} demo={demoMode} />;

  const [query, artists] = await Promise.all([searchParams, getArtists()]);
  const tokens = (Array.isArray(query.artist) ? query.artist : [query.artist]).filter(Boolean);
  const selected = [...new Set(tokens)].slice(0, 5).filter((id) => artists.some((artist) => artist.id === id));
  if (tool === "compare") {
    const results = selected.length >= 2 ? await Promise.all(selected.map((id) => getArtistById(id))) : [];
    return <Compare artists={artists} selected={selected} rows={results.filter(Boolean)} demo={demoMode} />;
  }

  const id = selected[0];
  if (tool === "forecast") {
    let data;
    if (id) {
      const [history, forecast] = await Promise.all([getArtistModule(id, "history"), getArtistModule(id, "forecast")]);
      const rows = demoMode ? (artists.find((artist) => artist.id === id)?.trend_history ?? [])
        .map(({ date, value }) => ({ date, momentum: value })) : historyRows(history);
      data = { history: { status: demoMode ? "ready" : history.status, rows }, forecast: forecastRows(forecast) };
    }
    return <Forecast artists={artists} selected={id} data={data} demo={demoMode} />;
  }

  const recommendation = id ? await getArtistModule(id, "recommendations") : null;
  return <Recommendations artists={artists} selected={id} demo={demoMode}
    data={{ status: recommendation?.status, rows: normalizeNotes(recommendation?.data, "recommendations") }} />;
}

export default function IntelligenceToolPage({ params, searchParams }) {
  return <Suspense fallback={<Loading />}><ToolData params={params} searchParams={searchParams} /></Suspense>;
}
