"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowUpRightIcon, CaretDownIcon, FloppyDiskIcon, SparkleIcon } from "@phosphor-icons/react";
import { CHANNELS } from "@/features/ai-studio/contracts";
import { handoffKey, makeHandoff } from "@/lib/lab-transfer";
import { SelectedArtist } from "./artist-selection";

const sectionTitles = {
  identity: "Campaign identity", artist_analysis: "Artist analysis", audience: "Audience",
  creative_direction: "Creative direction", channel_strategy: "Channel strategy", budget: "Budget",
  execution: "Execution timeline", kpis: "KPIs", risks: "Risks and assumptions",
};
const extraActions = {
  content: "Content ideas", calendar: "Release calendar", trends: "Trend intelligence", evaluate: "Campaign evaluation",
};
const defaults = {
  objective: "Launch a new single", budget: "6000", duration: "28", releaseType: "Single",
  market: "", audience: "", channels: ["organic_social", "short_form_content", "playlist_promotion", "live_activations"],
};
const label = (name) => CHANNELS[name]?.label ?? name.replaceAll("_", " ");
const money = new Intl.NumberFormat("en-IE", { style: "currency", currency: "EUR", maximumFractionDigits: 2 });
const displayMode = (meta) => meta.generation_mode === "ai" ? "AI provider" : "Template fallback";

function Details({ data }) {
  if (typeof data === "number" || typeof data === "string") return <p>{data}</p>;
  if (typeof data === "boolean") return <p>{data ? "Yes" : "No"}</p>;
  if (Array.isArray(data)) {
    if (!data.length) return <p className="lab-muted">No items supplied.</p>;
    return <ul className="studio-items">{data.map((item, index) => <li key={index}><Details data={item} /></li>)}</ul>;
  }
  if (!data || typeof data !== "object") return null;
  return <dl className="studio-details">{Object.entries(data).filter(([, value]) => value != null && value !== "").map(([key, value]) => (
    <div key={key}><dt>{label(key)}</dt><dd><Details data={key === "channel" && typeof value === "string" ? label(value) : value} /></dd></div>
  ))}</dl>;
}

function Budget({ budget }) {
  return <div className="studio-budget">
    {budget.allocations.map(({ channel, percentage, amount }) => <div key={channel}>
      <strong>{label(channel)}</strong><progress max="100" value={percentage} aria-label={label(channel)} />
      <span>{percentage}% · {money.format(amount)}</span>
    </div>)}
    <p>{budget.rationale}</p><p className="lab-muted">{budget.trade_offs}</p>
    <strong>Total · 100% · {money.format(budget.total)}</strong>
  </div>;
}

export default function AIStudio({ artists, initialId, asOf, uid }) {
  const router = useRouter();
  const [form, setForm] = useState({ ...defaults, artistId: artists.some(({ id }) => id === initialId) ? initialId : "" });
  const [concepts, setConcepts] = useState(null);
  const [selectedConcept, setSelectedConcept] = useState(null);
  const [result, setResult] = useState(null);
  const [extras, setExtras] = useState({});
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const handling = useRef(false);
  const activeRequest = useRef(null);
  useEffect(() => () => activeRequest.current?.abort(), []);
  const currentArtist = artists.find(({ id }) => id === form.artistId);
  const storeKey = `vybe:studio-draft:${uid}`;
  const evidence = result?.strategy?.artist_analysis?.source?.intelligence;
  const selection = evidence ?? (currentArtist && currentArtist.source !== "label" ? {
    artistId: currentArtist.id, name: currentArtist.name, dataMode: currentArtist.dataMode ?? "synthetic",
    providerIds: currentArtist.providerIds, capabilities: currentArtist.capabilities,
    asOf: currentArtist.id === initialId ? asOf : undefined,
  } : null);

  function change(name, value) {
    setForm((previous) => ({ ...previous, [name]: value }));
    setConcepts(null);
    setSelectedConcept(null);
    if (name === "artistId") {
      setResult(null);
      setExtras({});
    }
  }

  function draft() {
    if (!currentArtist || !form.objective.trim() || !form.channels.length) throw new Error("Choose an artist, enter an objective and select at least one channel.");
    if (!form.budget || !Number.isInteger(Number(form.budget)) || Number(form.budget) < 0 || Number(form.budget) > 100000) {
      throw new Error("Enter a whole-euro budget from €0 to €100,000.");
    }
    if (!Number.isInteger(Number(form.duration)) || Number(form.duration) < 1 || Number(form.duration) > 365) {
      throw new Error("Enter a duration between 1 and 365 days.");
    }
    return {
      artist_ref: { id: currentArtist.id, source: currentArtist.source, asOf: currentArtist.id === initialId ? asOf : undefined },
      campaign: {
        objective: `${form.releaseType}: ${form.objective.trim()}`, budget: Number(form.budget), currency: "EUR",
        duration_days: Number(form.duration), target_market: form.market.trim() || undefined,
        target_audience: form.audience.trim() || undefined,
      },
      constraints: { available_channels: form.channels },
      selected_concept: selectedConcept ?? undefined,
    };
  }

  async function run(action, body, accept) {
    if (handling.current) return;
    handling.current = true;
    const controller = new AbortController();
    activeRequest.current = controller;
    setBusy(action);
    setNotice("");
    setError("");
    try {
      const request = typeof body === "function" ? body() : body;
      const response = await fetch(`/api/ai-studio/${action}`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(request), signal: controller.signal,
      });
      const payload = await response.json();
      if (!response.ok || !payload.success) throw new Error(payload.error?.message ?? "Could not generate this section.");
      if (!controller.signal.aborted) accept(payload, request);
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure.message);
    } finally {
      handling.current = false;
      setBusy("");
    }
  }

  function generate(event) {
    event.preventDefault();
    void run("campaign", draft, ({ data, meta }, brief) => {
      setResult({ strategy: data, meta, brief, revisions: {} });
      setExtras({});
    });
  }

  function regenerate(section) {
    void run("regenerate", { ...result.brief, strategy: result.strategy, section }, ({ data, meta }) => {
      setResult((current) => ({ ...current, strategy: { ...current.strategy, [section]: data }, revisions: { ...current.revisions, [section]: meta } }));
      setExtras((current) => { const updated = { ...current }; delete updated.evaluate; delete updated.calendar; return updated; });
      setNotice(`${sectionTitles[section]} refreshed. The other sections were kept.`);
    });
  }

  function buildExtra(action) {
    void run(action, { ...result.brief, strategy: result.strategy }, (payload) => {
      setExtras((current) => ({ ...current, [action]: payload }));
    });
  }

  function save() {
    try {
      localStorage.setItem(storeKey, JSON.stringify({ form, result }));
      setNotice("Draft saved in this browser.");
    } catch { setError("Local draft storage is unavailable."); }
  }

  function restore() {
    try {
      const saved = JSON.parse(localStorage.getItem(storeKey));
      if (!saved?.form || !artists.some(({ id }) => id === saved.form.artistId)) throw new Error();
      setForm(saved.form);
      setResult(saved.result?.strategy?.identity ? saved.result : null);
      setConcepts(null);
      setSelectedConcept(null);
      setExtras({});
      setNotice("Draft restored.");
    } catch { setError("No compatible draft is saved for this account and browser."); }
  }

  function transfer() {
    try {
      const handoff = makeHandoff(result.strategy, result.brief);
      sessionStorage.setItem(handoffKey(uid), JSON.stringify(handoff));
      const params = new URLSearchParams({ artist: handoff.artist_ref.id, from: "studio" });
      if (handoff.artist_ref.asOf) params.set("asOf", handoff.artist_ref.asOf);
      router.push(`/label?${params}`);
    } catch (failure) { setError(failure.message); }
  }

  return <div className="studio-workbench">
    {currentArtist && <SelectedArtist context={selection} />}
    <form className="panel studio-brief" onSubmit={generate}>
      <h2>Campaign brief</h2>
      <fieldset disabled={!!busy}>
        <div className="studio-fields">
          <label>Artist<select required value={form.artistId} onChange={(event) => change("artistId", event.target.value)}>
            <option value="">Select an artist</option>{artists.map(({ id, name, genre, source }) => <option value={id} key={id}>{name}{genre && ` · ${genre}`} ({source === "label" ? "Label catalog" : source === "real" ? "Wikipedia pageviews" : "Synthetic Discover"})</option>)}
          </select></label>
          <label>Release type<select value={form.releaseType} onChange={(event) => change("releaseType", event.target.value)}>{["Single", "EP", "Album", "Catalog campaign"].map((item) => <option key={item}>{item}</option>)}</select></label>
          <label>Campaign objective<input required maxLength={460} value={form.objective} onChange={(event) => change("objective", event.target.value)} /></label>
          <label>Marketing budget (€)<input required type="number" min="0" max="100000" step="1" value={form.budget} onChange={(event) => change("budget", event.target.value)} /></label>
          <label>Duration (days)<input required type="number" min="1" max="365" value={form.duration} onChange={(event) => change("duration", event.target.value)} /></label>
          <label>Target market<input maxLength={120} value={form.market} placeholder="Optional" onChange={(event) => change("market", event.target.value)} /></label>
          <label className="studio-wide">Target audience<input maxLength={300} value={form.audience} placeholder="Listening habits, communities, interests" onChange={(event) => change("audience", event.target.value)} /></label>
        </div>
        {currentArtist && <p className="tool-note">{currentArtist.name} · Breakout {currentArtist.breakout_score ?? "N/A"} · {currentArtist.synthetic ? "Simulated source data" : "Catalog source data"}</p>}
        <fieldset className="studio-channels"><legend>Available channels</legend>
          {Object.entries(CHANNELS).map(([id, { label: name }]) => <label key={id}>
            <input type="checkbox" checked={form.channels.includes(id)} onChange={(event) => change("channels", event.target.checked ? [...form.channels, id] : form.channels.filter((channel) => channel !== id))} />{name}
          </label>)}
        </fieldset>
        <div className="lab-draft-actions">
          <button type="submit" className="primary-button"><SparkleIcon size={17} /> Generate strategy</button>
          <button type="button" className="secondary-button" onClick={() => run("concepts", draft, ({ data, meta }) => setConcepts({ items: data.concepts, meta }))}>Preview concepts</button>
          <button type="button" className="secondary-button" onClick={save}><FloppyDiskIcon size={17} /> Save draft</button>
          <button type="button" className="text-link" onClick={restore}>Restore draft</button>
        </div>
      </fieldset>
    </form>
    {busy && <p className="tool-note" role="status">Preparing {extraActions[busy]?.toLowerCase() ?? busy}…</p>}
    {notice && <p className="tool-note" role="status">{notice}</p>}
    {error && <p className="tool-note lab-error" role="alert">{error}</p>}
    {concepts && <section className="panel"><h2>Creative concepts</h2><p className="lab-muted">{displayMode(concepts.meta)}</p>
      <div className="lab-grid">{concepts.items.map((item) => <button type="button" className="studio-concept" key={item.name} aria-pressed={selectedConcept?.name === item.name}
        disabled={!!busy} onClick={() => setSelectedConcept(item)}><strong>{item.name}</strong><span>{item.tagline}</span><p>{item.concept}</p></button>)}</div>
    </section>}
    {result && <section className="studio-result">
      <header className="panel"><p className="eyebrow">{displayMode(result.meta)} · STRATEGIC RECOMMENDATIONS</p>
        <h2>{result.strategy.identity.name}</h2><p>{result.strategy.identity.tagline}</p>
        {result.meta.disclosure && <p className="tool-note">{result.meta.disclosure}</p>}
        <div className="lab-draft-actions">
          {result.brief.artist_ref.source === "real" ? <span className="tool-note">Simulator transfer is available for synthetic artist plans.</span>
            : <button type="button" className="primary-button" onClick={transfer} disabled={!!busy}>Review in Label Simulator <ArrowUpRightIcon size={16} /></button>}
          {Object.entries(extraActions).map(([action, name]) => <button className="secondary-button" type="button" key={action} disabled={!!busy} onClick={() => buildExtra(action)}>{name}</button>)}
        </div>
      </header>
      <div className="studio-sections">
        {Object.entries(sectionTitles).map(([section, title]) => <details className="panel studio-section" key={section} open={section === "budget" || undefined}>
          <summary>{title}<CaretDownIcon size={17} weight="bold" aria-hidden="true" /></summary>
          <div className="studio-section-content">
            {section === "budget" ? <Budget budget={result.strategy.budget} /> : <Details data={result.strategy[section]} />}
            {result.revisions[section] && <p className="lab-muted">Revision · {displayMode(result.revisions[section])}</p>}
            <button className="secondary-button" type="button" disabled={!!busy} onClick={() => regenerate(section)}>Regenerate {title.toLowerCase()}</button>
          </div>
        </details>)}
      </div>
      {Object.entries(extras).map(([action, payload]) => <section key={action} className="panel"><h2>{extraActions[action]}</h2>
        <p className="lab-muted">{displayMode(payload.meta)} {payload.meta.disclosure ?? ""}</p><Details data={payload.data} />
      </section>)}
    </section>}
  </div>;
}
