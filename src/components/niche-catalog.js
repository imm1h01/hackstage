import Link from "next/link";
import {
  ArrowUpRightIcon, InstagramLogoIcon, MagnifyingGlassIcon, SpotifyLogoIcon, YoutubeLogoIcon,
} from "@phosphor-icons/react/dist/ssr";
import { displayValue } from "@/lib/intelligence-values";
import { categoriesOf, categoryLabel, categoryOptions } from "@/lib/music-charts/genres";
import styles from "./artist-brief.module.css";

const platformLabels = {
  spotify: "Spotify", instagram: "Instagram", youtube: "YouTube",
  soundcloud: "SoundCloud", bandcamp: "Bandcamp", website: "Official website",
};
const icons = { spotify: SpotifyLogoIcon, instagram: InstagramLogoIcon, youtube: YoutubeLogoIcon };
const regions = new Intl.DisplayNames(["en"], { type: "region" });

export function NichePlatforms({ platforms }) {
  const links = Object.entries(platforms ?? {}).filter(([, value]) => value?.url);
  if (!links.length) return null;
  return <div className="profile-actions" aria-label="Artist profiles">
    {links.map(([platform, item]) => {
      const Icon = icons[platform] ?? ArrowUpRightIcon;
      return <a className="text-link" key={platform} href={item.url} target="_blank" rel="noopener noreferrer">
        <Icon size={16} aria-hidden="true" /> {platformLabels[platform] ?? "Artist page"}</a>;
    })}
  </div>;
}

/** Catalog genres and the genres of the artist's newest streaming releases, as VYBE categories. */
const genreCategories = (record) => categoriesOf([...record.genres, ...(record.streaming?.genres ?? [])]).map(categoryLabel);
const latestRelease = (record) => record.streaming?.latest_release ?? record.releases?.[0]?.date ?? null;

function LocalNiche({ record }) {
  const local = record.local_visibility;
  if (!local) return null;
  return <p>{!local.reference_fallback && <>Local niche {displayValue(local.niche_score, "/100")} · </>}
    {displayValue(local.followers)} recorded followers</p>;
}

export function NicheProfile({ record }) {
  const local = record.local_visibility;
  const genres = genreCategories(record);
  const releases = record.releases?.filter((release) => release.music_verified) ?? [];
  const entries = [
    ["Verified releases", releases.length ? displayValue(releases.length) : null],
    ["Latest known release", latestRelease(record)],
    ["Recorded followers", Number.isFinite(local?.followers) ? displayValue(local.followers) : null],
  ].filter(([, value]) => value != null);
  return <section className="panel">
    <h2>At a glance</h2>
    {genres.length > 0 && <p className={styles.subtle}>{genres.slice(0, 4).join(" · ")}</p>}
    {entries.length ? <dl className={styles.metrics}>{entries.map(([label, value]) => <div key={label}>
      <dt>{label}</dt><dd>{value}</dd></div>)}</dl> : <p className={styles.subtle}>Release and audience information is limited.</p>}
    <NichePlatforms platforms={record.platforms} />
    {(releases.length > 0 || record.genres?.length > 0 || local) && <details className={styles.evidence}>
      <summary>Catalog evidence</summary>
      {record.genres?.length > 0 && <p>Recorded genres · {record.genres.join(", ")}</p>}
      {local && <p>{local.reference_fallback ? "No local follower benchmark is available for this country."
        : `Local follower reference · ${displayValue(local.reference_followers)}`}</p>}
      {releases.length > 0 && <ul className="analysis-list">{releases.slice(0, 10).map((release) => <li key={release.mbid}>
        {release.title}{release.date && <> · {release.date}</>}
      </li>)}</ul>}
    </details>}
  </section>;
}

function Filter({ label, name, value, options }) {
  return <label>{label}<select name={name} defaultValue={value}>
    <option value="">All</option>
    {Object.entries(options).map(([key, title]) => <option key={key} value={key}>{title}</option>)}
  </select></label>;
}

function NicheCard({ row }) {
  const country = row.artist.country && regions.of(row.artist.country);
  return <article className="panel artist-card niche-card">
    <header>
      {row.artist.artist_type && <p className="eyebrow">{row.artist.artist_type}</p>}
      <h2>{row.artist.name}</h2>
      <p>{[country, ...genreCategories(row)].filter(Boolean).join(" · ")}</p>
    </header>
    <LocalNiche record={row} />
    {latestRelease(row) && <p>Latest release {latestRelease(row)}</p>}
    <NichePlatforms platforms={row.platforms} />
    <Link className="text-link" prefetch={false} href={`/discover/${encodeURIComponent(row.artist.artist_id)}`}>View profile</Link>
  </article>;
}

export default function NicheCatalog({ page, filters, error, labelCountry = null }) {
  const choices = {
    country: Object.fromEntries((page?.countries ?? []).map((country) => [country, regions.of(country)])),
    region: Object.fromEntries((page?.regions ?? []).map((region) => [region, region])),
    // VYBE genre categories, the same ones Trend Radar and the rankings use.
    genre: Object.fromEntries(categoryOptions(page?.genres ?? []).map(({ id, label }) => [id, label])),
  };
  const link = (offset) => `/discover?${new URLSearchParams(Object.entries({ ...filters, offset })
    .filter(([, value]) => value))}`;
  return <>
    <header className="page-intro"><div><p className="eyebrow">ARTIST INTELLIGENCE</p>
      <h1>Discover underground artists.</h1>
      <p>Active, independent artists who are still niche in their own country. Known, signed, established and deceased artists are left out.</p>
      <p>{labelCountry ? <>Showing artists from {regions.of(labelCountry) ?? labelCountry}, your label’s primary market: a label signs artists from its own market. Change it in <Link className="text-link" href="/cont">My account</Link>.</>
        : <>Set your primary market to a country in <Link className="text-link" href="/cont">My account</Link> to see only the artists your label can sign.</>}</p>
    </div></header>
    <form className="panel filter-panel discover-controls" action="/discover" key={JSON.stringify(filters)}>
      <div className="discover-search-row">
        <label className="search-field"><MagnifyingGlassIcon size={20} aria-hidden="true" /><input id="artist-search" type="search" name="q" maxLength={100}
          aria-label="Search by name or alias" defaultValue={filters.q} placeholder="Search by name or alias" /></label>
        <button className="primary-button">Search</button>
        <Link className="text-link" href="/discover">Reset filters</Link>
      </div>
      <details className="data-details niche-filters" open={Object.entries(filters).some(([key, value]) => key !== "q" && key !== "offset" && !!value) || undefined}>
      <summary>Filters</summary><div className="filters">
      {!labelCountry && <Filter label="Country" name="country" value={filters.country} options={choices.country} />}
      {!labelCountry && <Filter label="Region" name="region" value={filters.region} options={choices.region} />}
      <Filter label="Genre" name="genre" value={filters.genre} options={choices.genre} />
      <Filter label="Artist profile" name="platform" value={filters.platform} options={platformLabels} />
      </div><button className="secondary-button">Apply filters</button></details>
    </form>
    {!page ? <p className="empty" role="status">{error || "The underground catalog is temporarily unavailable."}</p> : <>
      <p className="results-count" role="status">{page.total} of {page.catalog_total} underground artists</p>
      {page.items.length ? <div className="artist-grid discover-grid">{page.items.map((row) =>
        <NicheCard key={row.artist.artist_id} row={row} />)}</div> : <p className="empty">No underground artists match these filters.</p>}
      {(filters.offset > 0 || page.next_offset != null) && <nav className="profile-actions" aria-label="Catalog pages">
        {filters.offset > 0 && <Link className="secondary-button" href={link(Math.max(0, filters.offset - 24))}>Previous artists</Link>}
        {page.next_offset != null && <Link className="secondary-button" href={link(page.next_offset)}>More artists</Link>}
      </nav>}
    </>}
  </>;
}
