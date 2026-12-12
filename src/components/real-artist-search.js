"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowUpRightIcon, MagnifyingGlassIcon } from "@phosphor-icons/react";
import { Avatar } from "./intelligence";

export default function RealArtistSearch({ initialQuery }) {
  const [query, setQuery] = useState(initialQuery);
  const [live, setLive] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState(null);
  const needle = query.trim();
  const requestKey = JSON.stringify([needle, live, attempt]);
  const current = result?.key === requestKey ? result : null;

  useEffect(() => {
    if (needle.length < 2) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const params = new URLSearchParams({ q: needle, live: String(live) });
        const response = await fetch(`/api/intelligence/real-search?${params}`, { signal: controller.signal });
        const data = await response.json();
        if (!response.ok) throw new Error(data.reason ?? "Search failed.");
        if (!controller.signal.aborted) setResult({ key: requestKey, data });
      } catch (error) {
        if (!controller.signal.aborted) setResult({ key: requestKey, error: error.message });
      }
    }, live ? 0 : 300);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [needle, live, requestKey]);

  const { items = [], ambiguous, provider_status: provider } = current?.data ?? {};
  return <>
    <form className="panel discover-search-row" onSubmit={(event) => {
      event.preventDefault();
      if (needle.length >= 2 && (!live || current)) { setLive(true); setAttempt((value) => value + 1); }
    }}>
      <label className="search-field"><MagnifyingGlassIcon size={20} aria-hidden="true" /><input id="artist-search" type="search" aria-label="Search real artists" placeholder="Search real artists" value={query} maxLength={100}
        onChange={(event) => { setLive(false); setQuery(event.target.value); }} /></label>
      <button className="primary-button" disabled={needle.length < 2 || (live && !current)}>Search live on Wikidata</button>
    </form>
    <div className="tool-result" aria-live="polite">
      {needle.length < 2 ? <p className="empty">Enter at least two characters to search the local roster.</p>
        : !current ? <p role="status" className="empty loading-inline"><i aria-hidden="true" />{live ? "Searching Wikidata…" : "Searching the local roster…"}</p>
          : current.error ? <p className="empty">{current.error} <button type="button" className="text-link"
            onClick={() => setAttempt((value) => value + 1)}>Retry search</button></p>
            : <>
              {provider && !["available", "not_requested"].includes(provider) &&
                <p className="tool-note">Wikidata status is {provider.replaceAll("_", " ")}. Local results are shown when available.</p>}
              {ambiguous && <p className="tool-note">Several identities match. Choose the correct artist using the Wikidata identifier.</p>}
              {!items.length && <p className="empty">No matching artists found.</p>}
              {!!items.length && <><p className="results-count">{items.length} {items.length === 1 ? "artist found" : "artists found"}</p><div className="artist-grid discover-grid">{items.map(({ artist, capabilities }) =>
                <article className="panel artist-card" key={artist.artist_id}>
                  <div className="artist-card-top"><Avatar artist={artist} />
                    <span className="stage">{artist.match_status === "verified_identity" ? "Verified identity" : "Wikidata candidate"}</span>
                  </div>
                  <div><h2>{artist.name}</h2><p>{[artist.genre, artist.country, artist.provider_ids.wikidata].filter(Boolean).join(" · ")}</p></div>
                  <details className="data-details"><summary>Data availability</summary><ul className="analysis-list">
                    <li>Wikipedia pageviews {capabilities.public_interest_views?.status === "available" ? "available" : "unavailable"}</li>
                    <li>Pageview forecast {capabilities.public_interest_forecasting?.status === "available" ? "available" : "unavailable"}</li>
                    <li>Authorized streaming history {capabilities.history?.status === "available" ? "available" : "unavailable"}</li>
                    {capabilities.history?.status === "available" && <li>Streaming forecast {capabilities.streams_forecasting?.status === "available" ? "available" : "unavailable"}</li>}
                  </ul></details>
                  <Link className="text-link" prefetch={false} aria-label={`View ${artist.name} profile`} href={`/discover/${encodeURIComponent(artist.artist_id)}`}>View profile <ArrowUpRightIcon size={15} aria-hidden="true" /></Link>
                </article>)}</div></>}
            </>}
    </div>
  </>;
}
