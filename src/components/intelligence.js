"use client";

import Image from "next/image";
import Link from "next/link";
import { useId, useState, useSyncExternalStore } from "react";
import {
  ArrowDownRightIcon, ArrowLeftIcon, ArrowRightIcon, ArrowUpRightIcon,
  BookmarkSimpleIcon, ChartLineUpIcon, CompassIcon, LightningIcon,
  MagnifyingGlassIcon, TargetIcon, SparkleIcon, UsersThreeIcon, WaveformIcon,
} from "@phosphor-icons/react";
import { displayValue, stages } from "@/lib/intelligence-values";

const periods = [7, 14, 30, 60, 90];
const seriesColors = ["#764fc7", "#c55287", "#537d22", "#4472b0"];
const metricLabels = {
  momentum: "Momentum", acceleration: "Acceleration", consistency: "Consistency",
  virality: "Virality", engagement_quality: "Engagement quality", audience_loyalty_proxy: "Audience loyalty",
  growth_sustainability: "Growth sustainability", trend_persistence: "Trend persistence", anomaly_score: "Anomaly score",
  platform_diversity: "Platform diversity", audience_fit: "Audience fit", saturation_risk: "Saturation risk",
};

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

function MomentumChart({ series, range, onRange, title = "Music industry momentum" }) {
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
  const active = hovered ?? picked;
  const date = dates.includes(active) ? active : dates.at(-1);
  const formatDate = (time) => new Intl.DateTimeFormat("en", { month: "short", day: "numeric", timeZone: "UTC" }).format(time);

  return (
    <section className="panel momentum-panel">
      <header className="panel-heading">
        <div><p className="eyebrow">MOMENTUM INDEX</p><h2>{title}</h2></div>
        {onRange && <div className="segments" aria-label="Chart period">{periods.map((days) => (
          <button type="button" key={days} aria-pressed={range === days} onClick={() => { setPicked(null); setHovered(null); onRange(days); }}>{days}D</button>
        ))}</div>}
      </header>
      {dates.length ? <>
        <div className="chart">
          <div className="chart-y" aria-hidden="true">{[100, 75, 50, 25, 0].map((tick) => <span key={tick}>{tick}</span>)}</div>
          <div className="chart-plot">
            <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
              <defs><linearGradient id={gradient} x2="0%" y2="100%"><stop stopColor="#b28fe9" stopOpacity=".33" /><stop offset="100%" stopColor="#b28fe9" stopOpacity="0" /></linearGradient></defs>
              {[0, 25, 50, 75, 100].map((tick) => <line key={tick} x1="0" x2="100" y1={tick} y2={tick} stroke="#e9e3ed" vectorEffect="non-scaling-stroke" />)}
              {visible.map(({ points, color, name }, index) => {
                const coordinates = points.map(({ date, value }) => `${x(date)},${100 - value}`).join(" ");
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
              return point && <span key={name} className="chart-marker" style={{ left: `${x(date)}%`, top: `${100 - point.value}%`, background: color }} />;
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

function ActivityGrid({ points }) {
  const values = points.slice(-15).map(({ value }) => value);
  return <div className="activity-grid" aria-label="Historical momentum samples">
    {values.map((value, index) => <span key={index} style={{ "--intensity": .13 + value / 115 }} title={`Momentum ${value}`} />)}
  </div>;
}

function HeroArtwork() {
  return <div className="hero-art" aria-hidden="true">
    <div className="hero-orbit" /><div className="hero-star">{Array.from({ length: 6 }, (_, index) => <i key={index} style={{ "--turn": `${index * 60}deg` }} />)}<b /></div>
    <div className="hero-ball" /><SparkleIcon className="hero-sparkle" weight="fill" />
  </div>;
}

export function Dashboard({ artists, trends, demo, summary, top: ranking, trendStatus, opportunities = [], source }) {
  const [range, setRange] = useState(30);
  const top = ranking?.length ? ranking.map((artist) => ({ ...artist, breakout_score: artist.rankingScore }))
    : artists.filter(({ breakout_score }) => Number.isFinite(breakout_score)).sort((a, b) => b.breakout_score - a.breakout_score).slice(0, 4);
  const rising = artists.filter(({ trend_stage }) => trend_stage === "rising").length;
  const emerging = trends.filter(({ stage }) => stage === "emerging" || stage === "rising").length;
  const average = demo && artists.length ? (artists.reduce((sum, { breakout_score }) => sum + breakout_score, 0) / artists.length).toFixed(1) : null;
  const lead = trends.filter(({ acceleration }) => Number.isFinite(acceleration)).sort((a, b) => b.acceleration - a.acceleration)[0];
  const cards = [
    { label: "Artists tracked", value: summary?.artists ?? artists.length, note: summary?.artists == null ? "In the current catalog" : "In the dataset", color: "yellow", icon: UsersThreeIcon },
    { label: "Emerging trends", value: demo ? emerging : summary?.trends, note: "Emerging or rising signals", color: "pink", icon: TargetIcon },
    { label: "Rising artists", value: demo ? rising : summary?.rising, note: "In the rising stage", color: "lime", icon: LightningIcon },
    { label: "Avg. breakout potential", value: demo ? average : summary?.average, note: "Across tracked artists", color: "blue", icon: ChartLineUpIcon },
  ];

  return <>
    <header className="dashboard-hero">
      <div className="hero-copy">
        <div className="hero-top"><span className="eyebrow"><WaveformIcon size={17} weight="bold" /> MUSIC INTELLIGENCE</span><DemoLabel demo={demo} />{source && <span className="demo-label">{source}</span>}</div>
        <h1>Good morning,<br />Music Executive<span>.</span></h1>
        <p>Discover emerging talent, understand music trends, and build the next breakout artist.</p>
        <Link className="primary-button" href="/discover">Explore artists <ArrowUpRightIcon size={16} weight="bold" /></Link>
      </div>
      <HeroArtwork />
    </header>
    <div className="metric-grid" aria-label="Music intelligence overview">
      {cards.map(({ label, value, note, color, icon: Icon }) => (
        <article className={`metric-card tone-${color}`} key={label}>
          <div><span>{label}</span><Icon size={21} weight="duotone" /></div>
          <strong>{displayValue(value)}</strong><small>{note}</small>
        </article>
      ))}
    </div>
    <div className="overview-grid">
      <MomentumChart series={trends.slice(0, 3)} range={range} onRange={setRange} />
      <section className="panel signal-panel">
        <header className="panel-heading"><div><p className="eyebrow">INTELLIGENCE FEED</p><h2>Signal of the day</h2></div><SparkleIcon size={21} weight="fill" /></header>
        {lead ? <>
          <SignalMap trend={lead} />
          <div className="signal-summary"><strong>{lead.name}</strong><Badge stage={lead.stage} /></div>
          <p>Acceleration {lead.acceleration > 0 ? "+" : ""}{lead.acceleration} · Saturation risk {displayValue(lead.saturation_risk, "/100")}</p>
          <Link className="text-link" href={`/radar?trend=${encodeURIComponent(lead.id)}`}>Open Trend Radar <ArrowRightIcon size={15} /></Link>
        </> : <p className="empty">{trendStatus === "error" ? "The market API is unavailable right now." : "No trend signals available."}</p>}
      </section>
      <section className="panel">
        <header className="panel-heading"><h2>Artists to watch</h2><Link className="text-link" href="/discover">View artists <ArrowRightIcon size={15} /></Link></header>
        {top.length ? top.map((artist) => <ArtistRow artist={artist} key={artist.id} />) : <p className="empty">No artists in the catalog yet.</p>}
      </section>
      <section className="panel genre-panel">
        <header className="panel-heading"><h2>Genre momentum</h2><TargetIcon size={21} weight="duotone" /></header>
        {trends.length ? trends.slice(0, 4).map((trend, index) => <Link className="genre-row" key={trend.id} href={`/radar?trend=${encodeURIComponent(trend.id)}`}>
          <span>{trend.genre}<Badge stage={trend.stage} /></span>
          {trend.momentum == null ? <span /> : <progress aria-label={`${trend.genre} momentum`} value={trend.momentum} max="100" style={{ "--bar-color": seriesColors[index] }} />}
          <strong>{displayValue(trend.momentum)}</strong>
        </Link>) : <p className="empty">No genres available.</p>}
      </section>
      {!!opportunities.length && <section className="panel"><header className="panel-heading"><h2>Market opportunities</h2><Link className="text-link" href="/market">Explore market</Link></header><InsightRows rows={opportunities.slice(0, 4)} /></section>}
    </div>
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

export function Discover({ artists, demo, initialQuery = "", summary = [] }) {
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
    {!!summary.length && <details className="panel data-details"><summary>About the intelligence features</summary><InsightRows rows={summary} /></details>}
    <p className="results-count" role="status">{results.length} {results.length === 1 ? "artist" : "artists"}</p>
    {results.length ? <div className="artist-grid">{visibleArtists.map((artist) => (
      <article className="panel artist-card" key={artist.id}>
        <div className="artist-card-top"><Avatar artist={artist} /><Badge stage={artist.trend_stage} /></div>
        <h2>{artist.name}</h2><p>{displayValue(artist.genre)} · {displayValue(artist.country)}</p>
        <div className="profile-metrics artist-card-metrics"><span><strong>{displayValue(artist.breakout_score)}</strong>Breakout</span><span><strong>{displayValue(artist.metrics.momentum)}</strong>Momentum</span><span><strong>{displayValue(artist.metrics.acceleration)}</strong>Acceleration</span></div>
        <Link className="text-link" href={`/discover/${encodeURIComponent(artist.id)}`}>View profile <ArrowUpRightIcon size={15} /></Link>
      </article>
    ))}</div> : <div className="panel empty"><CompassIcon size={28} weight="duotone" /><p>No artists match these filters.</p><button type="button" className="text-link" onClick={reset}>Reset filters</button></div>}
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

function InsightRows({ rows }) {
  return <ul className="analysis-list">{rows.map((entry, index) => <li key={entry.title + index}>
    <strong>{entry.title}</strong>{entry.flag && <span className="stage">{entry.flag}</span>}{entry.date && <small>{entry.date}</small>}
    {entry.detail && <p>{entry.detail}</p>}{entry.limitation && <small>{entry.limitation}</small>}
  </li>)}</ul>;
}

function ArtistInsights({ artist }) {
  const items = [["signals", "Signals"], ["anomalies", "Anomalies"], ["recommendations", "Recommendations"], ["similar", "Similar artists"]];
  return <div className="overview-grid">
    {items.map(([id, label]) => {
      const rows = artist.insights[id];
      return <section className="panel" key={id}><header className="panel-heading"><h2>{label}</h2></header>
        {!rows.length ? <p className="empty">{artist.moduleStatus[id] === "error" ? "Could not load this section." : artist.moduleStatus[id] === "ready" ? "No entries returned." : "This endpoint is not available yet."}</p>
          : id === "similar" ? rows.map((row) => <ArtistRow artist={row} key={row.id} />) : <InsightRows rows={rows} />}
      </section>;
    })}
  </div>;
}

export function ArtistProfile({ artist, demo }) {
  const saved = useWatchlist();
  const isSaved = saved.includes(artist.id);
  const [notice, setNotice] = useState("");
  const [analysis, setAnalysis] = useState(false);
  const artistHistory = artist.trend_history ?? [];
  function toggle() {
    try {
      localStorage.setItem(WATCHLIST, JSON.stringify(isSaved ? saved.filter((id) => id !== artist.id) : [...saved, artist.id]));
      window.dispatchEvent(new Event("vybe-watchlist"));
      setNotice(isSaved ? "Removed from watchlist." : "Added to watchlist.");
    } catch { setNotice("Watchlist storage is unavailable in this browser."); }
  }
  return <>
    <Link className="text-link back-link" href="/discover"><ArrowLeftIcon size={16} /> Back to Discover</Link>
    <div className="profile-hero tone-lilac">
      <Avatar artist={artist} large />
      <div><p className="eyebrow">{displayValue(artist.genre)} · {displayValue(artist.country)}</p><h1>{artist.name}</h1><p>{artist.description}</p>
        <Badge stage={artist.trend_stage} /> <DemoLabel demo={demo || artist.synthetic} /> {artist.data_source && <span className="demo-label">{artist.data_source}</span>}</div>
      <div className="profile-score"><strong>{displayValue(artist.breakout_score)}</strong><small>Breakout potential</small></div>
    </div>
    <div className="profile-actions"><button type="button" className="primary-button" onClick={() => setAnalysis(!analysis)} aria-expanded={analysis} aria-controls="artist-analysis"><SparkleIcon size={18} /> {analysis ? "Close analysis" : "Analyze this artist"}</button><button type="button" className="secondary-button" aria-pressed={isSaved} onClick={toggle}><BookmarkSimpleIcon size={18} weight={isSaved ? "fill" : "regular"} /> {isSaved ? "Saved to watchlist" : "Add to watchlist"}</button>
      <Link className="secondary-button" href={`/studio?artist=${encodeURIComponent(artist.id)}`}>Plan in AI Studio <ArrowUpRightIcon size={16} /></Link>
      <Link className="secondary-button" href={`/recruitment?artist=${encodeURIComponent(artist.id)}`}>Review for recruitment <ArrowUpRightIcon size={16} /></Link>
      <Link className="secondary-button" href={`/label?artist=${encodeURIComponent(artist.id)}`}>Open in Label Simulator <ArrowUpRightIcon size={16} /></Link><span role="status">{notice}</span></div>
    {analysis && <section id="artist-analysis" className="panel analysis-panel"><h2>Artist intelligence</h2>
      {demo ? <dl>
        <div><dt>Strengths</dt><dd>Audience fit is {artist.metrics.audience_fit}/100.</dd></div>
        <div><dt>Weaknesses</dt><dd>Platform diversity is {artist.metrics.platform_diversity}/100.</dd></div>
        <div><dt>Growth opportunity</dt><dd>Use the momentum history to explore timing for the next release.</dd></div>
        <div><dt>Risks</dt><dd>Saturation risk is {artist.metrics.saturation_risk}/100 in this simulation.</dd></div>
      </dl> : <p>{typeof artist.intelligence === "string" ? artist.intelligence : "An analysis has not been supplied for this artist."}</p>}
    </section>}
    <section className="panel profile-metrics full-metrics" aria-label="Artist metrics">
      {Object.entries(metricLabels).map(([key, label]) => <span key={key}><strong>{displayValue(artist.metrics[key])}</strong>{label}</span>)}
    </section>
    <MomentumChart series={[{ name: artist.name, history: artistHistory }]} range={30} title="Historical momentum" />
    {!!artistHistory.length && <section className="panel activity-panel"><h2>Momentum samples</h2><ActivityGrid points={artistHistory} /></section>}
    {artist.insights && <ArtistInsights artist={artist} />}
  </>;
}

export function TrendRadar({ trends, selectedId, status, demo, artists }) {
  const [stage, setStage] = useState("");
  const [range, setRange] = useState(30);
  const [selected, setSelected] = useState(selectedId);
  const visible = trends.filter((trend) => !stage || trend.stage === stage);
  const active = visible.find((trend) => trend.id === selected) ?? visible[0];
  const related = active && artists.filter((artist) => artist.genre === active.genre);
  const availableStages = stages.filter((item) => trends.some((trend) => trend.stage === item));

  return <>
    <PageIntro label="TREND INTELLIGENCE" title="Trend Radar" description="Understand what’s rising, what’s peaking, and what’s next." demo={demo} />
    {!!availableStages.length && <div className="lifecycle" aria-label="Lifecycle filter">
      {availableStages.map((item) => <button key={item} type="button" aria-pressed={stage === item} onClick={() => setStage(stage === item ? "" : item)}><Badge stage={item} /><strong>{trends.filter((trend) => trend.stage === item).length}</strong></button>)}
    </div>}
    {visible.length ? <>
      <div className="radar-list panel" aria-label="Select a trend">
        {visible.map((trend) => <button type="button" key={trend.id} aria-pressed={active.id === trend.id} onClick={() => setSelected(trend.id)}><WaveformIcon size={21} weight="duotone" /><span><strong>{trend.name}</strong><small>{trend.genre}</small></span><Badge stage={trend.stage} /></button>)}
      </div>
      <div className="overview-grid radar-overview">
        <MomentumChart series={visible} range={range} onRange={setRange} title="Genre momentum over time" />
        <section className="panel signal-panel">
          <header className="panel-heading"><div><p className="eyebrow">TREND PROFILE</p><h2>{active.name}</h2></div><Badge stage={active.stage} /></header>
          <SignalMap trend={active} />
          <div className="profile-metrics"><span><strong>{displayValue(active.momentum)}</strong>Momentum</span><span><strong>{displayValue(active.acceleration)}</strong>Acceleration</span><span><strong>{displayValue(active.saturation_risk)}</strong>Saturation risk</span></div>
          <p>{active.description}</p>
        </section>
        <section className="panel">
          <header className="panel-heading"><h2>Related artists</h2></header>
          {related.length ? related.map((artist) => <ArtistRow key={artist.id} artist={artist} />) : <p className="empty">No matching artists.</p>}
        </section>
        <section className="panel genre-panel">
          <header className="panel-heading"><h2>Acceleration &amp; saturation</h2></header>
          {visible.map((trend) => <div className="trend-comparison" key={trend.id}>{trend.genre}<span>{trend.acceleration == null ? "N/A" : <>{trend.acceleration >= 0 ? <ArrowUpRightIcon size={15} /> : <ArrowDownRightIcon size={15} />}{trend.acceleration}</>}</span><small>Risk {displayValue(trend.saturation_risk, "/100")}</small></div>)}
        </section>
      </div>
    </> : <div className="panel empty"><p>{status === "error" ? "The market API is unavailable right now." : status === "unavailable" ? "The market trends endpoint is not available yet." : "No trends returned."}</p>{stage && <button className="text-link" type="button" onClick={() => setStage("")}>Show all trends</button>}</div>}
  </>;
}
