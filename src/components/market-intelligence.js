import Link from "next/link";
import { ArrowUpRightIcon } from "@phosphor-icons/react/ssr";
import { intelligenceRequest } from "@/lib/intelligence-api";
import { displayValue, readable } from "@/lib/intelligence-values";
import { defaultMarket, marketCode, marketName, marketRegion } from "@/lib/market-preference";
import { DataState } from "./analysis-details";
import { MarketPreference } from "./market-preference";
import styles from "./market-intelligence.module.css";

const date = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeZone: "UTC" });

export function marketQuery(query) {
  const country = query.country === defaultMarket ? defaultMarket : marketCode(query.country);
  const artistCountry = marketCode(query.artist_country);
  const region = country === defaultMarket ? undefined : marketRegion(query.region);
  const artistRegion = marketRegion(query.artist_region);
  const offset = typeof query.offset === "string" && /^\d{1,7}$/.test(query.offset) ? Number(query.offset) : 0;
  return { country, artist_country: artistCountry, region, artist_region: artistRegion, offset };
}

export function marketParameters(filters) {
  return { ...filters, country: marketCode(filters.country) };
}

export function marketHref(path, query = {}) {
  const parameters = new URLSearchParams(Object.entries(query).filter(([, value]) => value != null && value !== "" && value !== 0));
  return parameters.size ? path + "?" + parameters.toString() : path;
}

function providerUrl(value) {
  try {
    const url = new URL(value);
    if (url.protocol === "https:" && !url.username && !url.password) return url.href;
  } catch {
    return undefined;
  }
}

function DateLabel({ value }) {
  const time = Date.parse(value);
  return Number.isFinite(time) ? <time dateTime={value}>{date.format(time)}</time> : null;
}

export function MarketSource({ chart }) {
  const source = providerUrl(chart?.source_url);
  const requested = chart?.market ? marketName(chart.market) : chart?.requested_region;
  const actual = chart?.benchmark_scope === "country" ? marketName(chart.benchmark_country)
    : chart?.benchmark_scope === "region" ? chart.benchmark_region : "Worldwide";
  if (!chart?.source) return null;
  return <p className={styles.source}>
    {source ? <a href={source} target="_blank" rel="noopener noreferrer">{chart.source} <ArrowUpRightIcon size={12} aria-hidden="true" /></a> : <span>{chart.source}</span>}
    {chart.benchmark_scope && <span>
      {chart.benchmark_scope === "global" ? "Worldwide sample" : `Artists from ${actual}`}
      {requested && requested !== actual && ` · Fallback for ${requested} (limited local genre coverage)`}
    </span>}
    {chart.period_start && chart.period_end && <span><DateLabel value={chart.period_start} /> – <DateLabel value={chart.period_end} /></span>}
    {chart.observed_at && <span>Retrieved <DateLabel value={chart.observed_at} /></span>}
  </p>;
}

export function MarketIntro({ title, children, country, region, chooseMarket = true }) {
  return <header className={styles.intro}>
    <div><h1>{title}</h1>{children && <p>{children}</p>}</div>
    {chooseMarket && <MarketPreference chartCountry={country} chartRegion={region} />}
  </header>;
}

function GenreList({ chart, compact }) {
  const genres = chart.genres.slice(0, compact ? 5 : 12);
  const maximum = Math.max(...genres.map((genre) => genre.listen_count), 1);
  return <section className="panel" aria-labelledby="market-genres">
    <header className={styles.heading}><div><h2 id="market-genres">Most listened genres</h2><p>Community listens grouped by artists’ MusicBrainz tags. Genres can overlap.</p></div></header>
    {genres.length ? <ul className={`${styles.chartRows} ${styles.genres}`}>{genres.map(({ name, listen_count: count, artist_count: artists }) =>
      <li className={styles.genre} key={name}>
        <div className={styles.row}><strong>{name}</strong><span>{displayValue(count)} listens{artists != null && <> · {displayValue(artists)} artists</>}</span></div>
        <progress value={count} max={maximum} aria-label={`${name} community listens relative to the leading genre`} />
      </li>)}</ul> : <p className="empty">The chart did not publish genre tags.</p>}
  </section>;
}

function RankedList({ rows }) {
  return <section className="panel">
    <header className={styles.heading}><div><h2>Most listened artists</h2><p>Positions reflect the worldwide ListenBrainz chart. Counts are community listens.</p></div></header>
    {rows.length ? <ol className={styles.chartRows}>{rows.map((entry) => {
      const url = providerUrl(entry.url);
      const context = [marketName(entry.country), ...entry.genres].filter(Boolean).join(" · ");
      return <li key={entry.rank + entry.name}>
        <span className={styles.rank} aria-label={`Rank ${entry.rank}`}>{entry.rank}</span>
        <div><strong>{url ? <a href={url} target="_blank" rel="noopener noreferrer">{entry.name}</a> : entry.name}</strong>
          {context && <small>{context}</small>}</div>
        <span>{displayValue(entry.listen_count)} listens</span>
      </li>;
    })}</ol> : <p className="empty">No results were published by this source.</p>}
  </section>;
}

export function MarketCharts({ result, href, compact = false }) {
  const chart = result?.data;
  const available = chart?.status === "available";
  return <>
    {available ? <>
      <MarketSource chart={chart} />
      <div className={styles.grid}><GenreList chart={chart} compact={compact} />
        <RankedList rows={chart.artists.slice(0, compact ? 5 : 25)} />
      </div>
      {!compact && <p className={styles.muted}>The selected market filters where artists are from. ListenBrainz does not publish where their listeners are located in this chart.</p>}
    </> : <section className="panel"><h2>Listening chart unavailable</h2><MarketSource chart={chart} />
      <DataState result={chart ?? result} href={href} />
    </section>}
  </>;
}

function ArtistFit({ item, chart, compact, country, region }) {
  const id = item.artist.artist_id;
  const growth = item.observed_growth;
  return <article className={styles.opportunity}>
    <div className={styles.opportunityHead}>
      <h3><Link href={marketHref(`/discover/${encodeURIComponent(id)}`, { country: country ?? chart.market, region: region ?? chart.requested_region })}>{item.artist.name}</Link></h3>
      <span className={styles.score}>{Number.isFinite(item.score) ? displayValue(item.score, "/100") : "Unscored"}</span>
    </div>
    {item.artist.country && <small>{marketName(item.artist.country)}</small>}
    <p>{item.matched_genres?.length ? item.matched_genres.join(" · ") : item.reason
      ? readable(item.reason) : "No recorded genre overlap"}</p>
    {!compact && <div className={styles.notes}>
      {item.genres?.length > 0 && <p className={styles.muted}>Catalog genres · {item.genres.join(" · ")}</p>}
      {item.matching_artist_count > 0 && <p className={styles.muted}>
        {displayValue(item.matching_artist_count)} benchmark artists · {displayValue(item.matching_listen_count)} community listens
      </p>}
      {item.visibility?.unique_listeners != null && <p className={styles.muted}>{displayValue(item.visibility.unique_listeners)} cumulative ListenBrainz listeners</p>}
      {growth?.gain_daily_views != null && <p className={styles.muted}>Change in median daily Wikipedia pageviews · {displayValue(growth.gain_daily_views)}</p>}
      {item.release_count != null && <p className={styles.muted}>{displayValue(item.release_count)} verified releases · {displayValue(item.platform_count)} linked platforms</p>}
    </div>}
  </article>;
}

export function ArtistOpportunities({ result, filters, compact = false, path = "/rankings" }) {
  const chart = result?.data;
  const href = marketHref(path, filters);
  const available = chart?.status === "available";
  return <section className="panel">
    <header className={styles.heading}><div><h2>Niche artists by chart fit</h2>
      <p>Genre overlap with popular artists in the listening benchmark.</p></div>
      {compact && <Link className="text-link" href={marketHref(path, { country: filters.country, region: filters.region })}>Explore all artists <ArrowUpRightIcon size={15} aria-hidden="true" /></Link>}
    </header>
    <MarketSource chart={chart} />
    {available ? <>
      <p className={styles.muted}>{displayValue(chart.evaluated_count)} artists evaluated · {displayValue(chart.matched_count)} with a genre match</p>
      <p className={styles.muted}>Chart fit describes genre overlap. It does not estimate an artist’s future audience.</p>
      {chart.items?.length ? <div className={styles.opportunities}>
        {chart.items.map((row) => <ArtistFit key={row.artist.artist_id} item={row} chart={chart} compact={compact} country={filters.country} region={filters.region} />)}
      </div> : <p className="empty">No artists in the catalog match these filters.</p>}
      <FitMethodology chart={chart} />
      {!compact && (filters.offset > 0 || chart.next_offset != null) && <nav className="profile-actions" aria-label="Ranking pages">
        {filters.offset > 0 && <Link className="secondary-button" href={marketHref(path, { ...filters, offset: Math.max(0, filters.offset - 24) })}>Previous artists</Link>}
        {chart.next_offset != null && <Link className="secondary-button" href={marketHref(path, { ...filters, offset: chart.next_offset })}>More artists</Link>}
      </nav>}
    </> : <DataState result={chart ?? result} href={href} />}
  </section>;
}

function FitMethodology({ chart }) {
  if (!chart.methodology) return null;
  return <details className={styles.details}><summary>Scoring method</summary>
    <p>The score is the share of listens in the genre-tagged benchmark that come from artists sharing at least one genre. Each matched artist is counted once.</p>
    <p>{displayValue(chart.tagged_artist_count)} artists with genre tags · {displayValue(chart.tagged_listen_count)} community listens · {chart.methodology}</p>
  </details>;
}

export function ArtistMarketFit({ result, id, country, region, recommendations = false }) {
  const chart = result?.data;
  const item = chart?.item;
  const fitHref = marketHref(recommendations ? "/recommendations" : `/discover/${encodeURIComponent(id)}`,
    { country, region, ...(recommendations ? { artist: id } : {}) });
  const matched = item?.matched_genres?.length > 0;
  return <section className="panel">
    <header className={styles.heading}><div><h2>{recommendations ? "What to review" : "Fit with today’s popular music"}</h2>
      <p>Compare verified artist genres with the current listening benchmark.</p></div>
      {!recommendations && <MarketPreference chartCountry={chart?.market ?? country} chartRegion={chart?.requested_region ?? region} />}
    </header>
    <MarketSource chart={chart} />
    {chart?.status === "available" && item ? <>
      <div className={styles.opportunities}><ArtistFit item={item} chart={chart} country={country} region={region} /></div>
      {recommendations && <details className={styles.details} open><summary>{matched ? "Review the matching genres" : "Review the artist’s audience"}</summary>
        <p>{matched ? `Start with ${item.matched_genres.join(", ")} when choosing comparable releases. Use observed artist listening data to validate the match before committing a campaign budget.`
          : "Use the artist’s releases and documented audience activity to identify comparables. The chart currently offers no genre match for this artist."}</p>
      </details>}
      <FitMethodology chart={chart} />
    </> : <DataState result={chart ?? result} href={fitHref} />}
  </section>;
}

export async function PopularMarket({ query, path = "/radar" }) {
  const { country, region } = marketQuery(query);
  const result = await intelligenceRequest("/real/market/trends", marketParameters({ country, region, limit: 25 }));
  return <div className={styles.page}>
    <MarketIntro title={path === "/market" ? "Popular music by market" : "Trend Radar"} country={result.data?.market ?? country} region={region}>
      Browse popular artists and genres using recorded ListenBrainz activity and MusicBrainz metadata.
    </MarketIntro>
    <MarketCharts result={result} href={marketHref(path, { country, region })} />
  </div>;
}
