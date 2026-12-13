import Link from "next/link";
import { ArrowUpRightIcon } from "@phosphor-icons/react/ssr";
import { chartScope } from "@/lib/music-charts/config";
import { displayValue, exclusionLabels, readable } from "@/lib/intelligence-values";
import { marketCode, marketName } from "@/lib/market-preference";
import { DataState } from "./analysis-details";
import MathEquation from "./math-equation";
import { ScopeSelector } from "./market-preference";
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

/** Which market's charts a result compares against, and when they were collected. */
export function ChartFitSource({ fit }) {
  if (!fit?.label) return null;
  return <p className={styles.source}>
    <span>{fit.label} charts</span>
    {fit.asOf && <span>Collected <DateLabel value={fit.asOf} /></span>}
    {fit.coverage && <span>{displayValue(fit.coverage.categorizedPct, "%")} of chart weight has a genre category</span>}
  </p>;
}

export function MarketIntro({ title, children, path, scope, query }) {
  return <>
    <header className={styles.intro}><div><h1>{title}</h1>{children && <p>{children}</p>}</div></header>
    {path && <ScopeSelector path={path} scope={scope} query={query} />}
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
      {Number.isFinite(item.chartFit) && <p className={styles.muted}>
        Chart fit {displayValue(item.chartFit, "/100")} · Local niche {displayValue(item.localNiche, "/100")}
      </p>}
      {matched.length > 0 && <p className={styles.muted}>
        Chart weight · {matched.map(({ label, share }) => `${label} ${displayValue(share, "%")}`).join(" · ")}
      </p>}
      {item.categories?.length > 0 && <p className={styles.muted}>VYBE genres · {item.categories.map(({ label }) => label).join(" · ")}</p>}
      {item.followers != null && <p className={styles.muted}>{displayValue(item.followers)} followers</p>}
      {item.latestRelease && <p className={styles.muted}>Latest release {item.latestRelease}</p>}
    </div>}
  </article>;
}

function FitMethodology({ fit }) {
  if (!fit?.method) return null;
  return <details className={styles.details}><summary>Scoring method</summary>
    <MathEquation latex={String.raw`\mathrm{VYBE}=\frac{\text{chart fit}\times\text{local niche}}{100}`} />
    <p>Chart fit measures the weight of the artist’s genres in the selected charts.</p>
    <MathEquation latex={String.raw`\text{local niche}=100\max\!\left(0,\ 1-\frac{\ln(1+F)}{\ln(1+R)}\right)\quad(R>0)`} />
    <p>F is the artist’s recorded follower count and R is the local follower reference. The score needs a reference from the artist’s own country.</p>
    {fit.categories?.length > 0 && <p>{fit.label} charts · {fit.categories.slice(0, 8)
      .map(({ label, share }) => `${label} ${displayValue(share, "%")}`).join(" · ")}</p>}
    <p className={styles.muted}>{fit.methodology} · {fit.taxonomyVersion}{fit.date && <> · Category shares for <time dateTime={fit.date}>{fit.date.length > 10 ? fit.date.slice(0, 16).replace("T", " ") + " UTC" : fit.date}</time></>}</p>
  </details>;
}

/** Eligible underground artists ranked by VYBE score for the scope's charts. */
export function ArtistOpportunities({ result, filters, compact = false, path = "/rankings" }) {
  const fit = result;
  const available = fit?.status === "available";
  return <section className="panel">
    <header className={styles.heading}><div><h2>Underground artists for {fit?.label ?? "this market"}</h2>
      <p>Genre overlap with the {fit?.label ?? "collected"} charts, weighted by how niche each artist still is in their own country.</p></div>
      {compact && <Link className="text-link" href={marketHref(path, { scope: filters.scope })}>Explore all artists <ArrowUpRightIcon size={15} aria-hidden="true" /></Link>}
    </header>
    <ChartFitSource fit={fit} />
    {available ? <>
      <p className={styles.muted}>{displayValue(fit.evaluatedCount)} artists evaluated · {displayValue(fit.matchedCount)} with a genre match</p>
      <p className={styles.muted}>Known, signed, established and deceased artists are not evaluated. The score does not estimate an artist’s future audience.</p>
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

/** Why VYBE does not evaluate an artist. */
function NotEvaluated({ item }) {
  const reasons = item.exclusions?.length ? item.exclusions : ["no_streaming_profile"];
  return <div className={styles.notes}>
    <p>VYBE does not evaluate this artist.</p>
    <ul className="analysis-list">{reasons.map((reason) => <li key={reason}>
      {exclusionLabels[reason] ?? readable(reason)}{reason === "signed" && item.signedLabel ? ` · ${item.signedLabel}` : ""}
    </li>)}</ul>
  </div>;
}

/** One underground artist's VYBE score, on its Discover profile or in Recommendations. */
export function ArtistMarketFit({ result, id, scope, query = {}, recommendations = false, profile = false }) {
  const fit = result;
  const item = fit?.item;
  const path = recommendations ? "/recommendations" : `/discover/${encodeURIComponent(id)}`;
  const href = marketHref(path, { ...query, scope, ...(recommendations ? { artist: id } : {}) });
  const matched = item?.matchedCategories?.length > 0;
  if (profile) return <section className={"panel " + styles.panelBody}>
    <h2>Chart fit · {fit?.label ?? "Selected market"}</h2>
    {Number.isFinite(item?.score) ? <>
      <p><strong className={styles.score}>{displayValue(item.score, "/100")}</strong> · {matched
        ? item.matchedCategories.map(({ label }) => label).join(", ") : "No recorded genre overlap"}</p>
      <ChartFitSource fit={fit} />
    </> : <p className={styles.muted}>{item?.reason === "not_evaluated"
      ? exclusionLabels[item.exclusions?.[0]] ?? "This profile does not meet the scoring criteria."
      : item?.reason === "artist_genres_unavailable" || item?.reason === "artist_genres_uncategorized"
        ? "There is too little genre evidence for a comparison." : "A score is unavailable for this market."}</p>}
    <FitMethodology fit={fit} />
  </section>;
  return <section className="panel">
    <header className={styles.heading}><div><h2>{recommendations ? "What to review" : "Fit with today’s charts"}</h2>
      <p>Compare the artist’s genres with the {fit?.label ?? "collected"} charts.</p></div>
    </header>
    {!recommendations && <ScopeSelector path={path} scope={scope} query={query} />}
    <ChartFitSource fit={fit} />
    {item?.reason === "not_evaluated" ? <NotEvaluated item={item} />
      : fit?.status === "available" && item ? <>
        <div className={styles.opportunities}><ArtistFit item={item} scope={scope} /></div>
        {recommendations && <details className={styles.details} open><summary>{matched ? "Review the matching genres" : "Review the artist’s audience"}</summary>
          <p>{matched ? `Start with ${item.matchedCategories.map(({ label }) => label).join(", ")} when choosing comparable releases. Validate the match with the artist’s own listening data before committing a campaign budget.`
            : "Use the artist’s releases and audience activity to identify comparables. These charts currently offer no genre match for this artist."}</p>
        </details>}
        <FitMethodology fit={fit} />
      </> : <DataState result={fit ?? { status: "unavailable", reason: "chart_fit_unavailable" }} href={href} />}
  </section>;
}
