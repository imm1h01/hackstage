import Link from "next/link";
import {
  ArrowUpRightIcon, InstagramLogoIcon, MagnifyingGlassIcon, SpotifyLogoIcon, YoutubeLogoIcon,
} from "@phosphor-icons/react/dist/ssr";
import { displayValue } from "@/lib/intelligence-values";
import { categoriesOf, categoryLabel, categoryOptions } from "@/lib/music-charts/genres";

const tiers = {
  ultra_niche: "Ultra-niche", micro_niche: "Micro-niche", emerging: "Emerging",
  visibility_unverified: "Visibility unverified",
};
const platformLabels = {
  spotify: "Spotify", instagram: "Instagram", youtube: "YouTube",
  soundcloud: "SoundCloud", bandcamp: "Bandcamp", website: "Official website",
};
const icons = { spotify: SpotifyLogoIcon, instagram: InstagramLogoIcon, youtube: YoutubeLogoIcon };
const regions = new Intl.DisplayNames(["en"], { type: "region" });

export function NichePlatforms({ platforms }) {
  const links = Object.entries(platforms).filter(([, value]) => value);
  if (!links.length) return null;
  return <div className="profile-actions" aria-label="Verified artist platforms">
    {links.map(([platform, item]) => {
      const Icon = icons[platform] ?? ArrowUpRightIcon;
      return <a className="text-link" key={platform} href={item.url} target="_blank" rel="noopener noreferrer"
        title={item.source}><Icon size={16} aria-hidden="true" /> {platformLabels[platform]}</a>;
    })}
  </div>;
}

function Visibility({ visibility }) {
  return <>
    <p>{tiers[visibility.tier]}{visibility.unique_listeners != null && <> · {displayValue(visibility.unique_listeners)} ListenBrainz listeners</>}</p>
    {visibility.total_listens != null && <p className="tool-note">{displayValue(visibility.total_listens)} cumulative ListenBrainz listens</p>}
  </>;
}

const genreCategories = (genres) => categoriesOf(genres).map(categoryLabel);

export function NicheProfile({ record }) {
  return <section className="panel">
    <h2>Underground catalog</h2>
    <p>{[record.area, record.region, ...genreCategories(record.genres)].filter(Boolean).join(" · ")}</p>
    {record.genres.length > 0 && <p className="tool-note">Catalog genres · {record.genres.join(" · ")}</p>}
    <Visibility visibility={record.visibility} />
    {record.visibility.measured_at && <p className="tool-note">Community counts retrieved {record.visibility.measured_at.slice(0, 10)}.</p>}
    <NichePlatforms platforms={record.platforms} />
    <h3>Verified releases</h3>
    <ul className="analysis-list">{record.releases.map((release) => <li key={release.mbid}>
      <a href={release.release_mbid ? `https://musicbrainz.org/release/${release.release_mbid}`
        : `https://musicbrainz.org/release-group/${release.mbid}`}>{release.title}</a>
      {release.date && <> · {release.date}</>}
    </li>)}</ul>
    <p className="tool-note">{record.acquisition_source}</p>
    <details className="data-details">
      <summary>Analysis availability</summary>
      <ul className="analysis-list">{Object.entries(record.capabilities ?? {}).map(([name, capability]) =>
        <li key={name}>{name.replaceAll("_", " ")} · {capability.status === "available" ? "Available"
          : capability.reason === "method_unvalidated_for_available_metric" ? "Method unvalidated for this metric"
            : "Insufficient public-interest evidence"}</li>)}</ul>
    </details>
  </section>;
}

function Filter({ label, name, value, options }) {
  return <label>{label}<select name={name} defaultValue={value}>
    <option value="">All</option>
    {Object.entries(options).map(([key, title]) => <option key={key} value={key}>{title}</option>)}
  </select></label>;
}

function NicheCard({ row, growth = false }) {
  const country = row.artist.country && regions.of(row.artist.country);
  return <article className="panel artist-card niche-card">
    <header>
      {row.artist.artist_type && <p className="eyebrow">{row.artist.artist_type}</p>}
      <h2>{row.artist.name}</h2>
      <p>{[country, ...genreCategories(row.genres)].filter(Boolean).join(" · ")}</p>
    </header>
    <Visibility visibility={row.visibility} />
    {row.releases[0]?.date && <p>Latest listed release {row.releases[0].date}</p>}
    <NichePlatforms platforms={row.platforms} />
    <p className="tool-note">{row.forecast_horizons.length ? "Wikipedia pageview forecast available"
      : row.observed_days ? "Wikipedia history available" : "Verified release metadata"}</p>
    {growth && row.observed_growth && <p>
      +{displayValue(row.observed_growth.gain_daily_views)} median daily Wikipedia views
    </p>}
    <Link className="text-link" prefetch={false} href={`/discover/${encodeURIComponent(row.artist.artist_id)}`}>View profile</Link>
  </article>;
}

export default function NicheCatalog({ page, filters, error }) {
  const choices = {
    country: Object.fromEntries((page?.countries ?? []).map((country) => [country, regions.of(country)])),
    region: Object.fromEntries((page?.regions ?? []).map((region) => [region, region])),
    // VYBE genre categories, the same ones Trend Radar and chart fit use.
    genre: Object.fromEntries(categoryOptions(page?.genres ?? []).map(({ id, label }) => [id, label])),
  };
  const link = (offset) => `/discover?${new URLSearchParams(Object.entries({ ...filters, offset })
    .filter(([, value]) => value))}`;
  return <>
    <header className="page-intro"><div><p className="eyebrow">ARTIST INTELLIGENCE</p>
      <h1>Discover underground artists.</h1>
      <p>Explore verified releases, artist profiles and available listening or public-interest evidence.</p>
    </div></header>
    <form className="panel filter-panel discover-controls" action="/discover" key={JSON.stringify(filters)}>
      <input type="hidden" name="mode" value="niche" />
      <div className="discover-search-row">
        <label className="search-field"><MagnifyingGlassIcon size={20} aria-hidden="true" /><input id="artist-search" type="search" name="q" maxLength={100}
          aria-label="Search by name or alias" defaultValue={filters.q} placeholder="Search by name or alias" /></label>
        <button className="primary-button">Search</button>
        <Link className="text-link" href="/discover?mode=niche">Reset filters</Link>
      </div>
      <details className="data-details niche-filters" open={Object.entries(filters).some(([key, value]) => key !== "q" && key !== "offset" && !!value) || undefined}>
      <summary>Filters</summary><div className="filters">
      <Filter label="Country" name="country" value={filters.country} options={choices.country} />
      <Filter label="Region" name="region" value={filters.region} options={choices.region} />
      <Filter label="Genre" name="genre" value={filters.genre} options={choices.genre} />
      <Filter label="Visibility tier" name="tier" value={filters.tier} options={tiers} />
      <Filter label="Verified platform" name="platform" value={filters.platform} options={platformLabels} />
      <Filter label="Historical data" name="history" value={filters.history} options={{ true: "Available" }} />
      <Filter label="Pageview forecast" name="forecast" value={filters.forecast} options={{ true: "Available" }} />
      <label>Order<select name="sort" defaultValue={filters.sort}>
        <option value="">Niche tier</option><option value="observed_growth">Observed Wikipedia growth</option>
      </select></label>
      </div><button className="secondary-button">Apply filters</button></details>
    </form>
    {!page ? <p className="empty" role="status">{error || "The underground catalog is temporarily unavailable."}</p> : <>
      <p className="results-count" role="status">{page.total} of {page.catalog_total} verified artists</p>
      {page.items.length ? <div className="artist-grid discover-grid">{page.items.map((row) =>
        <NicheCard key={row.artist.artist_id} row={row} growth={filters.sort === "observed_growth"} />)}</div> : <p className="empty">No underground catalog matches. <Link href={`/discover?mode=real&q=${encodeURIComponent(filters.q ?? "")}`}>Try live artist search</Link>.</p>}
      {(filters.offset > 0 || page.next_offset != null) && <nav className="profile-actions" aria-label="Catalog pages">
        {filters.offset > 0 && <Link className="secondary-button" href={link(Math.max(0, filters.offset - 24))}>Previous artists</Link>}
        {page.next_offset != null && <Link className="secondary-button" href={link(page.next_offset)}>More artists</Link>}
      </nav>}
    </>}
  </>;
}
