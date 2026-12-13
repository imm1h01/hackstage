import Link from "next/link";
import { intelligenceRequest } from "@/lib/intelligence-api";
import { realId } from "@/lib/intelligence-http";
import { asOfDate, getRealHistory, getRealModule, horizonDays } from "@/lib/intelligence";
import { chartPoints, publicInterestPredictions, realStreamingPredictions } from "@/lib/forecast-chart";
import { displayValue } from "@/lib/intelligence-values";
import { marketName, marketOptions } from "@/lib/market-preference";
import { getArtistChartFit, getChartFitRanking } from "@/lib/chart-fit";
import { DataState, ForecastEvidence } from "./analysis-details";
import { ArtistMarketFit, ArtistOpportunities, MarketIntro, marketHref, marketQuery } from "./market-intelligence";
import styles from "./market-intelligence.module.css";

function artistIds(value) {
  return [...new Set((Array.isArray(value) ? value : [value]).filter(realId))].slice(0, 5);
}

function CountryOption({ code, name }) {
  return <option value={code}>{name}</option>;
}

async function ArtistForm({ path, ids, scope, children, compare = false }) {
  const request = await intelligenceRequest("/real/niche/artists", { limit: 50 });
  const catalog = request.data?.items.map((record) => record.artist) ?? [];
  const visible = new Set(catalog.map(({ artist_id: id }) => id));
  const selected = await Promise.all(ids.filter((id) => !visible.has(id)).map(async (id) => {
    const result = await getRealModule(id, "");
    return result.data?.artist ?? { artist_id: id, name: "Selected artist" };
  }));
  const options = [...selected, ...catalog];
  return <form className={"panel tool-form " + styles.artistForm} action={path} key={JSON.stringify([ids, scope])}>
    {scope && <input type="hidden" name="scope" value={scope} />}
    {Array.from({ length: compare ? 5 : 1 }, (_, index) => <label key={index}>{compare ? "Artist " + (index + 1) : "Artist"}
      <select name="artist" defaultValue={ids[index] ?? ""} required={index < (compare ? 2 : 1)}>
        <option value="">{index < (compare ? 2 : 1) ? "Select an artist" : "Optional"}</option>
        {options.map((artist) => <option value={artist.artist_id} key={artist.artist_id}>
          {artist.name}{artist.country ? " · " + marketName(artist.country) : ""}
        </option>)}
      </select>
    </label>)}
    {children}
    <button className="primary-button">Show data</button>
    <p className={styles.muted}><Link className="text-link" href="/discover">Find another artist in Discover</Link></p>
  </form>;
}

export async function NicheRankings({ query }) {
  const filters = marketQuery(query);
  const result = await getChartFitRanking({ scope: filters.scope, artistCountry: filters.artist_country, limit: 24, offset: filters.offset });
  return <div className={styles.page}>
    <MarketIntro title="Artist rankings" path="/rankings" scope={filters.scope} query={{ artist_country: filters.artist_country }}>
      Rank underground artists by genre overlap with the Apple Music and Deezer charts VYBE collects.
    </MarketIntro>
    <form className={"panel tool-form " + styles.artistForm} action="/rankings" key={JSON.stringify(filters)}>
      <input type="hidden" name="scope" value={filters.scope} />
      <label>Niche artist’s country <select name="artist_country" defaultValue={filters.artist_country ?? ""}>
        <option value="">All countries</option>
        {marketOptions.map((option) => <CountryOption key={option.code} {...option} />)}
      </select></label>
      <button className="primary-button">Apply filter</button>
    </form>
    <ArtistOpportunities result={result} filters={filters} />
  </div>;
}

export async function ArtistComparison({ query }) {
  const ids = artistIds(query.artist);
  const selected = ids.length >= 2 ? await Promise.all(ids.map(async (id) => {
    const [profile, record, listening] = await Promise.all([
      getRealModule(id, ""), intelligenceRequest("/real/niche/artists/" + encodeURIComponent(id)), getRealModule(id, "listening"),
    ]);
    if (!profile.data) return null;
    return { artist: profile.data.artist, record: record.data, listening: listening.data };
  })) : [];
  const rows = selected.filter(Boolean);
  return <div className={styles.page}>
    <MarketIntro title="Compare artists">Compare verified genres, release evidence and listening from the same source.</MarketIntro>
    <ArtistForm path="/compare" ids={ids} compare />
    <section className="panel"><h2>Artist comparison</h2>
      {rows.length >= 2 ? <div className="tool-table" tabIndex={0}><table>
        <thead><tr><th scope="col">Artist</th><th scope="col">Country</th><th scope="col">Recorded genres</th>
          <th scope="col">Verified releases</th><th scope="col">ListenBrainz listens</th><th scope="col">ListenBrainz listeners</th></tr></thead>
        <tbody>{rows.map(({ artist, record, listening }) => <tr key={artist.artist_id}>
          <th scope="row"><Link className="text-link" href={"/discover/" + encodeURIComponent(artist.artist_id)}>{artist.name}</Link></th>
          <td>{marketName(artist.country) || "Unavailable"}</td>
          <td>{(record?.genres?.length ? record.genres.join(" · ") : artist.genre) || "Unavailable"}</td>
          <td>{displayValue(record?.releases.length)}</td>
          <td>{displayValue(listening?.total_listens)}</td><td>{displayValue(listening?.unique_listeners)}</td>
        </tr>)}</tbody>
      </table></div> : <p className="empty">Select at least two distinct artists with verified profiles.</p>}
      {rows.length >= 2 && <p className={styles.muted}>ListenBrainz counts reflect cumulative activity in its community. An unavailable value is not a zero.</p>}
    </section>
  </div>;
}

export async function ArtistForecast({ query }) {
  const ids = artistIds(query.artist).slice(0, 1);
  const [id] = ids;
  const horizon = horizonDays(query.horizon);
  const asOf = asOfDate(query.asOf);
  const streaming = query.metric === "streams";
  const metric = streaming ? "streams" : "public_interest_views";
  const mode = streaming ? "real_streaming" : "real_public_interest";
  const [history, forecast] = id ? await Promise.all([
    getRealHistory(id, mode, asOf),
    getRealModule(id, streaming ? "forecast" : "public-interest/forecast", {
      as_of: asOf, horizon_days: horizon, ...(streaming ? { metric: "streams" } : {}),
    }, { forecast: true }),
  ]) : [null, null];
  const cutoff = history?.data?.as_of ?? asOf;
  const aligned = forecast?.data && cutoff && forecast.data.as_of !== cutoff
    ? { status: "unavailable", reason: "Forecast returned a different historical cutoff." } : forecast;
  const predictions = streaming ? realStreamingPredictions(aligned?.data) : publicInterestPredictions(aligned?.data);
  const provenance = history?.data?.provenance ?? (streaming ? history?.data?.metrics?.streams : null);
  const points = chartPoints(history?.data?.items ?? [], predictions, { cutoff, metric, provenance });
  const path = marketHref("/forecast", { artist: id, metric, horizon, asOf });
  const source = streaming ? "Authorized daily streams" : "English Wikipedia daily pageviews";
  return <div className={styles.page}>
    <MarketIntro title="Forecast explorer">Review observed history and conditional forecasts for a verified artist.</MarketIntro>
    <ArtistForm path="/forecast" ids={ids}>
      <label>Metric <select name="metric" defaultValue={metric}><option value="public_interest_views">Wikipedia pageviews</option><option value="streams">Authorized streams</option></select></label>
      <label>Horizon <select name="horizon" defaultValue={horizon}>{[7, 14, 30].map((days) => <option value={days} key={days}>{days} days</option>)}</select></label>
      <label>Historical cutoff <input name="asOf" type="date" defaultValue={asOf ?? ""} /></label>
    </ArtistForm>
    {id && <section className={"panel " + styles.panelBody}>
      <h2>{source}</h2>
      <p className={styles.muted}>{streaming ? "Streams come from an authorized export when available."
        : "Wikipedia pageviews measure public interest separately from listening."}</p>
      {history?.data?.availability?.status !== "available" && <DataState result={history?.data?.availability ?? history} />}
      <ForecastEvidence result={aligned} series={points} cutoff={cutoff} source={source} href={path} brief>
        {points.length > 0 && <div className="tool-table" tabIndex={0}><table>
          <thead><tr><th scope="col">Date</th><th scope="col">Observed</th><th scope="col">Projected</th></tr></thead>
          <tbody>{points.map((point) => <tr key={point.date}><td>{point.date}</td>
            <td>{displayValue(point.actual)}</td><td>{displayValue(point.predicted)}</td></tr>)}</tbody>
        </table></div>}
      </ForecastEvidence>
      <Link className="text-link" href={"/discover/" + encodeURIComponent(id)}>Artist profile</Link>
    </section>}
  </div>;
}

export async function ArtistRecommendations({ query }) {
  const ids = artistIds(query.artist).slice(0, 1);
  const [id] = ids;
  const { scope } = marketQuery(query);
  const record = id ? await intelligenceRequest("/real/niche/artists/" + encodeURIComponent(id)) : null;
  const result = !record ? null : record.data ? await getArtistChartFit(scope, record.data)
    : { status: "unavailable", reason: record.code === 404 ? "This artist is not in the underground catalog, so chart fit is unavailable." : record.reason };
  return <div className={styles.page}>
    <MarketIntro title="Recommendations" path="/recommendations" scope={scope} query={{ artist: id }}>
      Review chart fit with the Apple Music and Deezer charts VYBE collects before choosing comparable releases.
    </MarketIntro>
    <ArtistForm path="/recommendations" ids={ids} scope={scope} />
    {id && <ArtistMarketFit result={result} id={id} scope={scope} recommendations />}
  </div>;
}
