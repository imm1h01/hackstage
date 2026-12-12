"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowDownRightIcon, ArrowUpRightIcon, MinusIcon } from "@phosphor-icons/react";
import { ActivityChart } from "./activity-chart";
import { DataState } from "./analysis-details";
import { chartSegments } from "@/lib/forecast-chart";
import { displayValue, stages } from "@/lib/intelligence-values";
import styles from "./trend-radar.module.css";

const periods = [7, 14, 30, 60, 90];
const previewSize = 5;
const day = 86_400_000;
const growth = (trend) => trend.market?.aggregate_growth_pct;

function rankTrends(trends) {
  return [...trends].sort((a, b) => {
    const first = Number.isFinite(growth(a)) ? growth(a) : -Infinity;
    const second = Number.isFinite(growth(b)) ? growth(b) : -Infinity;
    return second - first || a.name.localeCompare(b.name);
  });
}

function historyWindow(history, days) {
  const end = Date.parse(history.at(-1)?.date);
  return history.filter(({ date }) => Date.parse(date) > end - days * day)
    .map(({ date, value }) => ({ date, actual: value, predicted: null, lowerBound: null, upperBound: null }));
}

function strongestStage(lifecycle) {
  return stages.reduce((leading, stage) =>
    (lifecycle?.[stage] ?? 0) > (lifecycle?.[leading] ?? 0) ? stage : leading, "");
}

function Sparkline({ history }) {
  const points = historyWindow(history, 30);
  const values = points.map(({ actual }) => actual).filter(Number.isFinite);
  if (values.length < 2) return <span className={styles.noHistory}>No history</span>;
  const first = Date.parse(points[0].date);
  const span = Date.parse(points.at(-1).date) - first || day;
  const min = Math.min(...values);
  const magnitude = Math.max(1, Math.max(...values) - min);
  return <svg className={styles.sparkline} viewBox="0 0 84 26" aria-hidden="true">
    {chartSegments(points, "actual").map((segment) => {
      const positions = segment.map(({ date, actual }) => `${2 + 80 * (Date.parse(date) - first) / span},${23 - 20 * (actual - min) / magnitude}`);
      return segment.length > 1
        ? <polyline key={segment[0].date} points={positions.join(" ")} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
        : <circle key={segment[0].date} cx={positions[0].split(",")[0]} cy={positions[0].split(",")[1]} r="2" fill="currentColor" />;
    })}
  </svg>;
}

function TrendGrowth({ value }) {
  if (!Number.isFinite(value)) return <strong aria-label="Growth unavailable">N/A</strong>;
  const Icon = value > 0 ? ArrowUpRightIcon : value < 0 ? ArrowDownRightIcon : MinusIcon;
  return <strong className={styles.growth} data-direction={Math.sign(value)}>
    <Icon size={16} weight="bold" aria-hidden="true" />{value > 0 ? "+" : ""}{displayValue(value, "%")}
  </strong>;
}

function TrendProfile({ trend, range, setRange, artists }) {
  const related = artists.filter((artist) => artist.genre === trend.genre);
  const lifecycle = Object.entries(trend.lifecycle ?? {}).filter(([, count]) => count > 0);
  return <div className={styles.detailGrid} id="radar-trend-detail">
    <section className="panel" aria-labelledby="radar-chart-title">
      <header className={styles.panelHeading}>
        <div><h2 id="radar-chart-title">{trend.name}</h2><p>Observed synthetic streams per day</p></div>
        <div className={styles.periods} role="group" aria-label="Chart period">
          {periods.map((days) => <button key={days} type="button" aria-label={`Last ${days} days`} aria-pressed={range === days} onClick={() => setRange(days)}>{days}D</button>)}
        </div>
      </header>
      <ActivityChart points={historyWindow(trend.history, range)} title={`Observed ${trend.name} streams over the last ${range} days`} source={`${range}-day window`} />
    </section>
    <section className="panel" aria-labelledby="radar-lifecycle-title">
      <h2 id="radar-lifecycle-title">Trend profile</h2>
      <dl className={styles.metrics}>
        <div><dt>Median momentum</dt><dd>{displayValue(trend.momentum)}</dd></div>
        <div><dt>Median acceleration</dt><dd>{displayValue(trend.acceleration)}</dd></div>
        <div><dt>Aggregate growth</dt><dd><TrendGrowth value={growth(trend)} /></dd></div>
      </dl>
      <h3>Artist lifecycle distribution</h3>
      {lifecycle.length ? <ul className={styles.stages} aria-label="Artist counts by stage">
        {lifecycle.map(([stage, count]) => <li key={stage}><span>{stage.replaceAll("_", " ")}</span><strong>{count}</strong></li>)}
      </ul> : <DataState empty="No confirmed lifecycle stages for this genre." />}
    </section>
    <section className={`panel ${styles.related}`} aria-labelledby="related-artists-title">
      <header className={styles.panelHeading}>
        <h2 id="related-artists-title">Related artists</h2>
        <Link className="text-link" href={`/market?genre=${encodeURIComponent(trend.genre)}`}>Explore this market <ArrowUpRightIcon size={14} aria-hidden="true" /></Link>
      </header>
      {related.length ? <ul className={styles.artistList}>{related.map((artist) => <li key={artist.id}>
        <Link href={`/discover/${encodeURIComponent(artist.id)}`}>{artist.name}</Link>
        <span>{displayValue(artist.country)}</span>
      </li>)}</ul> : <DataState empty="No matching artists." />}
    </section>
  </div>;
}

export default function TrendRadar({ trends, selectedId, status, artists }) {
  const [stage, setStage] = useState("");
  const [range, setRange] = useState(30);
  const [selected, setSelected] = useState(selectedId);
  const [showAll, setShowAll] = useState(false);
  const ordered = rankTrends(trends);
  const visible = stage ? ordered.filter((trend) => trend.lifecycle?.[stage] > 0) : ordered;
  const active = visible.find((trend) => trend.id === selected) ?? visible[0];
  const availableStages = stages.filter((item) => trends.some((trend) => trend.lifecycle?.[item] > 0));
  const activeIndex = visible.findIndex(({ id }) => id === active?.id);
  const firstId = visible[0]?.id;
  const expanded = showAll || activeIndex >= previewSize;
  const shown = expanded ? visible : visible.slice(0, previewSize);

  return <div className={styles.radar}>
    <header className={styles.intro}>
      <div><div className={styles.context}><span className="eyebrow">TREND INTELLIGENCE</span><span className="demo-label">Synthetic catalog</span></div>
        <h1>Trend Radar</h1><p>Compare genre growth and confirmed artist lifecycle stages.</p></div>
    </header>
    {active ? <>
      <section className="panel" aria-labelledby="ranked-trends">
        <header className={styles.panelHeading}>
          <div><h2 id="ranked-trends">Genre trends</h2><p>Ranked by aggregate growth · Sparklines show the last 30 days of streams</p></div>
          {!!availableStages.length && <label className={styles.filter}>Artist lifecycle
            <select value={stage} onChange={(event) => { setStage(event.target.value); setShowAll(false); }}>
              <option value="">All stages</option>{availableStages.map((item) =>
                <option key={item} value={item}>{item.replaceAll("_", " ")}</option>)}
            </select>
          </label>}
        </header>
        <div className={styles.trackHead} aria-hidden="true"><span>Genre</span><span>Recent streams</span><span>Growth</span><span>Most common stage</span></div>
        <ul className={styles.trendList} aria-label="Select a genre">{shown.map((trend) => {
          const dominant = strongestStage(trend.lifecycle);
          return <li key={trend.id}><button className={styles.trend} type="button" aria-pressed={active.id === trend.id}
            aria-controls="radar-trend-detail" onClick={() => setSelected(trend.id)}>
            <span className={styles.genre}><strong>{trend.name}</strong><small>{displayValue(trend.market?.artist_count, " artists")}</small></span>
            <span className={styles.sparkSlot}><Sparkline history={trend.history} /></span>
            <span className={styles.growthSlot}><TrendGrowth value={growth(trend)} /><span className="sr-only"> aggregate growth</span></span>
            <span className={styles.phase} data-stage={dominant || undefined}>{dominant || "Unknown stage"}</span>
          </button></li>;
        })}</ul>
        {visible.length > previewSize && <button className="secondary-button" type="button" aria-expanded={expanded}
          onClick={() => {
            if (expanded && activeIndex >= previewSize) setSelected(firstId);
            setShowAll(!expanded);
          }}>{expanded ? "Show fewer genres" : `Show all ${visible.length} genres`}</button>}
      </section>
      <TrendProfile trend={active} range={range} setRange={setRange} artists={artists} />
    </> : <section className="panel">
      <DataState result={{ status, reason: status === "error" ? "The market API is unavailable right now." : "Trend data is unavailable." }}
        href="/radar" empty="No trends returned." />
    </section>}
  </div>;
}
