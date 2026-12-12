"use client";

import Link from "next/link";
import { useState, useSyncExternalStore } from "react";
import { ArrowUpRightIcon, BookmarkSimpleIcon, MagnifyingGlassIcon, ScalesIcon, UsersThreeIcon } from "@phosphor-icons/react";

const stages = ["To review", "Contacted", "In discussion", "Offer sent", "Signed", "Passed"];
const signals = [
  ["Breakout", (artist) => artist.breakout_score],
  ["Momentum", (artist) => artist.metrics.momentum],
  ["Consistency", (artist) => artist.metrics.consistency],
  ["Audience fit", (artist) => artist.metrics.audience_fit],
  ["Saturation risk", (artist) => artist.metrics.saturation_risk],
];
const format = (value) => Number.isFinite(value) ? `${value}/100` : "—";
const storageEvent = "vybe:recruitment-change";
const emptySnapshot = () => "[]";
const pageSize = 12;

function subscribe(callback) {
  window.addEventListener("storage", callback);
  window.addEventListener(storageEvent, callback);
  return () => {
    window.removeEventListener("storage", callback);
    window.removeEventListener(storageEvent, callback);
  };
}

function readPipeline(raw) {
  try {
    const records = new Map(JSON.parse(raw));
    for (const [id, entry] of records) {
      if (typeof id !== "string" || !stages.includes(entry?.stage) || typeof entry.note !== "string") records.delete(id);
    }
    return records;
  } catch {
    return new Map();
  }
}

function Comparison({ artists, onClear }) {
  if (!artists.length) return null;
  return <section className="panel" aria-labelledby="recruitment-comparison">
    <div className="recruitment-head"><h2 id="recruitment-comparison"><ScalesIcon size={20} weight="duotone" /> Compare artists</h2>
      <button type="button" className="text-link" onClick={onClear}>Clear comparison</button></div>
    <div className="recruitment-table" role="region" aria-label="Artist comparison" tabIndex={0}><table>
      <thead><tr><th scope="col">Signal</th>{artists.map(({ id, name, synthetic }) =>
        <th scope="col" key={id}>{name}{synthetic && <small>Demo data</small>}</th>)}</tr></thead>
      <tbody>{signals.map(([label, score]) => <tr key={label}>
        <th scope="row">{label}</th>{artists.map((artist) => <td key={artist.id}>{format(score(artist))}</td>)}
      </tr>)}</tbody>
    </table></div>
  </section>;
}

function Candidate({ artist, entry, compared, canCompare, onCompare, onShortlist, onUpdate }) {
  const { id, name, country, genre, source, synthetic } = artist;
  const reference = encodeURIComponent(id);
  return <article className="panel recruitment-candidate">
    <div className="recruitment-head"><div>
      <p className="eyebrow">{[genre, country].filter(Boolean).join(" · ")}</p><h3>{name}</h3>
    </div>{synthetic && <span className="demo-label">Demo data</span>}</div>
    <dl>{signals.map(([label, score]) => <div key={label}><dt>{label}</dt><dd>{format(score(artist))}</dd></div>)}</dl>
    <div className="lab-draft-actions">
      <button type="button" className="secondary-button" aria-label={`Shortlist ${name}`} aria-pressed={!!entry} onClick={onShortlist}
        title={entry ? "Remove from shortlist" : "Add to shortlist"}>
        <BookmarkSimpleIcon size={16} weight={entry ? "fill" : "regular"} /> {entry ? "Shortlisted" : "Shortlist"}
      </button>
      <button type="button" className="secondary-button" aria-label={`Compare ${name}`} aria-pressed={compared}
        disabled={!compared && !canCompare} onClick={onCompare}>Compare</button>
    </div>
    {entry && <div className="recruitment-tracking">
      <label>Recruitment stage<select aria-label={`Stage for ${name}`} value={entry.stage} onChange={(event) => onUpdate({ stage: event.target.value })}>
        {stages.map((stage) => <option key={stage}>{stage}</option>)}
      </select></label>
      <label>Notes<textarea aria-label={`Notes for ${name}`} value={entry.note} rows={2} maxLength={1000}
        placeholder="Next step or conversation details" onChange={(event) => onUpdate({ note: event.target.value })} /></label>
    </div>}
    <div className="lab-draft-actions">
      {source === "discover" && <Link className="text-link" href={`/discover/${reference}`}>Artist profile <ArrowUpRightIcon size={13} /></Link>}
      <Link className="text-link" href={`/label?artist=${reference}`}>Test in Simulator <ArrowUpRightIcon size={13} /></Link>
    </div>
  </article>;
}

export default function Recruitment({ artists, initialId, uid }) {
  const key = `vybe:recruitment:${uid}`;
  const [query, setQuery] = useState(artists.find(({ id }) => id === initialId)?.name ?? "");
  const [sort, setSort] = useState("0");
  const [filter, setFilter] = useState("all");
  const [selection, setSelection] = useState([]);
  const [page, setPage] = useState(1);
  const [error, setError] = useState("");

  function snapshot() {
    try { return window.localStorage.getItem(key) ?? emptySnapshot(); }
    catch { return emptySnapshot(); }
  }

  const pipeline = readPipeline(useSyncExternalStore(subscribe, snapshot, emptySnapshot));
  const shortlisted = artists.filter(({ id }) => pipeline.has(id));
  const comparison = selection.map((id) => artists.find((artist) => artist.id === id)).filter(Boolean);
  const search = query.trim().toLowerCase();
  const [, score] = signals[Number(sort)];
  const direction = sort === "4" ? 1 : -1;
  const priority = (artist) => Number.isFinite(score(artist)) ? score(artist) * direction : Infinity;
  const results = (filter === "all" ? artists : shortlisted)
    .filter(({ name, genre, country }) => [name, genre, country].some((value) => value?.toLowerCase().includes(search)))
    .filter(({ id }) => filter === "all" || filter === "shortlist" || pipeline.get(id)?.stage === filter)
    .sort((a, b) => priority(a) - priority(b) || a.name.localeCompare(b.name));
  const pages = Math.max(1, Math.ceil(results.length / pageSize));
  const currentPage = Math.min(page, pages);

  function update(id, change) {
    const saved = readPipeline(snapshot());
    if (change) saved.set(id, { stage: stages[0], note: "", ...saved.get(id), ...change });
    else saved.delete(id);
    try {
      localStorage.setItem(key, JSON.stringify([...saved]));
      window.dispatchEvent(new Event(storageEvent));
      setError("");
    } catch { setError("Shortlist changes could not be saved in this browser."); }
  }

  function compare(id) {
    setSelection((selected) => selected.includes(id) ? selected.filter((item) => item !== id)
      : selected.length < 3 ? [...selected, id] : selected);
  }

  return <div className="recruitment-workspace">
    <section className="panel" aria-labelledby="recruitment-catalog">
      <div className="recruitment-head"><h2 id="recruitment-catalog"><UsersThreeIcon size={22} weight="duotone" /> Artist catalog</h2>
        <span className="lab-muted">{shortlisted.length} shortlisted</span></div>
      <div className="recruitment-controls">
        <label><span><MagnifyingGlassIcon size={14} /> Search</span><input type="search" value={query} placeholder="Artist, genre or country" maxLength={120}
          onChange={(event) => { setQuery(event.target.value); setPage(1); }} /></label>
        <label>Show<select value={filter} onChange={(event) => { setFilter(event.target.value); setPage(1); }}>
          <option value="all">All artists</option><option value="shortlist">Shortlist</option>
          <optgroup label="Shortlist stages">{stages.map((stage) => <option key={stage}>{stage}</option>)}</optgroup>
        </select></label>
        <label>Sort by<select value={sort} onChange={(event) => { setSort(event.target.value); setPage(1); }}>
          {signals.map(([label], index) => <option key={label} value={index}>{index === 4 ? "Lowest saturation risk" : label}</option>)}
        </select></label>
      </div>
      <p className="lab-muted" role="status">{results.length} {results.length === 1 ? "match" : "matches"} · Compare up to 3 artists · Shortlist saved in this browser</p>
      {error && <p className="tool-note lab-error" role="alert">{error}</p>}
    </section>
    <Comparison artists={comparison} onClear={() => setSelection([])} />
    {results.length ? <div className="recruitment-grid">{results.slice((currentPage - 1) * pageSize, currentPage * pageSize).map((artist) => {
      const { id } = artist;
      const entry = pipeline.get(id);
      return <Candidate artist={artist} key={id} entry={entry} compared={selection.includes(id)} canCompare={selection.length < 3}
        onCompare={() => compare(id)} onShortlist={() => update(id, entry ? null : {})} onUpdate={(change) => update(id, change)} />;
    })}</div> : <p className="panel empty">{artists.length ? "No candidates match these filters." : "The artist catalog is currently unavailable."}</p>}
    {pages > 1 && <div className="catalog-pages">
      <button type="button" className="secondary-button" disabled={currentPage === 1} onClick={() => setPage(currentPage - 1)}>Previous</button>
      <span role="status">Page {currentPage} of {pages}</span>
      <button type="button" className="secondary-button" disabled={currentPage === pages} onClick={() => setPage(currentPage + 1)}>Next</button>
    </div>}
  </div>;
}
