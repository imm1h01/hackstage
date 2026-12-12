"use client";

import Image from "next/image";
import Link from "next/link";
import { useState, useSyncExternalStore } from "react";
import {
  ArrowLeftIcon, ArrowUpRightIcon, BookmarkSimpleIcon, CompassIcon, MagnifyingGlassIcon,
} from "@phosphor-icons/react";
import { displayValue } from "@/lib/intelligence-values";


function initials(name) {
  return name.split(/\s+/).slice(0, 2).map((part) => part[0]).join("");
}

function Badge({ stage }) {
  return <span className={`stage${stage ? ` stage--${stage}` : ""}`}>{displayValue(stage)}</span>;
}

function DemoLabel({ demo }) {
  return demo && <span className="demo-label"><i /> Simulated data</span>;
}

function PageIntro({ label, title, description, demo }) {
  return <header className="page-intro"><div><p className="eyebrow">{label}</p><h1>{title}</h1><p>{description}</p></div><DemoLabel demo={demo} /></header>;
}

function Avatar({ artist, large = false }) {
  return (
    <span className={`artist-avatar artist-avatar--${artist.color || "lilac"}${large ? " artist-avatar--large" : ""}`}>
      {artist.image_url
        ? <Image src={artist.image_url} alt="" fill sizes={large ? "160px" : "46px"} unoptimized />
        : <span>{initials(artist.name)}</span>}
    </span>
  );
}

const WATCHLIST = "vybe-watchlist";
function subscribe(callback) {
  window.addEventListener("vybe-watchlist", callback);
  window.addEventListener("storage", callback);
  return () => {
    window.removeEventListener("vybe-watchlist", callback);
    window.removeEventListener("storage", callback);
  };
}

function watchlistSnapshot() {
  try { return window.localStorage.getItem(WATCHLIST) || "[]"; } catch { return "[]"; }
}

function useWatchlist() {
  const snapshot = useSyncExternalStore(subscribe, watchlistSnapshot, () => "[]");
  try {
    const saved = JSON.parse(snapshot);
    return Array.isArray(saved) ? saved : [];
  } catch { return []; }
}

export function Discover({ artists, demo, initialFilters = {}, status, reason, rankingsAvailable, definitions }) {
  const [query, setQuery] = useState(initialFilters.q ?? "");
  const [genre, setGenre] = useState(initialFilters.genre ?? "");
  const [country, setCountry] = useState(initialFilters.country ?? "");
  const [stage, setStage] = useState("");
  const [sort, setSort] = useState("breakout_score");
  const [onlySaved, setOnlySaved] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [page, setPage] = useState(1);
  const saved = useWatchlist();
  const options = (key) => [...new Set(artists.map((artist) => artist[key]))].filter(Boolean).sort();
  const score = (artist) => sort === "breakout_score" ? artist.breakout_score : artist.metrics[sort];
  const needle = query.trim().toLowerCase();
  const results = artists.filter((artist) =>
    (!genre || artist.genre === genre) && (!country || artist.country === country)
    && (!stage || artist.trend_stage === stage) && (!onlySaved || saved.includes(artist.id))
    && artist.name.toLowerCase().includes(needle)
  ).sort((a, b) => (score(b) ?? -Infinity) - (score(a) ?? -Infinity));
  const pageSize = 12;
  const totalPages = Math.max(1, Math.ceil(results.length / pageSize));
  const currentPage = Math.min(page, totalPages);
  const visibleArtists = results.slice((currentPage - 1) * pageSize, currentPage * pageSize);
  const filterCount = Number(!!genre) + Number(!!country) + Number(!!stage) + Number(sort !== "breakout_score");

  function filterWith(setValue) {
    return (value) => { setValue(value); setPage(1); };
  }

  function reset() {
    setQuery(""); setGenre(""); setCountry(""); setStage(""); setOnlySaved(false); setSort("breakout_score"); setPage(1);
  }

  return <>
    <PageIntro label="ARTIST INTELLIGENCE" title="Discover artists" description="Search the catalog and compare breakout potential." demo={demo} />
    <section className="panel filter-panel discover-controls" aria-label="Search and filter the artist catalog">
      <div className="discover-search-row">
        <label className="search-field"><MagnifyingGlassIcon size={20} aria-hidden="true" /><input id="artist-search" type="search" aria-label="Search artists" placeholder="Search artists" maxLength={100} value={query} onChange={(event) => filterWith(setQuery)(event.target.value)} /></label>
        <div className="filter-actions">
          <button type="button" className="secondary-button" aria-expanded={filtersOpen} aria-controls="discover-filters"
            onClick={() => setFiltersOpen(!filtersOpen)}>Filters{filterCount ? ` (${filterCount})` : ""}</button>
          <button type="button" className="secondary-button" aria-pressed={onlySaved} onClick={() => filterWith(setOnlySaved)(!onlySaved)}><BookmarkSimpleIcon size={17} weight={onlySaved ? "fill" : "regular"} aria-hidden="true" /> Watchlist ({saved.length})</button>
          <button type="button" className="text-link" onClick={reset}>Reset filters</button>
        </div>
      </div>
      <div className="filters" id="discover-filters" hidden={!filtersOpen}>
        <Filter label="Genre" value={genre} onChange={filterWith(setGenre)} options={options("genre")} />
        <Filter label="Country" value={country} onChange={filterWith(setCountry)} options={options("country")} />
        <Filter label="Stage" value={stage} onChange={filterWith(setStage)} options={options("trend_stage")} />
        <label>Sort by<select value={sort} onChange={(event) => filterWith(setSort)(event.target.value)}><option value="breakout_score">Breakout potential</option><option value="momentum">Momentum</option><option value="acceleration">Acceleration</option></select></label>
      </div>
    </section>
    {status === "ready" && !rankingsAvailable && <p className="tool-note">Some catalog scores could not load. <Link className="text-link" href="/rankings">View rankings</Link></p>}
    {!!definitions?.definitions?.length && <details className="panel data-details"><summary>About the intelligence features</summary>
      <ul className="analysis-list">{definitions.definitions.map((feature) => <li key={feature.name}><strong>{feature.name.replaceAll("_", " ")}</strong>
        <p>{feature.description}</p></li>)}</ul></details>}
    {status === "ready" && <p className="results-count" role="status">{results.length} {results.length === 1 ? "artist found" : "artists found"}</p>}
    {results.length ? <div className="artist-grid discover-grid">{visibleArtists.map((artist) => (
      <article className="panel artist-card" key={artist.id}>
        <div className="artist-card-top">
          <Avatar artist={artist} />
          <div className="discover-score"><strong>{displayValue(artist.breakout_score)}</strong><span>Breakout / 100</span></div>
        </div>
        <div><h2>{artist.name}</h2><p>{[artist.genre, artist.country].filter(Boolean).join(" · ") || "Genre and market unavailable"}</p></div>
        {sort !== "breakout_score" && <span className="discover-sort-score">{sort === "momentum" ? "Momentum" : "Acceleration"} <strong>{displayValue(score(artist))}</strong></span>}
        <Link className="text-link" prefetch={false} aria-label={`View ${artist.name} profile`} href={`/discover/${encodeURIComponent(artist.id)}`}>View profile <ArrowUpRightIcon size={15} aria-hidden="true" /></Link>
      </article>
    ))}</div> : <div className="panel empty"><CompassIcon size={28} weight="duotone" />
      {status === "ready" ? <><p>No artists match these filters.</p><button type="button" className="text-link" onClick={reset}>Reset filters</button></>
        : <><p>{reason ?? "Could not load the catalog."}</p><button type="button" className="text-link" onClick={() => window.location.reload()}>Retry catalog</button></>}
    </div>}
    {totalPages > 1 && <div className="catalog-pages" aria-label="Artist pages">
      <button className="secondary-button" type="button" disabled={currentPage === 1} onClick={() => setPage(currentPage - 1)}>Previous</button>
      <span role="status">Page {currentPage} of {totalPages}</span>
      <button className="secondary-button" type="button" disabled={currentPage === totalPages} onClick={() => setPage(currentPage + 1)}>Next</button>
    </div>}
  </>;
}

function Filter({ label, value, onChange, options }) {
  return <label>{label}<select value={value} onChange={(event) => onChange(event.target.value)}><option value="">All</option>{options.map((option) => <option key={option} value={option}>{option}</option>)}</select></label>;
}

export function ArtistProfile({ artist, children }) {
  const saved = useWatchlist();
  const isSaved = saved.includes(artist.id);
  const [notice, setNotice] = useState("");
  const synthetic = artist.dataMode === "synthetic";
  const id = encodeURIComponent(artist.id);
  const suffix = artist.asOf ? `&asOf=${artist.asOf}` : "";
  function toggle() {
    try {
      localStorage.setItem(WATCHLIST, JSON.stringify(isSaved ? saved.filter((value) => value !== artist.id) : [...saved, artist.id]));
      window.dispatchEvent(new Event("vybe-watchlist"));
      setNotice(isSaved ? "Removed from watchlist." : "Added to watchlist.");
    } catch { setNotice("Watchlist storage is unavailable in this browser."); }
  }
  return <>
    <Link className="text-link back-link" href={synthetic ? "/discover" : "/discover?mode=real"}><ArrowLeftIcon size={16} /> Back to Discover</Link>
    <div className="profile-hero tone-lilac">
      <Avatar artist={artist} large />
      <div><p className="eyebrow">{[artist.genre, artist.country].filter(Boolean).join(" · ") || "ARTIST PROFILE"}</p><h1>{artist.name}</h1>
        <Badge stage={artist.trend_stage} /> {synthetic ? <DemoLabel demo /> : <span className="demo-label">
          {artist.dataMode === "real_streaming" ? "Authorized Streaming Intelligence" : "Real Artist Intelligence · Public Interest"}
        </span>}</div>
      {synthetic && <div className="profile-score"><strong>{displayValue(artist.breakout_score)}</strong><small>Breakout heuristic /100</small></div>}
    </div>
    <div className="profile-actions">
      <button type="button" className="secondary-button" aria-pressed={isSaved} onClick={toggle}>
        <BookmarkSimpleIcon size={18} weight={isSaved ? "fill" : "regular"} /> {isSaved ? "Saved to watchlist" : "Add to watchlist"}</button>
      {synthetic && <>
        <Link className="secondary-button" prefetch={false} href={`/forecast?artist=${id}${suffix}`}>Forecast <ArrowUpRightIcon size={16} /></Link>
        <Link className="secondary-button" prefetch={false} href={`/recommendations?artist=${id}${suffix}`}>Recommendations <ArrowUpRightIcon size={16} /></Link>
        <Link className="secondary-button" prefetch={false} href={`/studio?artist=${id}${suffix}`}>Plan in AI Studio <ArrowUpRightIcon size={16} /></Link>
        <Link className="secondary-button" prefetch={false} href={`/recruitment?artist=${id}`}>Review for recruitment <ArrowUpRightIcon size={16} /></Link>
        <Link className="secondary-button" prefetch={false} href={`/label?artist=${id}${suffix}`}>Open in Label Simulator <ArrowUpRightIcon size={16} /></Link>
      </>}
      <span role="status">{notice}</span>
    </div>
    {children}
  </>;
}
