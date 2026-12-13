import Link from "next/link";
import {
  ArrowUpRightIcon, InstagramLogoIcon, MagnifyingGlassIcon, SpotifyLogoIcon, YoutubeLogoIcon,
} from "@phosphor-icons/react/dist/ssr";
import { displayValue, exclusionLabels } from "@/lib/intelligence-values";
import { categoriesOf, categoryLabel, categoryOptions } from "@/lib/music-charts/genres";

const platformLabels = {
  spotify: "Spotify", instagram: "Instagram", youtube: "YouTube",
  soundcloud: "SoundCloud", bandcamp: "Bandcamp", website: "Official website",
};
const icons = { spotify: SpotifyLogoIcon, instagram: InstagramLogoIcon, youtube: YoutubeLogoIcon };
const regions = new Intl.DisplayNames(["en"], { type: "region" });

export function NichePlatforms({ platforms }) {
  const links = Object.entries(platforms).filter(([, value]) => value);
  if (!links.length) return null;
  return <div className="profile-actions" aria-label="Artist profiles">
    {links.map(([platform, item]) => {
      const Icon = icons[platform] ?? ArrowUpRightIcon;
      return <a className="text-link" key={platform} href={item.url} target="_blank" rel="noopener noreferrer">
        <Icon size={16} aria-hidden="true" /> {platformLabels[platform]}</a>;
    })}
  </div>;
}

/** Catalog genres and the genres of the artist's newest streaming releases, as VYBE categories. */
const genreCategories = (record) => categoriesOf([...record.genres, ...(record.streaming?.genres ?? [])]).map(categoryLabel);
const latestRelease = (record) => record.streaming?.latest_release ?? record.releases[0]?.date ?? null;

function LocalNiche({ record }) {
  const local = record.local_visibility;
  if (!local) return null;
  return <p>Local niche {displayValue(local.niche_score, "/100")} · {displayValue(local.followers)} followers</p>;
}

export function NicheProfile({ record }) {
  const local = record.local_visibility;
  const eligibility = record.eligibility;
  const country = record.artist.country && regions.of(record.artist.country);
  return <section className="panel">
    <h2>Underground profile</h2>
    <p>{[record.area, record.region, ...genreCategories(record)].filter(Boolean).join(" · ")}</p>
    <LocalNiche record={record} />
    {local && <p className="tool-note">{local.reference_fallback
      ? `VYBE has no chart for ${country ?? "this country"}, so the reference is the median of the countries it charts: ${displayValue(local.reference_followers)} followers.`
      : `Reference for ${country ?? "this country"}: ${displayValue(local.reference_followers)} followers, where the least-followed quarter of the artists in its chart begins.`}</p>}
    {eligibility && eligibility.status !== "eligible" && <>
      <p>VYBE does not evaluate this artist.</p>
      <ul className="analysis-list">{(eligibility.reasons.length ? eligibility.reasons : ["no_streaming_profile"]).map((reason) => <li key={reason}>
        {exclusionLabels[reason] ?? reason}{reason === "signed" && eligibility.signed_label ? ` · ${eligibility.signed_label}` : ""}
      </li>)}</ul>
    </>}
    {latestRelease(record) && <p className="tool-note">Latest release {latestRelease(record)}</p>}
    {record.genres.length > 0 && <p className="tool-note">Genres · {record.genres.join(" · ")}</p>}
    <NichePlatforms platforms={record.platforms} />
    <h3>Verified releases</h3>
    <ul className="analysis-list">{record.releases.map((release) => <li key={release.mbid}>
      {release.title}{release.date && <> · {release.date}</>}
    </li>)}</ul>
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
