import Link from "next/link";
import { intelligenceRequest } from "@/lib/intelligence-api";
import { realId } from "@/lib/intelligence-http";
import { asOfDate, getRealHistory, getRealModule, horizonDays } from "@/lib/intelligence";
import { chartPoints, realStreamingPredictions } from "@/lib/forecast-chart";
import { displayValue } from "@/lib/intelligence-values";
import { marketName, marketOptions } from "@/lib/market-preference";
import { getArtistChartFit, getChartFitRanking } from "@/lib/chart-fit";
import { labelCountry } from "@/lib/label-country";
import { ForecastEvidence } from "./analysis-details";
import { ArtistMarketFit, ArtistOpportunities, MarketIntro, marketHref, marketQuery } from "./market-intelligence";
import styles from "./market-intelligence.module.css";
import briefStyles from "./artist-brief.module.css";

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
  const request = compare ? await intelligenceRequest("/real/niche/catalog-summary")
    : await intelligenceRequest("/real/niche/artists", country ? { limit: 50, country } : { limit: 50 });
  const catalog = compare
    ? (request.data?.items ?? []).filter((row) => !country || row.country === country)
      .map(({ id, name, country }) => ({ artist_id: id, name, country })).sort((a, b) => a.name.localeCompare(b.name, "en"))
    : request.data?.items.map((record) => record.artist) ?? [];
  const visible = new Set(catalog.map(({ artist_id: id }) => id));
  const selected = await Promise.all(ids.filter((id) => !visible.has(id)).map(async (id) => {
    const result = await getRealModule(id, "");
    return result.data?.artist ?? { artist_id: id, name: "Selected artist" };
  }));
  const options = [...selected, ...catalog];
  return <form className={"panel tool-form " + styles.artistForm} action={path} key={JSON.stringify([ids, scope])}>
    {scope && <input type="hidden" name="scope" value={scope} />}
    {Array.from({ length: compare ? Math.max(ids.length, 3) : 1 }, (_, index) => <label key={index}>{compare ? "Artist " + (index + 1) : "Artist"}
      <select name="artist" defaultValue={ids[index] ?? ""} required={index < (compare ? 2 : 1)}>
        <option value="">{index < (compare ? 2 : 1) ? "Select an artist" : "Optional"}</option>
        {options.map((artist) => <option value={artist.artist_id} key={artist.artist_id}>
          {artist.name}{artist.country ? " · " + marketName(artist.country) : ""}
        </option>)}
      </select>
    </label>)}
    {children}
    <button className="primary-button">{compare ? "Compare" : "Show data"}</button>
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
    const artist = profile.data?.artist ?? record.data?.artist;
    return artist?.match_status === "verified_identity" ? { artist, record: record.data } : null;
  })) : [];
  const rows = selected.filter(Boolean);
  const country = rows[0]?.artist.country;
  const comparable = Boolean(country && rows.length >= 2 && rows.every(({ artist }) => artist.country === country));
  const reference = rows.find(({ record }) => record?.local_visibility && !record.local_visibility.reference_fallback)
    ?.record.local_visibility.reference_followers;
  return <div className={styles.page}>
    <MarketIntro title="Compare artists">Review releases, genres and known audience signals side by side.</MarketIntro>
    <ArtistForm path="/compare" ids={ids} compare />
    <section className="panel"><h2>Artist comparison</h2>
      {selected.some((entry) => !entry) && <p className={briefStyles.subtle} role="status">Some selected profiles could not be verified.</p>}
      {rows.length >= 2 ? <>
        <p className={briefStyles.subtle}>{comparable && Number.isFinite(reference)
          ? `Local visibility uses the same ${marketName(country)} reference where it is available.`
          : "These profiles have no shared local audience benchmark. Compare the recorded facts below."}</p>
        <div className={briefStyles.comparison}>{rows.map(({ artist, record }) => {
          const local = record?.local_visibility;
          const genres = record?.genres?.length ? record.genres.slice(0, 4).join(", ") : artist.genre;
          return <article key={artist.artist_id}>
            <h3><Link className="text-link" href={"/discover/" + encodeURIComponent(artist.artist_id)}>{artist.name}</Link></h3>
            <p className={briefStyles.subtle}>{[marketName(artist.country), artist.artist_type].filter(Boolean).join(" · ") || "Origin unavailable"}</p>
            <dl>
              <div><dt>Recorded genres</dt><dd>{genres || "Unavailable"}</dd></div>
              <div><dt>Verified releases</dt><dd>{displayValue(record?.releases?.filter((release) => release.music_verified).length)}</dd></div>
              <div><dt>Recorded followers</dt><dd>{displayValue(local?.followers)}</dd></div>
              {comparable && Number.isFinite(reference) && <div><dt>Local niche</dt>
                <dd>{!local?.reference_fallback && local?.reference_followers === reference ? displayValue(local.niche_score, "/100") : "Unavailable"}</dd></div>}
            </dl>
          </article>;
        })}</div>
      </> : <p className="empty">Select two distinct artists with verified profiles.</p>}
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
  const observed = history?.data?.availability?.status === "available";
  return <div className={styles.page}>
    <MarketIntro title="Forecast explorer">Review observed history and conditional forecasts for a verified artist.</MarketIntro>
    <ArtistForm path="/forecast" ids={ids}>
      <label>Horizon <select name="horizon" defaultValue={horizon}>{[7, 14, 30].map((days) => <option value={days} key={days}>{days} days</option>)}</select></label>
      <label>Historical cutoff <input name="asOf" type="date" defaultValue={asOf ?? ""} /></label>
    </ArtistForm>
    {id && !observed && <section className={"panel " + styles.panelBody}>
      <h2>Daily stream history unavailable</h2>
      <p className={styles.muted}>A listening forecast requires an authorized daily stream export for this artist.</p>
      <Link className="text-link" href={"/discover/" + encodeURIComponent(id)}>View artist profile</Link>
    </section>}
    {id && observed && <section className={"panel " + styles.panelBody}>
      <h2>{source}</h2>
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
