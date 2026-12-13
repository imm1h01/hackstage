"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowDownRightIcon, ArrowUpRightIcon, MinusIcon } from "@phosphor-icons/react";
import { ActivityChart } from "./activity-chart";
import { DataState } from "./analysis-details";
import { chartSegments } from "@/lib/forecast-chart";
import { displayValue } from "@/lib/intelligence-values";
import styles from "./trend-radar.module.css";

const previewSize = 6;
const day = 86_400_000;

function points(history) {
  return history.map(({ date, value }) => ({ date, actual: value, predicted: null, lowerBound: null, upperBound: null }));
}

function Sparkline({ history }) {
  const series = points(history);
  const values = series.map(({ actual }) => actual).filter(Number.isFinite);
  if (values.length < 2) return <span className={styles.noHistory}>Builds after a second day</span>;
  const first = Date.parse(series[0].date);
  const span = Date.parse(series.at(-1).date) - first || day;
  const min = Math.min(...values);
  const magnitude = Math.max(0.5, Math.max(...values) - min);
  return <svg className={styles.sparkline} viewBox="0 0 84 26" aria-hidden="true">
    {chartSegments(series, "actual").map((segment) => {
      const positions = segment.map(({ date, actual }) => `${2 + 80 * (Date.parse(date) - first) / span},${23 - 20 * (actual - min) / magnitude}`);
      return segment.length > 1
        ? <polyline key={segment[0].date} points={positions.join(" ")} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
        : <circle key={segment[0].date} cx={positions[0].split(",")[0]} cy={positions[0].split(",")[1]} r="2" fill="currentColor" />;
    })}
  </svg>;
}

function ShareChange({ value }) {
  if (!Number.isFinite(value)) return <strong aria-label="Change unavailable">New</strong>;
  const Icon = value > 0 ? ArrowUpRightIcon : value < 0 ? ArrowDownRightIcon : MinusIcon;
  return <strong className={styles.growth} data-direction={Math.sign(value)}>
    <Icon size={16} weight="bold" aria-hidden="true" />{value > 0 ? "+" : ""}{displayValue(value, " pp")}
  </strong>;
}

function discoverHref(name) {
  return `/discover?mode=real&q=${encodeURIComponent(name)}`;
}

function GenreProfile({ genre, scopeLabel }) {
  return <div className={styles.detailGrid} id="radar-trend-detail">
    <section className="panel" aria-labelledby="radar-chart-title">
      <header className={styles.panelHeading}>
        <div><h2 id="radar-chart-title">{genre.name}</h2><p>Share of the {scopeLabel} chart weight in this VYBE genre category, per day</p></div>
      </header>
      <ActivityChart fillObserved points={points(genre.history)} title={`${genre.name} share of chart weight`} source="Apple Music song genres and Deezer album genres · % of position-weighted chart entries" />
    </section>
    <section className="panel" aria-labelledby="radar-genre-metrics">
      <h2 id="radar-genre-metrics">Genre profile</h2>
      <dl className={styles.metrics}>
        <div><dt>Chart share</dt><dd>{displayValue(genre.share, "%")}</dd></div>
        <div><dt>Change</dt><dd><ShareChange value={genre.shareChange} /></dd></div>
        <div><dt>Artists</dt><dd>{displayValue(genre.artistCount)}</dd></div>
      </dl>
      <p className={styles.noHistory}>Each track counts once, in one category, weighted by its chart position. The categories add up to 100%.</p>
    </section>
    <section className={`panel ${styles.related}`} aria-labelledby="related-artists-title">
      <header className={styles.panelHeading}>
        <h2 id="related-artists-title">Top artists in {genre.name}</h2>
      </header>
      {genre.topArtists.length ? <ul className={styles.artistList}>{genre.topArtists.map((artist) => <li key={artist.artistId}>
        <Link href={discoverHref(artist.artistName)}>{artist.artistName}</Link>
        <span>Best position #{artist.bestPosition}</span>
      </li>)}</ul> : <DataState empty="No charting artists carry this genre." />}
    </section>
  </div>;
}

/** VYBE genre category trends from the live Apple Music and Deezer charts. */
export default function TrendRadar({ genres, scopeLabel }) {
  const [selected, setSelected] = useState(genres[0]?.id);
  const [showAll, setShowAll] = useState(false);
  const active = genres.find((genre) => genre.id === selected) ?? genres[0];
  const activeIndex = genres.findIndex(({ id }) => id === active?.id);
  const expanded = showAll || activeIndex >= previewSize;
  const shown = expanded ? genres : genres.slice(0, previewSize);
  if (!active) return <section className="panel"><h2>Genre trends</h2><DataState empty="No genre-tagged charts are stored for this market yet." /></section>;
  return <>
    <section className="panel" aria-labelledby="ranked-trends">
      <header className={styles.panelHeading}>
        <div><h2 id="ranked-trends">Genre trends</h2><p>Ranked by share of chart entries. Change compares with the previous collection day.</p></div>
      </header>
      <div className={styles.trackHead} aria-hidden="true"><span>Genre</span><span>Daily share</span><span>Change</span><span>Leading artist</span></div>
      <ul className={styles.trendList} aria-label="Select a genre">{shown.map((genre) => <li key={genre.id}>
        <button className={styles.trend} type="button" aria-pressed={active.id === genre.id} aria-controls="radar-trend-detail" onClick={() => setSelected(genre.id)}>
          <span className={styles.genre}><strong>{genre.name}</strong><small>{displayValue(genre.share, "% of chart weight")}</small></span>
          <span className={styles.sparkSlot}><Sparkline history={genre.history} /></span>
          <span className={styles.growthSlot}><ShareChange value={genre.shareChange} /><span className="sr-only"> share change</span></span>
          <span className={`${styles.phase} ${styles.leadArtist}`}><i aria-hidden="true" />{genre.topArtists[0]?.artistName ?? "—"}</span>
        </button>
      </li>)}</ul>
      {genres.length > previewSize && <button className="secondary-button" type="button" aria-expanded={expanded}
        onClick={() => {
          if (expanded && activeIndex >= previewSize) setSelected(genres[0].id);
          setShowAll(!expanded);
        }}>{expanded ? "Show fewer genres" : `Show all ${genres.length} genres`}</button>}
    </section>
    <GenreProfile genre={active} scopeLabel={scopeLabel} />
  </>;
}
