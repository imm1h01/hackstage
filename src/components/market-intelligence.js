import Link from "next/link";
import { ArrowUpRightIcon } from "@phosphor-icons/react/ssr";
import { chartScope } from "@/lib/music-charts/config";
import { displayValue, readable } from "@/lib/intelligence-values";
import { marketCode, marketName } from "@/lib/market-preference";
import { DataState } from "./analysis-details";
import { ScopeNav } from "./live-charts";
import { ScopePreference } from "./market-preference";
import styles from "./market-intelligence.module.css";

const date = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" });

/** Chart scope, niche artist country and page offset from a chart-fit page's search parameters. */
export function marketQuery(query) {
  const offset = typeof query.offset === "string" && /^\d{1,7}$/.test(query.offset) ? Number(query.offset) : 0;
  return { scope: chartScope(query.scope), artist_country: marketCode(query.artist_country), offset };
}

export function marketHref(path, query = {}) {
  const parameters = new URLSearchParams(Object.entries(query).filter(([, value]) => value != null && value !== "" && value !== 0));
  return parameters.size ? path + "?" + parameters.toString() : path;
}

function DateLabel({ value }) {
  const time = Date.parse(value);
  return Number.isFinite(time) ? <time dateTime={value}>{date.format(time)} UTC</time> : null;
}

/** Which collected charts a chart-fit result compares against, and when they were collected. */
export function ChartFitSource({ fit }) {
  if (!fit?.label) return null;
  return <p className={styles.source}>
    <span>{fit.sources?.length ? fit.sources.join(" · ") : "Collected"} charts · {fit.label}</span>
    {fit.asOf && <span>Collected <DateLabel value={fit.asOf} /></span>}
    {fit.coverage && <span>{displayValue(fit.coverage.categorizedPct, "%")} of chart weight has a genre category</span>}
  </p>;
}

export function MarketIntro({ title, children, path, scope, query }) {
  return <>
    <header className={styles.intro}><div><h1>{title}</h1>{children && <p>{children}</p>}</div></header>
    {path && <><ScopePreference /><ScopeNav path={path} scope={scope} query={query} /></>}
  </>;
}

function ArtistFit({ item, scope, compact }) {
  const matched = item.matchedCategories ?? [];
  return <article className={styles.opportunity}>
    <div className={styles.opportunityHead}>
      <h3><Link href={marketHref(`/discover/${encodeURIComponent(item.id)}`, { scope })}>{item.name}</Link></h3>
      <span className={styles.score}>{Number.isFinite(item.score) ? displayValue(item.score, "/100") : "Unscored"}</span>
    </div>
    {item.country && <small>{marketName(item.country)}</small>}
    <p>{matched.length ? matched.map(({ label }) => label).join(" · ") : item.reason ? readable(item.reason) : "No genre overlap with these charts"}</p>
    {!compact && <div className={styles.notes}>
      {matched.length > 0 && <p className={styles.muted}>
        Chart weight · {matched.map(({ label, share }) => `${label} ${displayValue(share, "%")}`).join(" · ")}
      </p>}
      {item.categories?.length > 0 && <p className={styles.muted}>VYBE genres · {item.categories.map(({ label }) => label).join(" · ")}</p>}
      {item.genres?.length > 0 && <p className={styles.muted}>Catalog genres · {item.genres.join(" · ")}</p>}
      {item.listeners != null && <p className={styles.muted}>{displayValue(item.listeners)} cumulative ListenBrainz listeners</p>}
      {item.pageviewGrowth != null && <p className={styles.muted}>Change in median daily Wikipedia pageviews · {displayValue(item.pageviewGrowth)}</p>}
      {item.verifiedReleases != null && <p className={styles.muted}>{displayValue(item.verifiedReleases)} verified releases</p>}
    </div>}
  </article>;
}

function FitMethodology({ fit }) {
  if (!fit?.method) return null;
  return <details className={styles.details}><summary>Scoring method</summary>
    <p>{fit.method}</p>
    {fit.categories?.length > 0 && <p>{fit.label} charts · {fit.categories.slice(0, 8)
      .map(({ label, share }) => `${label} ${displayValue(share, "%")}`).join(" · ")}</p>}
    <p className={styles.muted}>{fit.methodology} · {fit.taxonomyVersion}{fit.date && <> · Category shares for <time dateTime={fit.date}>{fit.date}</time></>}</p>
  </details>;
}

/** Underground catalog artists ranked by genre overlap with the scope's collected charts. */
export function ArtistOpportunities({ result, filters, compact = false, path = "/rankings" }) {
  const fit = result;
  const available = fit?.status === "available";
  return <section className="panel">
    <header className={styles.heading}><div><h2>Niche artists by chart fit</h2>
      <p>Genre overlap between underground artists and the {fit?.label ?? "collected"} charts.</p></div>
      {compact && <Link className="text-link" href={marketHref(path, { scope: filters.scope })}>Explore all artists <ArrowUpRightIcon size={15} aria-hidden="true" /></Link>}
    </header>
    <ChartFitSource fit={fit} />
    {available ? <>
      <p className={styles.muted}>{displayValue(fit.evaluatedCount)} artists evaluated · {displayValue(fit.matchedCount)} with a genre match</p>
      <p className={styles.muted}>Chart fit describes genre overlap. It does not estimate an artist’s future audience.</p>
      {fit.items?.length ? <div className={styles.opportunities}>
        {fit.items.map((item) => <ArtistFit key={item.id} item={item} scope={filters.scope} compact={compact} />)}
      </div> : <p className="empty">No artists in the catalog match these filters.</p>}
      <FitMethodology fit={fit} />
      {!compact && (filters.offset > 0 || fit.nextOffset != null) && <nav className="profile-actions" aria-label="Ranking pages">
        {filters.offset > 0 && <Link className="secondary-button" href={marketHref(path, { ...filters, offset: Math.max(0, filters.offset - 24) })}>Previous artists</Link>}
        {fit.nextOffset != null && <Link className="secondary-button" href={marketHref(path, { ...filters, offset: fit.nextOffset })}>More artists</Link>}
      </nav>}
    </> : <DataState result={fit ?? { status: "unavailable", reason: "chart_fit_unavailable" }} href={marketHref(path, filters)} />}
  </section>;
}

/** One underground artist's chart fit, on its Discover profile or in Recommendations. */
export function ArtistMarketFit({ result, id, scope, query = {}, recommendations = false }) {
  const fit = result;
  const item = fit?.item;
  const path = recommendations ? "/recommendations" : `/discover/${encodeURIComponent(id)}`;
  const href = marketHref(path, { ...query, scope, ...(recommendations ? { artist: id } : {}) });
  const matched = item?.matchedCategories?.length > 0;
  return <section className="panel">
    <header className={styles.heading}><div><h2>{recommendations ? "What to review" : "Fit with today’s charts"}</h2>
      <p>Compare the artist’s genres with the {fit?.label ?? "collected"} charts.</p></div>
    </header>
    {!recommendations && <ScopeNav path={path} scope={scope} query={query} />}
    <ChartFitSource fit={fit} />
    {fit?.status === "available" && item ? <>
      <div className={styles.opportunities}><ArtistFit item={item} scope={scope} /></div>
      {recommendations && <details className={styles.details} open><summary>{matched ? "Review the matching genres" : "Review the artist’s audience"}</summary>
        <p>{matched ? `Start with ${item.matchedCategories.map(({ label }) => label).join(", ")} when choosing comparable releases. Use observed artist listening data to validate the match before committing a campaign budget.`
          : "Use the artist’s releases and documented audience activity to identify comparables. These charts currently offer no genre match for this artist."}</p>
      </details>}
      <FitMethodology fit={fit} />
    </> : <DataState result={fit ?? { status: "unavailable", reason: "chart_fit_unavailable" }} href={href} />}
  </section>;
}
