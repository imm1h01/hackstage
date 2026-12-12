"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowLeftIcon, ArrowRightIcon, ArrowUpRightIcon, CaretDownIcon, CheckIcon, FloppyDiskIcon, SparkleIcon,
} from "@phosphor-icons/react";
import { CHANNELS } from "@/features/ai-studio/contracts";
import { handoffKey, makeHandoff } from "@/lib/lab-transfer";
import { SelectedArtist } from "./artist-selection";
import styles from "./ai-studio.module.css";

const sectionTitles = {
  identity: "Campaign identity", artist_analysis: "Artist analysis", audience: "Audience",
  creative_direction: "Creative direction", channel_strategy: "Channel strategy", budget: "Budget",
  execution: "Execution timeline", kpis: "KPIs", risks: "Risks and assumptions",
};
const primarySections = new Set(["creative_direction", "audience", "channel_strategy", "budget"]);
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
const steps = [
  { title: "Artist & objective", description: "Choose an artist and what you want the release to achieve." },
  { title: "Budget & timing", description: "Set your spending limit and campaign length." },
  { title: "Channels", description: "Select the channels you can use for this campaign." },
  { title: "Review", description: "Check the brief before generating your strategy." },
];
const reviewStep = steps.length - 1;
const sourceNames = { label: "Label catalog", real: "Wikipedia pageviews", discover: "Synthetic Discover" };

function stepError(step, form, artist) {
  if (step === 0) {
    if (!artist) return "Choose an artist to continue.";
    if (!form.objective.trim()) return "Enter a campaign objective.";
  }
  if (step === 1) {
    const budget = Number(form.budget);
    if (!form.budget || !Number.isInteger(budget) || budget < 0 || budget > 100000) {
      return "Enter a whole-euro budget from €0 to €100,000.";
    }
    const duration = Number(form.duration);
    if (!Number.isInteger(duration) || duration < 1 || duration > 365) {
      return "Enter a duration between 1 and 365 days.";
    }
  }
  if (step === 2 && !form.channels.length) return "Select at least one channel.";
  return "";
}

function BriefReview({ form, artist, selectedConcept }) {
  const entries = [
    ["Artist", artist?.name ?? "—"], ["Release type", form.releaseType],
    ["Campaign objective", form.objective.trim()], ["Budget", money.format(Number(form.budget))],
    ["Duration", `${form.duration} ${form.duration === "1" ? "day" : "days"}`],
    ["Target market", form.market.trim() || "Not specified"], ["Target audience", form.audience.trim() || "Not specified"],
    ["Channels", form.channels.map(label).join(", ")],
    ...(selectedConcept ? [["Creative concept", selectedConcept.name]] : []),
  ];
  return <dl className={styles.review}>{entries.map(([key, value]) => (
    <div key={key}><dt>{key}</dt><dd>{value}</dd></div>
  ))}</dl>;
}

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

function ArtistAnalysis({ analysis, meta }) {
  if (!analysis) return <p className="lab-muted">No artist analysis is available for this draft.</p>;
  const { source, data_limitations: limitations, ...assessment } = analysis;
  return <div className={styles.analysis}>
    {source && <section>
      <h3>Artist evidence</h3>
      <p className="lab-muted">{source.synthetic ? "Synthetic source data" : "Catalog source data"}</p>
      <Details data={{
        genre: source.genre, country: source.country, breakout_score: source.breakout_score,
        observation_date: source.intelligence?.asOf, metrics: source.metrics,
      }} />
      <details className={styles.rawEvidence}>
        <summary>Full evidence and provenance</summary>
        <Details data={source} />
      </details>
    </section>}
    <section>
      <h3>{meta.generation_mode === "ai" ? "AI interpretation" : "Template interpretation"}</h3>
      <Details data={assessment} />
    </section>
    {limitations?.length > 0 && <section>
      <h3>Data limitations</h3>
      <Details data={limitations} />
    </section>}
  </div>;
}

export default function AIStudio({ artists, initialId, asOf, uid }) {
  const router = useRouter();
  const [form, setForm] = useState({ ...defaults, artistId: artists.some(({ id }) => id === initialId) ? initialId : "" });
  const [step, setStep] = useState(0);
  const [concepts, setConcepts] = useState(null);
  const [selectedConcept, setSelectedConcept] = useState(null);
  const [result, setResult] = useState(null);
  const [extras, setExtras] = useState({});
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [validation, setValidation] = useState("");
  const handling = useRef(false);
  const activeRequest = useRef(null);
  const stepHeading = useRef(null);
  const resultHeading = useRef(null);
  const moveFocus = useRef(false);
  const focusResult = useRef(false);
  useEffect(() => () => activeRequest.current?.abort(), []);
  useEffect(() => {
    if (moveFocus.current) {
      moveFocus.current = false;
      stepHeading.current?.focus();
    }
  }, [step]);
  useEffect(() => {
    if (focusResult.current) {
      focusResult.current = false;
      resultHeading.current?.focus();
    }
  }, [result]);
  const currentArtist = artists.find(({ id }) => id === form.artistId);
  const storeKey = `vybe:studio-draft:${uid}`;
  const evidence = result?.strategy?.artist_analysis?.source?.intelligence;
  const selection = evidence ?? (currentArtist && currentArtist.source !== "label" ? {
    artistId: currentArtist.id, name: currentArtist.name, dataMode: currentArtist.dataMode ?? "synthetic",
    providerIds: currentArtist.providerIds, capabilities: currentArtist.capabilities,
    asOf: currentArtist.id === initialId ? asOf : undefined,
  } : null);

  function change(name, value) {
    setValidation("");
    setForm((previous) => ({ ...previous, [name]: value }));
    setConcepts(null);
    setSelectedConcept(null);
    if (name === "artistId") {
      setResult(null);
      setExtras({});
    }
  }

  function goToStep(next) {
    if (next !== step) moveFocus.current = true;
    setValidation("");
    setStep(next);
  }

  function draft() {
    for (let index = 0; index < reviewStep; index++) {
      const message = stepError(index, form, currentArtist);
      if (message) throw new Error(message);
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

  function submit(event) {
    event.preventDefault();
    const message = stepError(step, form, currentArtist);
    if (message) {
      setValidation(message);
      return;
    }
    if (step < reviewStep) {
      goToStep(step + 1);
      return;
    }
    void run("campaign", draft, ({ data, meta }, brief) => {
      focusResult.current = true;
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
    setNotice("");
    setError("");
    try {
      localStorage.setItem(storeKey, JSON.stringify({ form, step, selectedConcept, result }));
      setNotice("Draft saved in this browser.");
    } catch { setError("Local draft storage is unavailable."); }
  }

  function restore() {
    setNotice("");
    setError("");
    try {
      const saved = JSON.parse(localStorage.getItem(storeKey));
      const savedArtist = artists.find(({ id }) => id === saved?.form?.artistId);
      if (!saved?.form || (saved.form.artistId && !savedArtist)) throw new Error();
      const savedStep = Number.isInteger(saved.step) && saved.step >= 0 && saved.step <= reviewStep
        ? saved.step : saved.result?.strategy?.identity ? reviewStep : 0;
      const firstInvalid = steps.findIndex((_, index) => stepError(index, saved.form, savedArtist));
      setForm(saved.form);
      goToStep(firstInvalid < 0 ? savedStep : Math.min(savedStep, firstInvalid));
      setResult(saved.result?.strategy?.identity ? saved.result : null);
      setConcepts(null);
      setSelectedConcept(saved.selectedConcept ?? null);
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

  return <div className={`studio-workbench ${styles.studio}`}>
    <SelectedArtist context={selection ?? null} />
    <form className={`panel ${styles.wizard}`} onSubmit={submit} aria-labelledby="campaign-brief-title" aria-busy={!!busy}>
      <header className={styles.wizardHeader}>
        <h2 id="campaign-brief-title">Campaign brief</h2>
        <div className={styles.draftActions}>
          <button type="button" className="secondary-button" onClick={save} disabled={!!busy}><FloppyDiskIcon size={17} aria-hidden="true" /> Save draft</button>
          <button type="button" className="text-link" onClick={restore} disabled={!!busy}>Restore draft</button>
        </div>
      </header>
      <ol className={styles.steps} aria-label="Campaign brief progress">{steps.map(({ title }, index) => (
        <li key={title} aria-current={index === step ? "step" : undefined} data-complete={index < step || undefined}>
          <span aria-hidden="true">{index < step ? <CheckIcon size={14} weight="bold" /> : index + 1}</span> {title}
        </li>
      ))}</ol>
      <progress className={styles.progress} max={steps.length} value={step + 1} aria-label="Campaign brief progress" />
      <div className={styles.stepHeader}>
        <div><h3 ref={stepHeading} tabIndex={-1}>{steps[step].title}</h3><p>{steps[step].description}</p></div>
        <span>Step {step + 1} of {steps.length}</span>
      </div>
      <fieldset className={styles.stepPane} disabled={!!busy} aria-label={steps[step].title}>
        {step === 0 && <>
          <div className={styles.fields}>
            <label>Artist<select required value={form.artistId} onChange={(event) => change("artistId", event.target.value)}>
              <option value="">Select an artist</option>
              {artists.map(({ id, name, genre, source }) => <option value={id} key={id}>{name}{genre && ` · ${genre}`} ({sourceNames[source] ?? "Discover"})</option>)}
            </select></label>
            <label>Release type<select value={form.releaseType} onChange={(event) => change("releaseType", event.target.value)}>
              {["Single", "EP", "Album", "Catalog campaign"].map((item) => <option key={item}>{item}</option>)}
            </select></label>
            <label className={styles.wide}>Campaign objective<textarea required maxLength={460} rows={2} value={form.objective}
              placeholder="e.g. Build momentum for a debut single" onChange={(event) => change("objective", event.target.value)} /></label>
            <label><span>Target market <small>Optional</small></span><input maxLength={120} value={form.market} placeholder="e.g. Romania or Central Europe"
              onChange={(event) => change("market", event.target.value)} /></label>
            <label><span>Target audience <small>Optional</small></span><input maxLength={300} value={form.audience} placeholder="e.g. Indie pop listeners and live music fans"
              onChange={(event) => change("audience", event.target.value)} /></label>
          </div>
          {currentArtist && <p className="tool-note">{currentArtist.name} · Breakout {currentArtist.breakout_score ?? "N/A"} · {currentArtist.synthetic ? "Synthetic source data" : sourceNames[currentArtist.source] ?? "Catalog source data"}</p>}
        </>}
        {step === 1 && <div className={styles.fields}>
          <label>Budget (€)<input required type="number" min="0" max="100000" step="1" value={form.budget} onChange={(event) => change("budget", event.target.value)} /></label>
          <label>Duration (days)<input required type="number" min="1" max="365" step="1" value={form.duration} onChange={(event) => change("duration", event.target.value)} /></label>
        </div>}
        {step === 2 && <fieldset className={styles.channels}><legend>Available channels</legend>
          {Object.entries(CHANNELS).map(([id, { label: name }]) => <label key={id}>
            <input type="checkbox" checked={form.channels.includes(id)} onChange={(event) => change("channels", event.target.checked ? [...form.channels, id] : form.channels.filter((channel) => channel !== id))} />
            {name}
          </label>)}
        </fieldset>}
        {step === reviewStep && <>
          <BriefReview form={form} artist={currentArtist} selectedConcept={selectedConcept} />
          {concepts && <section className={styles.conceptPanel}>
            <h3>Creative concepts</h3><p className="lab-muted">{displayMode(concepts.meta)} · Select a concept to include it in your strategy.</p>
            <div className={styles.concepts}>{concepts.items.map((item) => <button type="button" className={styles.concept} key={item.name} aria-pressed={selectedConcept?.name === item.name}
              onClick={() => setSelectedConcept((current) => current?.name === item.name ? null : item)}>
              <strong>{item.name}</strong><span>{item.tagline}</span><p>{item.concept}</p>
            </button>)}</div>
          </section>}
        </>}
        {validation && <p className="tool-note lab-error" role="alert">{validation}</p>}
        <div className={styles.navigation}>
          {step > 0 && <button type="button" className="secondary-button" onClick={() => goToStep(step - 1)}><ArrowLeftIcon size={17} aria-hidden="true" /> Back</button>}
          {step === reviewStep && <button type="button" className="secondary-button" onClick={() => run("concepts", draft, ({ data, meta }) => setConcepts({ items: data.concepts, meta }))}>Preview concepts</button>}
          <button type="submit" className="primary-button">{step < reviewStep ? <>Continue <ArrowRightIcon size={17} aria-hidden="true" /></>
            : <><SparkleIcon size={17} aria-hidden="true" /> Generate strategy</>}</button>
        </div>
      </fieldset>
    </form>
    {busy && <p className="tool-note loading-inline" role="status"><i aria-hidden="true" />Preparing {extraActions[busy]?.toLowerCase() ?? (busy === "campaign" ? "campaign strategy" : busy === "regenerate" ? "updated section" : busy)}…</p>}
    {notice && <p className="tool-note" role="status">{notice}</p>}
    {error && <p className="tool-note lab-error" role="alert">{error}</p>}
    {result && <section className="studio-result" aria-labelledby="strategy-title">
      <header className={`panel ${styles.resultHeader}`}><p className="eyebrow">STRATEGY SUMMARY · {displayMode(result.meta)}</p>
        <h2 id="strategy-title" ref={resultHeading} tabIndex={-1}>{result.strategy.identity.name}</h2><p>{result.strategy.identity.tagline}</p>
        {result.meta.disclosure && <p className="tool-note">{result.meta.disclosure}</p>}
        <div className="lab-draft-actions">
          {result.brief.artist_ref.source === "real" ? <span className="tool-note">Simulator transfer is available for synthetic artist plans.</span>
            : <button type="button" className="primary-button" onClick={transfer} disabled={!!busy}>Review in Label Simulator <ArrowUpRightIcon size={16} /></button>}
          {Object.entries(extraActions).map(([action, name]) => <button className="secondary-button" type="button" key={action} disabled={!!busy} onClick={() => buildExtra(action)}>{name}</button>)}
        </div>
      </header>
      <div className={styles.resultsGrid}>
        {Object.entries(sectionTitles).map(([section, title]) => <details className={`panel studio-section ${styles.section}`} data-section={section} key={section} open={primarySections.has(section) || undefined}>
          <summary>{title}<CaretDownIcon size={17} weight="bold" aria-hidden="true" /></summary>
          <div className="studio-section-content">
            {section === "budget" ? <Budget budget={result.strategy.budget} /> : section === "artist_analysis"
              ? <ArtistAnalysis analysis={result.strategy.artist_analysis} meta={result.revisions[section] ?? result.meta} /> : <Details data={result.strategy[section]} />}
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
