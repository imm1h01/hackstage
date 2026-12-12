"use client";

import Image from "next/image";
import Link from "next/link";
import { useId, useState, useSyncExternalStore } from "react";
import {
  ArrowDownRightIcon, ArrowLeftIcon, ArrowRightIcon, ArrowUpRightIcon,
  BookmarkSimpleIcon, ChartLineUpIcon, CompassIcon, LightningIcon,
  MagnifyingGlassIcon, TargetIcon, SparkleIcon, UsersThreeIcon, WaveformIcon,
} from "@phosphor-icons/react";
import { displayValue, percent, stages } from "@/lib/intelligence-values";

const periods = [7, 14, 30, 60, 90];
const seriesColors = ["#764fc7", "#c55287", "#537d22", "#4472b0"];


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

export function Avatar({ artist, large = false }) {
  return (
    <span className={`artist-avatar artist-avatar--${artist.color || "lilac"}${large ? " artist-avatar--large" : ""}`}>
      {artist.image_url
        ? <Image src={artist.image_url} alt="" fill sizes={large ? "160px" : "46px"} unoptimized />
        : <span>{initials(artist.name)}</span>}
    </span>
  );
}

function ArtistRow({ artist }) {
  return (
    <Link href={`/discover/${encodeURIComponent(artist.id)}`} className="artist-row">
      <Avatar artist={artist} />
      <span className="artist-name"><strong>{artist.name}</strong><small>{displayValue(artist.genre)} · {displayValue(artist.country)}</small></span>
      <Badge stage={artist.trend_stage} />
      <span className="score" title="Breakout potential">{displayValue(artist.breakout_score)}</span>
      <ArrowUpRightIcon className="row-arrow" size={16} aria-hidden="true" />
    </Link>
  );
}

function inRange(series, days) {
  const dates = series.flatMap(({ history = [] }) => history.map(({ date }) => Date.parse(date))).filter(Number.isFinite);
  const latest = dates.length ? Math.max(...dates) : Date.UTC(2026, 11, 12);
  return { latest, start: latest - days * 86400000 };
}

function MomentumChart({ series, range, onRange, title = "Simulated streams by genre" }) {
  const gradient = useId();
  const [picked, setPicked] = useState(null);
  const [hovered, setHovered] = useState(null);
  const { latest, start } = inRange(series, range);
  const x = (date) => (Date.parse(date) - start) / (latest - start) * 100;
  const visible = series.map(({ name, history = [] }, index) => ({
    name,
    color: seriesColors[index % seriesColors.length],
    points: history.filter(({ date, value }) => Date.parse(date) >= start && Number.isFinite(value))
      .sort((a, b) => a.date.localeCompare(b.date)),
  }));
  const dates = [...new Set(visible.flatMap(({ points }) => points.map(({ date }) => date)))].sort();
  const max = Math.max(1, ...visible.flatMap(({ points }) => points.map(({ value }) => value)));
  const active = hovered ?? picked;
  const date = dates.includes(active) ? active : dates.at(-1);
  const formatDate = (time) => new Intl.DateTimeFormat("en", { month: "short", day: "numeric", timeZone: "UTC" }).format(time);

  return (
    <section className="panel momentum-panel">
      <header className="panel-heading">
        <div><p className="eyebrow">SIMULATED STREAMS</p><h2>{title}</h2></div>
        {onRange && <div className="segments" aria-label="Chart period">{periods.map((days) => (
          <button type="button" key={days} aria-pressed={range === days} onClick={() => { setPicked(null); setHovered(null); onRange(days); }}>{days}D</button>
        ))}</div>}
      </header>
      {dates.length ? <>
        <div className="chart">
          <div className="chart-y" aria-hidden="true">{[100, 75, 50, 25, 0].map((tick) => <span key={tick}>{displayValue(Math.round(tick * max / 100))}</span>)}</div>
          <div className="chart-plot">
            <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
              <defs><linearGradient id={gradient} x2="0%" y2="100%"><stop stopColor="#b28fe9" stopOpacity=".33" /><stop offset="100%" stopColor="#b28fe9" stopOpacity="0" /></linearGradient></defs>
              {[0, 25, 50, 75, 100].map((tick) => <line key={tick} x1="0" x2="100" y1={tick} y2={tick} stroke="#e9e3ed" vectorEffect="non-scaling-stroke" />)}
              {visible.map(({ points, color, name }, index) => {
                const coordinates = points.map(({ date, value }) => `${x(date)},${100 - value * 100 / max}`).join(" ");
                return points.length > 1 && <g key={name}>
                  {index === 0 && <polygon points={`${x(points[0].date)},100 ${coordinates} ${x(points.at(-1).date)},100`} fill={`url(#${gradient})`} />}
                  <polyline points={coordinates} fill="none" stroke={color} strokeWidth={index === 0 ? 2.4 : 1.5} strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
                </g>;
              })}
            </svg>
            <div className="chart-targets" onMouseLeave={() => setHovered(null)}>
              {dates.map((day) => <button key={day} type="button" style={{ left: `${x(day)}%` }} aria-label={formatDate(Date.parse(day))}
                onMouseEnter={() => setHovered(day)} onFocus={() => setPicked(day)} onClick={() => setPicked(day)} />)}
            </div>
            {date && <span className="chart-crosshair" style={{ left: `${x(date)}%` }} aria-hidden="true" />}
            {visible.map(({ points, color, name }) => {
              const point = points.find((item) => item.date === date);
              return point && <span key={name} className="chart-marker" style={{ left: `${x(date)}%`, top: `${100 - point.value * 100 / max}%`, background: color }} />;
            })}
          </div>
          <div className="chart-x" aria-hidden="true">{[start, (start + latest) / 2, latest].map((tick) => <span key={tick}>{formatDate(tick)}</span>)}</div>
        </div>
        <div className="chart-values" aria-live="polite">
          <time dateTime={date}>{formatDate(Date.parse(date))}</time>
          {visible.map(({ points, name, color }) => <span key={name}><i style={{ background: color }} />{name} <strong>{displayValue(points.find((point) => point.date === date)?.value)}</strong></span>)}
        </div>
      </> : <p className="empty">No history in this range.</p>}
    </section>
  );
}

function SignalMap({ trend }) {
  return (
    <div className="signal-map" aria-hidden="true">
      <svg viewBox="0 0 220 120">
        <path d="M37 89H83L110 60H183M37 31H81L110 60L171 96M110 60V17" />
        {[ [37, 89], [37, 31], [183, 60], [171, 96], [110, 17] ].map(([x, y]) => <circle key={x + ":" + y} cx={x} cy={y} r="5" />)}
        <circle className="signal-ring" cx="110" cy="60" r="31" />
        <circle className="signal-core" cx="110" cy="60" r="23" />
      </svg>
      <strong>{displayValue(trend.momentum)}</strong>
    </div>
  );
}

function HeroArtwork() {
  return <div className="hero-art" aria-hidden="true">
    <div className="hero-orbit" /><div className="hero-star">{Array.from({ length: 6 }, (_, index) => <i key={index} style={{ "--turn": `${index * 60}deg` }} />)}<b /></div>
    <div className="hero-ball" /><SparkleIcon className="hero-sparkle" weight="fill" />
  </div>;
}

export function Dashboard({ overview, status, reason, spotlight, children }) {
  const snapshot = overview?.dataset;
  const activity = overview?.activity;
  const cards = [
    { label: "Artists tracked", value: displayValue(snapshot?.artist_count), note: "Fictional artist catalog", color: "yellow", icon: UsersThreeIcon },
    { label: "Observed streams", value: displayValue(activity?.observed_streams), note: "Across the analysis window", color: "pink", icon: TargetIcon },
    { label: "Aggregate growth", value: displayValue(activity?.comparable_growth_pct, "%"), note: "Comparable artist cohort", color: "lime", icon: LightningIcon },
    { label: "Coverage", value: percent(activity?.observation_coverage), note: "Observed artist-days", color: "blue", icon: ChartLineUpIcon },
  ];
  return <>
    <header className="dashboard-hero">
      <div className="hero-copy">
        <div className="hero-top"><span className="eyebrow"><WaveformIcon size={17} weight="bold" /> MUSIC INTELLIGENCE</span><DemoLabel demo /></div>
        <h1>Good morning,<br />Music Executive<span>.</span></h1>
        <p>Discover emerging talent, understand music trends, and build the next breakout artist.</p>
        <Link className="primary-button" href="/discover">Explore artists <ArrowUpRightIcon size={16} weight="bold" /></Link>
      </div>
      <HeroArtwork />
    </header>
    {spotlight}
    {spotlight && <h2>Synthetic demo analytics</h2>}
    {status !== "ready" && <div className="panel empty" role="status">{reason ?? "The synthetic catalog is unavailable."}
      <br /><button type="button" className="text-link" onClick={() => window.location.reload()}>Retry overview</button></div>}
    <div className="metric-grid" aria-label="Synthetic music intelligence overview">
      {cards.map(({ label, value, note, color, icon: Icon }) => (
        <article className={`metric-card tone-${color}`} key={label}>
          <div><span>{label}</span><Icon size={21} weight="duotone" /></div>
          <strong>{value}</strong><small>{note}</small>
        </article>
      ))}
    </div>
    {snapshot && <p className="tool-note">Historical data {snapshot.start_date} to {snapshot.end_date} · {overview.window_days}-day window ending {overview.as_of}</p>}
    {children}
  </>;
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

export function Discover({ artists, demo, initialQuery = "", status, reason, filtered, rankingsAvailable, definitions }) {
  const [query, setQuery] = useState(initialQuery);
  const [genre, setGenre] = useState("");
  const [country, setCountry] = useState("");
  const [stage, setStage] = useState("");
  const [sort, setSort] = useState("breakout_score");
  const [onlySaved, setOnlySaved] = useState(false);
  const [page, setPage] = useState(1);
  const saved = useWatchlist();
  const options = (key) => [...new Set(artists.map((artist) => artist[key]))].filter(Boolean).sort();
  const score = (artist) => sort === "breakout_score" ? artist.breakout_score : artist.metrics[sort];
  const results = artists.filter((artist) =>
    (!genre || artist.genre === genre) && (!country || artist.country === country)
    && (!stage || artist.trend_stage === stage) && (!onlySaved || saved.includes(artist.id))
    && artist.name.toLowerCase().includes(query.trim().toLowerCase())
  ).sort((a, b) => (score(b) ?? -Infinity) - (score(a) ?? -Infinity));
  const pageSize = 12;
  const totalPages = Math.max(1, Math.ceil(results.length / pageSize));
  const currentPage = Math.min(page, totalPages);
  const visibleArtists = results.slice((currentPage - 1) * pageSize, currentPage * pageSize);

  function filterWith(setValue) {
    return (value) => { setValue(value); setPage(1); };
  }

  function reset() {
    setQuery(""); setGenre(""); setCountry(""); setStage(""); setOnlySaved(false); setSort("breakout_score"); setPage(1);
  }

  return <>
    <PageIntro label="ARTIST INTELLIGENCE" title="Discover the next breakout artist." description="Find emerging talent before everyone else does." demo={demo} />
    <section className="panel filter-panel">
      <label className="search-field"><MagnifyingGlassIcon size={20} /><input id="artist-search" type="search" aria-label="Search by artist name" placeholder="Search by artist name" value={query} onChange={(event) => filterWith(setQuery)(event.target.value)} /></label>
      <div className="filters">
        <Filter label="Genre" value={genre} onChange={filterWith(setGenre)} options={options("genre")} />
        <Filter label="Country" value={country} onChange={filterWith(setCountry)} options={options("country")} />
        <Filter label="Stage" value={stage} onChange={filterWith(setStage)} options={options("trend_stage")} />
        <label>Sort by<select value={sort} onChange={(event) => filterWith(setSort)(event.target.value)}><option value="breakout_score">Breakout potential</option><option value="momentum">Momentum</option><option value="acceleration">Acceleration</option></select></label>
      </div>
      <div className="filter-actions"><button type="button" className="secondary-button" aria-pressed={onlySaved} onClick={() => filterWith(setOnlySaved)(!onlySaved)}><BookmarkSimpleIcon size={17} weight={onlySaved ? "fill" : "regular"} /> Watchlist ({saved.length})</button><button type="button" className="text-link" onClick={reset}>Reset filters</button></div>
    </section>
    {filtered && <p className="tool-note"><Link className="text-link" href="/discover?mode=synthetic">Clear catalog filters</Link></p>}
    {status === "ready" && !rankingsAvailable && <p className="tool-note">Some catalog scores could not load. <Link className="text-link" href="/rankings">View rankings</Link></p>}
    {!!definitions?.definitions?.length && <details className="panel data-details"><summary>About the intelligence features</summary>
      <ul className="analysis-list">{definitions.definitions.map((feature) => <li key={feature.name}><strong>{feature.name.replaceAll("_", " ")}</strong>
        <p>{feature.description}</p></li>)}</ul></details>}
    <p className="results-count" role="status">{results.length} {results.length === 1 ? "artist" : "artists"}</p>
    {results.length ? <div className="artist-grid">{visibleArtists.map((artist) => (
      <article className="panel artist-card" key={artist.id}>
        <div className="artist-card-top"><Avatar artist={artist} /><Badge stage={artist.trend_stage} /></div>
        <h2>{artist.name}</h2><p>{displayValue(artist.genre)} · {displayValue(artist.country)}</p>
        <div className="profile-metrics artist-card-metrics"><span><strong>{displayValue(artist.breakout_score, "/100")}</strong>Breakout</span><span><strong>{displayValue(artist.metrics.momentum, "/100")}</strong>Momentum</span><span><strong>{displayValue(artist.metrics.acceleration, "/100")}</strong>Acceleration</span></div>
        <Link className="text-link" href={`/discover/${encodeURIComponent(artist.id)}`}>View profile <ArrowUpRightIcon size={15} /></Link>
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
    <Link className="text-link back-link" href={synthetic ? "/discover?mode=synthetic" : artist.niche ? "/discover?mode=niche" : "/discover?mode=real"}><ArrowLeftIcon size={16} /> Back to Discover</Link>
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

export function TrendRadar({ trends, selectedId, status, demo, artists }) {
  const [stage, setStage] = useState("");
  const [range, setRange] = useState(30);
  const [selected, setSelected] = useState(selectedId);
  const visible = trends.filter((trend) => !stage || trend.lifecycle?.[stage] > 0);
  const active = visible.find((trend) => trend.id === selected) ?? visible[0];
  const related = active && artists.filter((artist) => artist.genre === active.genre);
  const availableStages = stages.filter((item) => trends.some((trend) => trend.lifecycle?.[item] > 0));

  return <>
    <PageIntro label="TREND INTELLIGENCE" title="Trend Radar" description="Compare observed streams and artist lifecycles across genres." demo={demo} />
    {!!availableStages.length && <div>
      <p className="tool-note">Filter genres by the confirmed lifecycle stages of their artists.</p>
      <div className="lifecycle" aria-label="Filter genres by artist lifecycle">
        {availableStages.map((item) => <button key={item} type="button" aria-pressed={stage === item}
          aria-label={`Genres with ${item} artists`} onClick={() => setStage(stage === item ? "" : item)}>
          <Badge stage={item} /><strong>{trends.filter((trend) => trend.lifecycle?.[item] > 0).length}</strong>
        </button>)}
      </div>
    </div>}
    {visible.length ? <>
      <div className="radar-list panel" aria-label="Select a trend">
        {visible.map((trend) => <button type="button" key={trend.id} aria-pressed={active.id === trend.id} onClick={() => setSelected(trend.id)}><WaveformIcon size={21} weight="duotone" /><span><strong>{trend.name}</strong><small>{displayValue(trend.market?.artist_count, " artists")}</small></span></button>)}
      </div>
      <div className="overview-grid radar-overview">
        <MomentumChart series={visible} range={range} onRange={setRange} title="Observed streams by genre" />
        <section className="panel signal-panel">
          <header className="panel-heading"><div><p className="eyebrow">TREND PROFILE</p><h2>{active.name}</h2></div></header>
          <SignalMap trend={active} />
          <div className="profile-metrics"><span><strong>{displayValue(active.momentum)}</strong>Momentum</span><span><strong>{displayValue(active.acceleration)}</strong>Acceleration</span><span><strong>{displayValue(active.market?.aggregate_growth_pct, "%")}</strong>Aggregate growth</span></div>
          <h3>Artist lifecycle distribution</h3>
          {active.lifecycle ? <div className="profile-metrics">{Object.entries(active.lifecycle).filter(([, count]) => count > 0)
            .map(([state, count]) => <span key={state}><strong>{count}</strong>{state.replaceAll("_", " ")}</span>)}</div>
            : <p className="empty">Lifecycle distribution is unavailable.</p>}
        </section>
        <section className="panel">
          <header className="panel-heading"><h2>Related artists</h2></header>
          {related.length ? related.map((artist) => <ArtistRow key={artist.id} artist={artist} />) : <p className="empty">No matching artists.</p>}
        </section>
        <section className="panel genre-panel">
          <header className="panel-heading"><h2>Acceleration &amp; aggregate growth</h2></header>
          {visible.map((trend) => <div className="trend-comparison" key={trend.id}>{trend.genre}<span>{trend.acceleration == null ? "N/A" : <>{trend.acceleration >= 0 ? <ArrowUpRightIcon size={15} /> : <ArrowDownRightIcon size={15} />}{trend.acceleration}</>}</span><small>Growth {displayValue(trend.market?.aggregate_growth_pct, "%")}</small></div>)}
        </section>
      </div>
    </> : <div className="panel empty"><p>{status === "error" ? "The market API is unavailable right now." : status === "unavailable" ? "The market trends endpoint is not available yet." : "No trends returned."}</p>{stage && <button className="text-link" type="button" onClick={() => setStage("")}>Show all trends</button>}</div>}
  </>;
}
