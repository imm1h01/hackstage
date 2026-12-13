import Link from "next/link";
import { intelligenceRequest } from "@/lib/intelligence-api";
import { realId } from "@/lib/intelligence-http";
import { asOfDate, getRealHistory, getRealModule, horizonDays } from "@/lib/intelligence";
import { chartPoints, realStreamingPredictions } from "@/lib/forecast-chart";
import { displayValue } from "@/lib/intelligence-values";
import { marketName, marketOptions } from "@/lib/market-preference";
import { getArtistChartFit, getChartFitRanking } from "@/lib/chart-fit";
import { labelCountry } from "@/lib/label-country";
import { DataState, ForecastEvidence } from "./analysis-details";
import { ActivityChart } from "./activity-chart";
import { simulateStreams } from "@/lib/simulated-streams";
import { ArtistMarketFit, ArtistOpportunities, MarketIntro, marketHref, marketQuery } from "./market-intelligence";
import styles from "./market-intelligence.module.css";

function artistIds(value) {
  return [...new Set((Array.isArray(value) ? value : [value]).filter(realId))].slice(0, 5);
}

function CountryOption({ code, name }) {
  return <option value={code}>{name}</option>;
}

/** Labels sign only artists from their primary market, so artist lists show only that country. */
export function LabelMarketNote({ country }) {
  return country
    ? <p className={"panel " + styles.muted}>Showing only artists from {marketName(country)}, your label’s primary market: a label signs artists from its own market. Change it in <Link className="text-link" href="/cont">My account</Link>.</p>
    : <p className={"panel " + styles.muted}>Set your primary market to a country in <Link className="text-link" href="/cont">My account</Link> to see only the artists your label can sign.</p>;
}

async function ArtistForm({ path, ids, scope, children, compare = false }) {
  const country = await labelCountry();
  const request = await intelligenceRequest("/real/niche/artists", country ? { limit: 50, country } : { limit: 50 });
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
  const country = await labelCountry();
  const filters = marketQuery(query);
  if (country) filters.artist_country = country;
  const result = await getChartFitRanking({ scope: filters.scope, artistCountry: filters.artist_country, limit: 24, offset: filters.offset });
  return <div className={styles.page}>
    <MarketIntro title="Artist rankings" path="/rankings" scope={filters.scope} query={country ? {} : { artist_country: filters.artist_country }}>
      Underground artists {country ? "from " + marketName(country) + " " : ""}who are not yet known in their own country, ranked by how well they fit the selected market’s charts.
    </MarketIntro>
    <LabelMarketNote country={country} />
    {!country && <form className={"panel tool-form " + styles.artistForm} action="/rankings" key={JSON.stringify(filters)}>
      <input type="hidden" name="scope" value={filters.scope} />
      <label>Niche artist’s country <select name="artist_country" defaultValue={filters.artist_country ?? ""}>
        <option value="">All countries</option>
        {marketOptions.map((option) => <CountryOption key={option.code} {...option} />)}
      </select></label>
      <button className="primary-button">Apply filter</button>
    </form>}
    <ArtistOpportunities result={result} filters={filters} />
  </div>;
}

export async function ArtistComparison({ query }) {
  const ids = artistIds(query.artist);
  const selected = ids.length >= 2 ? await Promise.all(ids.map(async (id) => {
    const [profile, record] = await Promise.all([
      getRealModule(id, ""), intelligenceRequest("/real/niche/artists/" + encodeURIComponent(id)),
    ]);
    if (!profile.data) return null;
    return { artist: profile.data.artist, record: record.data };
  })) : [];
  const rows = selected.filter(Boolean);
  return <div className={styles.page}>
    <MarketIntro title="Compare artists">Compare genres, releases, followers and how niche each artist is in their own country.</MarketIntro>
    <ArtistForm path="/compare" ids={ids} compare />
    <section className="panel"><h2>Artist comparison</h2>
      {rows.length >= 2 ? <div className="tool-table" tabIndex={0}><table>
        <thead><tr><th scope="col">Artist</th><th scope="col">Country</th><th scope="col">Recorded genres</th>
          <th scope="col">Verified releases</th><th scope="col">Followers</th><th scope="col">Local niche</th><th scope="col">Latest release</th></tr></thead>
        <tbody>{rows.map(({ artist, record }) => <tr key={artist.artist_id}>
          <th scope="row"><Link className="text-link" href={"/discover/" + encodeURIComponent(artist.artist_id)}>{artist.name}</Link></th>
          <td>{marketName(artist.country) || "Unavailable"}</td>
          <td>{(record?.genres?.length ? record.genres.join(" · ") : artist.genre) || "Unavailable"}</td>
          <td>{displayValue(record?.releases.length)}</td>
          <td>{displayValue(record?.local_visibility?.followers)}</td><td>{displayValue(record?.local_visibility?.niche_score, "/100")}</td>
          <td>{record?.streaming?.latest_release ?? "Unavailable"}</td>
        </tr>)}</tbody>
      </table></div> : <p className="empty">Select at least two distinct artists with verified profiles.</p>}
      {rows.length >= 2 && <p className={styles.muted}>Local niche is 100 without followers and 0 at the followers of the artists charting in the artist’s own country. An unavailable value is not a zero.</p>}
    </section>
  </div>;
}

export async function ArtistForecast({ query }) {
  const ids = artistIds(query.artist).slice(0, 1);
  const [id] = ids;
  const horizon = horizonDays(query.horizon);
  const asOf = asOfDate(query.asOf);
  // Forecasts use authorized daily streams only.
  const metric = "streams";
  const [history, forecast] = id ? await Promise.all([
    getRealHistory(id, "real_streaming", asOf),
    getRealModule(id, "forecast", { as_of: asOf, horizon_days: horizon, metric }, { forecast: true }),
  ]) : [null, null];
  const cutoff = history?.data?.as_of ?? asOf;
  const aligned = forecast?.data && cutoff && forecast.data.as_of !== cutoff
    ? { status: "unavailable", reason: "Forecast returned a different historical cutoff." } : forecast;
  const predictions = realStreamingPredictions(aligned?.data);
  const provenance = history?.data?.provenance ?? history?.data?.metrics?.streams;
  const points = chartPoints(history?.data?.items ?? [], predictions, { cutoff, metric, provenance });
  const path = marketHref("/forecast", { artist: id, metric, horizon, asOf });
  const source = "Authorized daily streams";
  // Without a supplied export, show a clearly labelled simulated scenario instead of an empty page.
  const observed = history?.data?.availability?.status === "available";
  const record = id && !observed ? await intelligenceRequest("/real/niche/artists/" + encodeURIComponent(id)) : null;
  const simulation = id && !observed ? simulateStreams(id, {
    followers: record?.data?.local_visibility?.followers ?? null,
    end: asOf ?? new Date().toISOString().slice(0, 10), horizon,
  }) : null;
  const simulatedPoints = simulation ? chartPoints(simulation.history, simulation.predictions, { cutoff: null, metric, provenance: { source: "simulated", version: simulation.version } }) : [];
  return <div className={styles.page}>
    <MarketIntro title="Forecast explorer">Review observed history and conditional forecasts for a verified artist.</MarketIntro>
    <ArtistForm path="/forecast" ids={ids}>
      <label>Horizon <select name="horizon" defaultValue={horizon}>{[7, 14, 30].map((days) => <option value={days} key={days}>{days} days</option>)}</select></label>
      <label>Historical cutoff <input name="asOf" type="date" defaultValue={asOf ?? ""} /></label>
    </ArtistForm>
    {simulation && <section className={"panel " + styles.panelBody}>
      <h2>Daily streams · {horizon}-day forecast</h2>
      {}
      <ActivityChart points={simulatedPoints} title="Daily streams" source="Modelled estimate" />
    </section>}
    {id && observed && <section className={"panel " + styles.panelBody}>
      <h2>{source}</h2>
      <p className={styles.muted}>Forecasts need this artist’s past daily streams. No public source publishes them for underground artists and VYBE does not estimate them, so a forecast appears only for an artist whose own daily stream export has been supplied.</p>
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
      Review how an underground artist fits a market’s charts before choosing comparable releases.
    </MarketIntro>
    <ArtistForm path="/recommendations" ids={ids} scope={scope} />
    {id && <ArtistMarketFit result={result} id={id} scope={scope} recommendations />}
  </div>;
}
