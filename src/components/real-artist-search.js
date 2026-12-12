"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowUpRightIcon, MagnifyingGlassIcon } from "@phosphor-icons/react";
import { Avatar } from "./intelligence";

const providerNames = { local: "VYBE catalog", musicbrainz: "MusicBrainz", wikidata: "Wikidata", collector: "Authorized collector" };

export default function RealArtistSearch({ initialQuery }) {
  const [query, setQuery] = useState(initialQuery);
  const [live, setLive] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState(null);
  const [offset, setOffset] = useState(0);
  const needle = query.trim();
  const searchKey = JSON.stringify([needle, live]);
  const previous = result?.searchKey === searchKey ? result : null;
  const current = previous?.attempt === attempt && previous.offset === offset ? previous : null;

  useEffect(() => {
    if (needle.length < 2) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const params = new URLSearchParams({ q: needle, live: String(live), offset: String(offset) });
        const response = await fetch(`/api/intelligence/real-search?${params}`, { signal: controller.signal });
        const data = await response.json();
        if (!response.ok) throw new Error(data.reason ?? "Search failed.");
        if (!controller.signal.aborted) setResult((last) => {
          const prior = offset && last?.searchKey === searchKey ? last.data?.items ?? [] : [];
          const items = new Map(prior.map((item) => [item.artist.artist_id, item]));
          for (const item of data.items ?? []) items.set(item.artist.artist_id, item);
          return { searchKey, attempt, offset, data: { ...data, items: [...items.values()] } };
        });
      } catch (error) {
        if (!controller.signal.aborted) setResult((last) => ({
          searchKey, attempt, offset, error: error.message,
          data: offset && last?.searchKey === searchKey ? last.data : null,
        }));
      }
    }, live ? 0 : 300);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [needle, live, offset, searchKey, attempt]);

  const { items = [], ambiguous, providers, provider_status, next_offset: nextOffset } = previous?.data ?? {};
  const providerFailures = Object.entries(providers ?? { wikidata: provider_status }).filter(
    ([, status]) => status && !["available", "not_requested"].includes(status),
  );
  return <>
    <form className="panel discover-search-row" onSubmit={(event) => {
      event.preventDefault();
      if (needle.length >= 2 && (!live || current)) { setOffset(0); setLive(true); setAttempt((value) => value + 1); }
    }}>
      <label className="search-field"><MagnifyingGlassIcon size={20} aria-hidden="true" /><input id="artist-search" type="search" aria-label="Search real artists" placeholder="Search real artists" value={query} maxLength={100}
        onChange={(event) => { setOffset(0); setLive(false); setQuery(event.target.value); }} /></label>
      <button className="primary-button" disabled={needle.length < 2 || (live && !current)}>Search live providers</button>
    </form>
    <div className="tool-result" aria-live="polite">
      {needle.length < 2 ? <p className="empty">Enter at least two characters to search the local roster.</p> : <>
              {!current && <p role="status" className="empty loading-inline"><i aria-hidden="true" />{offset ? "Loading more artists…" : live ? "Searching MusicBrainz and Wikidata…" : "Searching the local roster…"}</p>}
              {current?.error && <p className="empty">{current.error} <button type="button" className="text-link"
                onClick={() => setAttempt((value) => value + 1)}>Retry search</button></p>}
              {!!providerFailures.length && <p className="tool-note">{providerFailures.map(([name, status]) =>
                `${providerNames[name] ?? name} is ${status.replaceAll("_", " ")}`).join(" · ")}. Results from available providers are shown.</p>}
              {ambiguous && <p className="tool-note">Several identities match. Compare the descriptions, countries and provider IDs.</p>}
              {current && !current.error && !items.length && <p className="empty">{providerFailures.length
                ? "No matches from the providers that responded." : live ? "No matching artists found." : "No local matches. Search live providers to find more artists."}</p>}
              {!!items.length && <><p className="results-count">{items.length} {items.length === 1 ? "artist found" : "artists found"}</p><div className="artist-grid discover-grid">{items.map(({ artist, capabilities }) =>
                <article className="panel artist-card" key={artist.artist_id}>
                  <div className="artist-card-top"><Avatar artist={artist} />
                    <span className="stage">{artist.match_status === "verified_identity" ? "Verified identity" : "Unverified candidate"}</span>
                  </div>
                  <div><h2>{artist.name}</h2><p>{[artist.artist_type, artist.genre, artist.country, artist.disambiguation].filter(Boolean).join(" · ")}</p></div>
                  <details className="data-details"><summary>Data availability</summary><ul className="analysis-list">
                    <li>Sources: {[...new Set([artist.identity_source, ...Object.keys(artist.provider_ids)])].map((name) => providerNames[name] ?? name).join(", ")}</li>
                    <li>Wikipedia pageviews {capabilities.public_interest_views?.status === "available" ? "available"
                      : artist.wikipedia_title || artist.provider_ids.wikidata || artist.provider_ids.musicbrainz ? "checked on profile" : "unavailable"}</li>
                    {capabilities.public_interest_forecasting?.status === "available" && <li>Pageview forecast available</li>}
                    <li>ListenBrainz {artist.provider_ids.musicbrainz || artist.provider_ids.wikidata ? "checked on profile" : "unavailable"}</li>
                    <li>Authorized streaming history {capabilities.history?.status === "available" ? "available" : "unavailable"}</li>
                    {capabilities.history?.status === "available" && <li>Streaming forecast {capabilities.streams_forecasting?.status === "available" ? "available" : "unavailable"}</li>}
                  </ul></details>
                  <Link className="text-link" prefetch={false} aria-label={`View ${artist.name} profile`} href={`/discover/${encodeURIComponent(artist.artist_id)}`}>View profile <ArrowUpRightIcon size={15} aria-hidden="true" /></Link>
                </article>)}</div></>}
              {nextOffset != null && !current?.error && <button className="secondary-button" type="button" disabled={!current}
                onClick={() => { setOffset(nextOffset); setAttempt((value) => value + 1); }}>Load more artists</button>}
        </>}
    </div>
  </>;
}
