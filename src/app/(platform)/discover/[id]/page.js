import { Suspense } from "react";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ArtistProfile } from "@/components/intelligence";
import { ArtistMarketFit, marketHref, marketQuery } from "@/components/market-intelligence";
import { NicheProfile } from "@/components/niche-catalog";
import { SelectedArtist } from "@/components/artist-selection";
import { DataState, ForecastEvidence } from "@/components/analysis-details";
import { getArtistChartFit } from "@/lib/chart-fit";
import { intelligenceRequest, normalizeArtist } from "@/lib/intelligence-api";
import { realId } from "@/lib/intelligence-http";
import { asOfDate, getRealHistory, getRealModule, horizonDays } from "@/lib/intelligence";
import { chartPoints, realStreamingPredictions } from "@/lib/forecast-chart";
import { displayValue, percent, readable } from "@/lib/intelligence-values";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../../loading";

function artistContext(artist) {
  return {
    artistId: artist.id, dataMode: artist.dataMode, metric: artist.metric, datasetId: artist.datasetId,
    datasetRevision: artist.datasetRevision, provenance: artist.provenance, asOf: artist.asOf,
    windowDays: artist.windowDays, forecastHorizon: artist.forecastHorizon, intervalLevel: artist.intervalLevel,
    name: artist.name, providerIds: artist.providerIds, capabilities: artist.capabilities,
  };
}

async function RealArtist({ id, query }) {
  const { scope } = marketQuery(query);
  const market = typeof query.scope === "string" ? { scope } : {};
  const [result, nicheResult] = await Promise.all([
    getRealModule(id, ""),
    intelligenceRequest(`/real/niche/artists/${encodeURIComponent(id)}`),
  ]);
  const niche = nicheResult.data;
  const profile = result.data;
  if (!profile) return <section className="panel"><h1>Artist profile</h1>
    <DataState result={result.code === 404 ? { ...result, reason: "This artist could not be found. Return to Discover and open the artist again." } : result}
      href={`/discover/${id}`} /><Link href="/discover">Back to Discover</Link></section>;
  // Listening history and forecasts use the artist's authorized daily stream export only.
  const able = profile.capabilities.history?.status === "available" && !!profile.metrics.streams?.descriptive;
  const offset = typeof query.offset === "string" && /^\d{1,7}$/.test(query.offset) ? Number(query.offset) : 0;
  const asOf = asOfDate(query.asOf);
  const horizon = horizonDays(query.horizon);
  const history = able ? await getRealHistory(id, "real_streaming", asOf, offset) : null;
  const cutoff = history?.data?.as_of ?? asOf;
  const forecastable = able && profile.capabilities.streams_forecasting?.status === "available";
  const [trend, forecast, fit] = await Promise.all([
    able ? getRealModule(id, "intelligence", { as_of: cutoff }) : null,
    query.horizon && forecastable ? getRealModule(id, "forecast", { as_of: cutoff, horizon_days: horizon }, { forecast: true }) : null,
    niche ? getArtistChartFit(scope, niche) : null,
  ]);
  const matchingForecast = forecast?.data && cutoff && forecast.data.as_of !== cutoff
    ? { status: "unavailable", reason: "Forecast returned a different historical cutoff. Retry the analysis." } : forecast;
  const provenance = history?.data?.provenance ?? history?.data?.metrics?.streams ?? null;
  const artist = { ...normalizeArtist(profile), niche: !!niche, dataMode: able ? "real_streaming" : "real_metadata",
    metric: able ? "streams" : null, provenance, providerIds: profile.artist.provider_ids, capabilities: profile.capabilities,
    datasetId: able ? profile.dataset_id : null, datasetRevision: able ? profile.revision : null,
    asOf: cutoff, windowDays: trend?.data?.window_days, forecastHorizon: horizon };
  const series = chartPoints(history?.data?.items ?? [], realStreamingPredictions(matchingForecast?.data), { cutoff, metric: "streams", provenance });
  const trends = trend?.data?.trend;
  const view = (params = {}) => `/discover/${id}?${new URLSearchParams({ ...(cutoff ? { asOf: cutoff } : {}),
    ...(offset ? { offset: String(offset) } : {}), ...market, ...params })}`;
  const metadata = [profile.artist.artist_type, profile.artist.disambiguation].filter(Boolean).join(" · ");
  return <ArtistProfile artist={artist}>
    <SelectedArtist context={artistContext(artist)} />
    {metadata && <p>{metadata}</p>}
    <nav className="profile-actions" aria-label="Artist actions">
      <Link className="secondary-button" prefetch={false}
        href={`/studio?artist=${id}${cutoff ? `&asOf=${cutoff}` : ""}`}>Interpret in AI Studio</Link>
      {niche && <Link className="secondary-button" href={marketHref("/recommendations", { ...market, artist: id })}>View scouting recommendations</Link>}
      {niche && <Link className="secondary-button" prefetch={false}
        href={`/label?artist=${encodeURIComponent(id)}`}>Simulate a hypothetical campaign</Link>}
    </nav>
    {niche && <ArtistMarketFit result={fit} id={id} scope={scope} />}
    {niche && <NicheProfile record={niche} />}
    <section className="panel"><h2>Historical music activity</h2>
      {able ? <>
        {provenance?.period_start && <p>Source window {provenance.period_start} to {provenance.period_end} · {provenance.observed_days} / {provenance.expected_days} observed days</p>}
        {history?.data?.availability?.status !== "available" && <DataState result={history?.data?.availability ?? history} href={view()} />}
        <ForecastEvidence result={matchingForecast} series={series} cutoff={cutoff} source="Authorized streams per day" href={view({ horizon })} />
        {history?.data?.total > history?.data?.limit && <nav className="profile-actions" aria-label="Observation pages">
          {offset > 0 && <Link className="secondary-button" href={view({ offset: Math.max(0, offset - history.data.limit) })}>Previous observations</Link>}
          {offset + history.data.limit < history.data.total && <Link className="secondary-button" href={view({ offset: offset + history.data.limit })}>Next observations</Link>}
        </nav>}
      </> : <p>Daily listening history is unavailable for this artist. It needs the artist&apos;s own stream export with display permissions.</p>}
      {forecastable && <nav className="profile-actions" aria-label="Forecast horizon">
        {[7, 14, 30].map((days) => <Link className={query.horizon && days === horizon ? "primary-button" : "secondary-button"}
          prefetch={false} key={days} href={view({ horizon: days })}>{days}-day forecast</Link>)}
      </nav>}
      {able && !forecastable && <p>Forecast unavailable · {readable(profile.capabilities.streams_forecasting?.reason)}</p>}
    </section>
    {trends && <section className="panel"><h2>Streaming indicators</h2>
      <p>{trends.window_days}-day window · Momentum {displayValue(trends.momentum_pct, "%")} · Acceleration {displayValue(trends.acceleration_pct_of_median_per_day, "% of median/day")} · Consistency {percent(trends.consistency)}</p>
      {trends.anomalies.length ? <ul className="analysis-list">{trends.anomalies.map((row) => <li key={row.date}>
        {row.date} · {displayValue(row.observed_streams)} observed · {displayValue(row.expected_streams)} baseline
      </li>)}</ul> : <p>No anomalies reported in this window.</p>}
      <ul>{trends.limitations.map((line) => <li key={line}>{line}</li>)}</ul>
    </section>}
    {able && !trends && <section className="panel"><h2>Trend indicators</h2><DataState result={trend} href={view()} /></section>}
  </ArtistProfile>;
}

async function ProfileData({ params, searchParams }) {
  await requirePlatformSession();
  const [{ id }, query] = await Promise.all([params, searchParams]);
  if (realId(id)) return <RealArtist id={id} query={query} />;
  notFound();
}

export default function ProfilePage({ params, searchParams }) {
  return <Suspense fallback={<Loading />}><ProfileData params={params} searchParams={searchParams} /></Suspense>;
}
