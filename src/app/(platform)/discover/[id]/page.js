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
import { chartPoints, publicInterestPredictions, realStreamingPredictions } from "@/lib/forecast-chart";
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

async function ListeningStats({ id }) {
  const result = await getRealModule(id, "listening");
  const listening = result.data;
  return <section className="panel"><h2>ListenBrainz community listening</h2>
    <p className="tool-note">Cumulative activity from the ListenBrainz community.</p>
    {listening?.availability.status !== "available" ? <DataState result={listening?.availability ?? result} href={`/discover/${id}`} />
      : <>
        <dl className="analysis-list">
          {listening.total_listens !== null && <div><dt>Total listens</dt><dd>{displayValue(listening.total_listens)}</dd></div>}
          {listening.unique_listeners !== null && <div><dt>Unique listeners</dt><dd>{displayValue(listening.unique_listeners)}</dd></div>}
        </dl>
        {[[listening.top_tracks, "Popular tracks", "recording"], [listening.top_release_groups, "Popular releases", "release-group"]]
          .map(([items, label, type]) => !!items?.length && <div key={type}><h3>{label}</h3>
            <ol>{items.map((item) => <li key={item.mbid}>
              <a href={`https://musicbrainz.org/${type}/${item.mbid}`}>{item.name}</a> · {displayValue(item.listens)} listens
            </li>)}</ol></div>)}
      </>}
    {listening?.retrieved_at && <p className="tool-note">Source: ListenBrainz · Retrieved <time dateTime={listening.retrieved_at}>
      {listening.retrieved_at.slice(0, 16).replace("T", " ")} UTC</time></p>}
  </section>;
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
  if (!profile) return <section className="panel"><h1>Real artist profile</h1>
    <DataState result={result.code === 404 ? { ...result, reason: "This artist identity could not be found. Try searching for the artist again." } : result}
      href={`/discover/${id}`} /><Link href="/discover?mode=real">Back to real artist search</Link></section>;
  const streaming = query.mode === "real_streaming";
  const dataMode = streaming ? "real_streaming" : "real_public_interest";
  const metric = streaming ? "streams" : "public_interest_views";
  const historyKey = streaming ? "history" : "public_interest_views";
  const forecastKey = streaming ? "streams_forecasting" : "public_interest_forecasting";
  const able = profile.capabilities[historyKey]?.status === "available" && (!streaming || !!profile.metrics.streams?.descriptive);
  const offset = typeof query.offset === "string" && /^\d{1,7}$/.test(query.offset) ? Number(query.offset) : 0;
  const asOf = asOfDate(query.asOf);
  const horizon = horizonDays(query.horizon);
  const history = able ? await getRealHistory(id, dataMode, asOf, offset) : null;
  const cutoff = history?.data?.as_of ?? asOf;
  const prefix = streaming ? "" : "public-interest/";
  const [trend, forecast, fit] = await Promise.all([
    able ? getRealModule(id, prefix + "intelligence", { as_of: cutoff }) : null,
    query.horizon && able && profile.capabilities[forecastKey]?.status === "available"
      ? getRealModule(id, prefix + "forecast", { as_of: cutoff, horizon_days: horizon }, { forecast: true }) : null,
    niche ? getArtistChartFit(scope, niche) : null,
  ]);
  const matchingForecast = forecast?.data && cutoff && forecast.data.as_of !== cutoff
    ? { status: "unavailable", reason: "Forecast returned a different historical cutoff. Retry the analysis." } : forecast;
  const provenance = history?.data?.provenance ?? (!streaming ? null : history?.data?.metrics?.streams);
  const artist = { ...normalizeArtist(profile), niche: !!niche, dataMode: !streaming && !able ? "real_metadata" : dataMode,
    metric: able ? metric : null, provenance, providerIds: profile.artist.provider_ids, capabilities: profile.capabilities,
    datasetId: streaming ? profile.dataset_id : null, datasetRevision: streaming ? profile.revision : provenance?.revision,
    asOf: cutoff, windowDays: trend?.data?.window_days, forecastHorizon: horizon };
  const source = streaming ? "Authorized streams per day" : "Wikimedia Analytics · English Wikipedia pageviews per day · CC0 1.0";
  const predictions = streaming ? realStreamingPredictions(matchingForecast?.data) : publicInterestPredictions(matchingForecast?.data);
  const series = chartPoints(history?.data?.items ?? [], predictions, { cutoff, metric, provenance });
  const trends = streaming ? trend?.data?.trend : trend?.data;
  const view = (params = {}) => `/discover/${id}?${new URLSearchParams({ mode: dataMode, ...(cutoff ? { asOf: cutoff } : {}),
    ...(offset ? { offset: String(offset) } : {}), ...market, ...params })}`;
  const { musicbrainz, wikidata } = profile.artist.provider_ids;
  const metadata = [profile.artist.artist_type, profile.artist.disambiguation].filter(Boolean).join(" · ");
  return <ArtistProfile artist={artist}>
    <SelectedArtist context={artistContext(artist)} />
    {metadata && <p>{metadata}</p>}
    <p className="tool-note">
      {musicbrainz && <a href={`https://musicbrainz.org/artist/${musicbrainz}`}>MusicBrainz artist</a>}
      {musicbrainz && wikidata && " · "}
      {wikidata && <a href={`https://www.wikidata.org/wiki/${wikidata}`}>Wikidata {wikidata}</a>}
    </p>
    <nav className="profile-actions" aria-label="Real artist metrics">
      <Link className={streaming ? "secondary-button" : "primary-button"} href={marketHref(`/discover/${id}`, market)}>Wikipedia pageviews</Link>
      <Link className={streaming ? "primary-button" : "secondary-button"} href={marketHref(`/discover/${id}`, { ...market, mode: "real_streaming" })}>Authorized music data</Link>
      <Link className="secondary-button" prefetch={false}
        href={`/studio?artist=${id}${cutoff ? `&asOf=${cutoff}` : ""}`}>Interpret in AI Studio</Link>
      {niche && <Link className="secondary-button" href={marketHref("/recommendations", { ...market, artist: id })}>View scouting recommendations</Link>}
      {niche && <Link className="secondary-button" prefetch={false}
        href={`/label?artist=${encodeURIComponent(id)}`}>Simulate a hypothetical campaign</Link>}
    </nav>
    {niche && <ArtistMarketFit result={fit} id={id} scope={scope} query={{ mode: query.mode === "real_streaming" ? "real_streaming" : undefined }} />}
    {niche && <NicheProfile record={niche} />}
    {(musicbrainz || wikidata) && <Suspense fallback={<p role="status">Loading ListenBrainz statistics…</p>}>
      <ListeningStats id={id} />
    </Suspense>}
    <section className="panel"><h2>{streaming ? "Historical music activity" : "Historical public interest"}</h2>
      {!streaming && <p className="tool-note">Public interest measures visits to an English Wikipedia article. Streaming analytics use a separate authorized dataset.</p>}
      {able ? <>
        {provenance?.period_start && <p>Source window {provenance.period_start} to {provenance.period_end} · {provenance.observed_days} / {provenance.expected_days} observed days</p>}
        {!streaming && provenance?.article_title && <p><a href={`https://en.wikipedia.org/wiki/${encodeURIComponent(provenance.article_title.replaceAll(" ", "_"))}`}>Wikipedia article</a></p>}
        {history?.data?.availability?.status !== "available" && <DataState result={history?.data?.availability ?? history} href={view()} />}
        <ForecastEvidence result={matchingForecast} series={series} cutoff={cutoff} source={source} href={view({ horizon })} />
        {history?.data?.total > history?.data?.limit && <nav className="profile-actions" aria-label="Observation pages">
          {offset > 0 && <Link className="secondary-button" href={view({ offset: Math.max(0, offset - history.data.limit) })}>Previous observations</Link>}
          {offset + history.data.limit < history.data.total && <Link className="secondary-button" href={view({ offset: offset + history.data.limit })}>Next observations</Link>}
        </nav>}
      </> : <DataState result={profile.capabilities[historyKey]} empty="History is unavailable." />}
      {!streaming && !able && <p>Historical public-interest forecasting is unavailable without sufficient verified English Wikipedia pageviews.</p>}
      {streaming && !able && <p>Authorized daily listening history is unavailable for this artist. An export with display permissions is required.</p>}
      {profile.capabilities[forecastKey]?.status === "available" && able && <nav className="profile-actions" aria-label="Forecast horizon">
        {[7, 14, 30].map((days) => <Link className={query.horizon && days === horizon ? "primary-button" : "secondary-button"}
          prefetch={false} key={days} href={view({ horizon: days })}>{days}-day forecast</Link>)}
      </nav>}
      {able && profile.capabilities[forecastKey]?.status !== "available" && <p>Forecast unavailable · {readable(profile.capabilities[forecastKey]?.reason)}</p>}
    </section>
    {trends && <section className="panel"><h2>{streaming ? "Streaming indicators" : "Public-interest indicators"}</h2>
      <p>{trends.window_days}-day window · Momentum {displayValue(trends.momentum_pct, "%")} · Acceleration {displayValue(trends.acceleration_pct_of_median_per_day, "% of median/day")} · Consistency {percent(trends.consistency)}</p>
      {!streaming && trends.positive_interval_fraction != null && <p>Rising intervals {percent(trends.positive_interval_fraction)}</p>}
      {!streaming && trends.daily_log_change_volatility != null && <p>Daily log-change volatility {displayValue(trends.daily_log_change_volatility)}</p>}
      {trends.anomalies.length ? <ul className="analysis-list">{trends.anomalies.map((row) => <li key={row.date}>
        {row.date} · {displayValue(streaming ? row.observed_streams : row.observed_views)} observed · {displayValue(streaming ? row.expected_streams : row.expected_views)} baseline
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

