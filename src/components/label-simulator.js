"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import {
  ArrowLeftIcon, ArrowRightIcon, ArrowUpRightIcon, CalendarDotsIcon, CaretDownIcon, ChartLineUpIcon, FastForwardIcon, FlagCheckeredIcon,
  GlobeHemisphereWestIcon, MicrophoneStageIcon, MusicNotesIcon, PlusIcon, SpeakerHighIcon,
  SparkleIcon, StackIcon, UsersThreeIcon, WalletIcon, WaveformIcon,
} from "@phosphor-icons/react";
import styles from "./label-simulator.module.css";
import { handoffKey, readHandoff } from "@/lib/lab-transfer";

const money = new Intl.NumberFormat("en-IE", { style: "currency", currency: "EUR", minimumFractionDigits: 0, maximumFractionDigits: 2 });
const quantity = new Intl.NumberFormat("en-IE");
const compact = new Intl.NumberFormat("en-IE", { notation: "compact", maximumFractionDigits: 1 });
const euro = (value) => money.format(value);
const signedEuro = (value) => `${value > 0 ? "+" : ""}${euro(value)}`;
const percent = (value) => `${quantity.format(value)}%`;
const channels = [
  ["social_media", "Social media", GlobeHemisphereWestIcon], ["playlist_promotion", "Playlists", MusicNotesIcon],
  ["influencer_marketing", "Creators", SpeakerHighIcon], ["live_events", "Live events", MicrophoneStageIcon],
];
const startA = { social_media: 1800, playlist_promotion: 1200, influencer_marketing: 1000, live_events: 2000, weeks: 12 };
const startB = { social_media: 0, playlist_promotion: 0, influencer_marketing: 0, live_events: 6000, weeks: 12 };
const sum = (plan) => channels.reduce((total, [key]) => total + Number(plan[key]), 0);
const campaignSteps = ["Artist & timing", "Channel budgets", "Review"];

async function request(operation, signal, preferredArtist, asOf) {
  const query = new URLSearchParams();
  if (preferredArtist) query.set("artist", preferredArtist);
  if (asOf) query.set("asOf", asOf);
  const response = await fetch(`/api/simulator${query.size ? "?" + query : ""}`, {
    cache: "no-store",
    method: operation ? "POST" : "GET",
    headers: operation ? { "Content-Type": "application/json" } : undefined,
    body: operation ? JSON.stringify(operation) : undefined,
    signal,
  });
  const result = await response.json();
  if (!response.ok) throw Object.assign(new Error(result.error ?? "The simulator could not complete the request."), { status: response.status });
  return result;
}

function useSimulator(preferredArtist, asOf) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");
  const operation = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    request(null, controller.signal, preferredArtist, asOf).then((result) => {
      if (!controller.signal.aborted) { setData(result); setError(""); }
    }).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message);
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => controller.abort();
  }, [attempt, preferredArtist, asOf]);

  function reload() {
    setLoading(true);
    setError("");
    setAttempt((value) => value + 1);
  }

  async function act(action, payload) {
    if (operation.current) return null;
    operation.current = true;
    setBusy(action);
    setError("");
    setNotice("");
    try {
      const result = await request({ action, payload });
      if (result.label) setData((current) => ({ ...current, label: result.label }));
      if (result.message) {
        const detail = result.played_week
          ? `Week ${result.played_week} played · ${euro(result.revenue_earned)} earned${result.completed_season ? " · Season completed" : ""}`
          : result.message;
        setNotice(detail);
      }
      return result;
    } catch (failure) {
      if (failure.status === 409) {
        try { setData(await request(null, undefined, preferredArtist, asOf)); } catch {}
      }
      setError(failure.message);
      return null;
    } finally {
      operation.current = false;
      setBusy("");
    }
  }

  return { data, loading, error, busy, notice, reload, act };
}

function SimulatorStatus({ error, loading, reload }) {
  if (loading) return <div className={styles.state}><p className="loading-inline" role="status"><i aria-hidden="true" />Loading the simulator…</p></div>;
  return <div className={styles.state} role="alert">
    <WaveformIcon size={28} weight="duotone" /><p>{error || "No simulator data is available."}</p>
    <button className="secondary-button" type="button" onClick={reload}>Try again</button>
  </div>;
}

function Hero({ label, busy, onAdvance, onPlan }) {
  return <header className={styles.hero}>
    <div className={styles.record} aria-hidden="true"><div><WaveformIcon size={40} weight="duotone" /></div></div>
    <div className={styles.heroCopy}>
      <h1>Label Simulator</h1>
      <p>{label ? label.name : "Sign artists and plan releases with virtual funds."}</p>
      {label && <div className={styles.heroActions}>
        <button className="primary-button" type="button" disabled={!!busy} onClick={onAdvance}>
          <FastForwardIcon size={18} weight="fill" /> {busy === "advance" ? "Playing week…" : `Play week ${label.game_week}`}
        </button>
        {label.signed_artists.length > 0 && <button className="secondary-button" type="button" disabled={!!busy} onClick={onPlan}>
          <PlusIcon size={17} aria-hidden="true" /> Plan campaign
        </button>}
        <span><CalendarDotsIcon size={16} weight="duotone" /> Season {label.season.number}</span>
      </div>}
    </div>
  </header>;
}

function MetricRow({ label }) {
  const funds = label.available_budget + label.total_expenses;
  const spent = funds ? Math.round((label.total_expenses / funds) * 100) : 0;
  const entries = [
    ["Signed artists", quantity.format(label.signed_artists.length), UsersThreeIcon, "blue"],
    ["Label reputation", `${label.reputation}/100`, SparkleIcon, "green"],
    ["Active campaigns", quantity.format(label.active_campaigns.length), WaveformIcon, "blue"],
    ["Label profit", signedEuro(label.total_profit), ChartLineUpIcon, "green"],
  ];
  return <section className={styles.metrics} aria-label="Label overview">
    <article className={styles.budgetMetric}>
      <h2>Remaining budget <WalletIcon size={22} weight="duotone" aria-hidden="true" /></h2>
      <strong>{euro(label.available_budget)}</strong>
      <div className={styles.budgetTrack}>
        <progress aria-label="Share of total available funds spent" value={label.total_expenses} max={Math.max(funds, 1)} />
        <p><b>{spent}% spent</b><span>{euro(label.total_expenses)} of {euro(funds)}</span></p>
        <small>Starting budget {euro(label.initial_budget)} · Revenue {euro(label.total_revenue)}</small>
      </div>
    </article>
    <div className={styles.metricGrid}>{entries.map(([title, value, Icon, tone]) => (
      <article key={title} data-tone={tone}><h2>{title}<Icon size={20} weight="duotone" aria-hidden="true" /></h2><strong>{value}</strong></article>
    ))}</div>
  </section>;
}

function SeasonObjectives({ season }) {
  const goals = {
    artist_growth: ["Artist growth", (value) => percent(value)],
    reputation: ["Reputation", (value) => quantity.format(value)],
    cash_reserve: ["Cash reserve", euro],
  };
  return <aside className={styles.panel}>
    <header className={styles.panelHead}><div><p className={styles.kicker}>SEASON {season.number}</p><h2>Season goals</h2></div><FlagCheckeredIcon size={25} weight="duotone" /></header>
    <p className={styles.muted}>Weeks {season.start_week}–{season.end_week} · {season.goals_met}/{season.goals.length} met</p>
    <ul className={styles.goals}>{season.goals.map(({ key, actual, target, met }) => {
      const [name, format] = goals[key];
      return <li key={key}>
        <div><strong>{name}</strong><span>{format(actual)} / {format(target)}</span></div>
        <progress aria-label={name} value={Math.max(0, Math.min(actual, target))} max={target} data-met={met} />
      </li>;
    })}</ul>
    <Link href="/recruitment" className="text-link">Open Recruitment <ArrowUpRightIcon size={14} /></Link>
  </aside>;
}

function ArtistMarket({ artists, label, busy, signArtist, planArtist, preferredArtist }) {
  const ordered = [...artists].sort((a, b) => Number(b.id === preferredArtist) - Number(a.id === preferredArtist));
  return <section className={styles.panel}>
    <header className={styles.panelHead}><div><p className={styles.kicker}>A&R</p><h2>Artist market</h2></div><UsersThreeIcon size={24} weight="duotone" /></header>
    {!artists.length && <p className={styles.muted}>The artist catalog is empty.</p>}
    <div className={styles.artistGrid}>{ordered.map((artist, index) => {
      const signed = label.signed_artists.some(({ id }) => id === artist.id);
      const affordable = artist.signing_cost <= label.available_budget;
      return <article className={styles.artist} key={artist.id}>
        <div className={styles.artistCover} style={{ "--cover-hue": [261, 319, 81, 234, 40, 167][index % 6] }}>
          <span aria-hidden="true">{Array.from(artist.name)[0]}</span><span className={styles.score}>Breakout <strong>{artist.breakout_score}</strong></span>
        </div>
        <div className={styles.artistBody}>
          <h3>{artist.name}</h3><p className={styles.muted}>{artist.genre} · {artist.country}</p>
          <span className={styles.listeners}><UsersThreeIcon size={16} weight="duotone" /> {compact.format(artist.monthly_listeners)}
            {artist.source === "discover" ? " starting virtual listeners" : " monthly listeners"}</span>
          {artist.listenerDate && <p className={styles.muted}>Scenario seed from {artist.listenerDate}</p>}
          <details className={styles.artistMetrics}><summary>Scouting metrics</summary><dl>{Object.entries(artist.metrics).map(([metric, value]) => (
            <div key={metric}><dt>{metric.replaceAll("_", " ")}</dt><dd>{value}/100</dd></div>
          ))}</dl></details>
          {signed ? <button className="secondary-button" type="button" disabled={!!busy} onClick={() => planArtist(artist.id)}>Plan campaign <ArrowUpRightIcon size={15} /></button>
            : <button className="primary-button" type="button" disabled={!!busy || !affordable}
              aria-label={`Sign ${artist.name} for ${euro(artist.signing_cost)}`} onClick={() => signArtist(artist.id, artist.source, artist.asOf)}>
              <PlusIcon size={16} /> {affordable ? `Sign · ${euro(artist.signing_cost)}` : "Insufficient budget"}
            </button>}
        </div>
      </article>;
    })}</div>
  </section>;
}

function validChannel(value) {
  const amount = Number(value);
  return Number.isInteger(amount) && amount >= 0 && amount <= 100000;
}

function planIssues(plan, available) {
  const weeks = Number(plan.weeks);
  const timing = Number.isInteger(weeks) && weeks >= 1 && weeks <= 12 ? "" : "Enter a duration from 1 to 12 weeks.";
  if (channels.some(([id]) => !validChannel(plan[id]))) {
    return { timing, budget: "Enter a whole euro amount from €0 to €100,000 per channel." };
  }
  const total = sum(plan);
  const budget = total <= 0 ? "Allocate funds to at least one channel."
    : total > available ? `Over budget by ${euro(total - available)}.` : "";
  return { timing, budget };
}

function CampaignPlan({ id, title, stage, plan, issues, onChange, onSchedule, disabled, busy }) {
  const invalidTotal = sum(plan) > 0 && !!issues.budget;
  const timingId = `label-plan-${id}-timing`;
  const budgetId = `label-plan-${id}-budget`;
  return <fieldset className={styles.plan} disabled={!!busy} data-invalid={stage > 0 && invalidTotal || undefined}>
    <legend>{title}</legend>
    {stage === 0 && <>
      <label>Objective <input aria-label={`${title} objective`} value={plan.objective ?? ""} maxLength={6000}
        placeholder="e.g. Grow the audience" onChange={(event) => onChange("objective", event.target.value)} /></label>
      <label>Duration (weeks) <input aria-label={`${title} duration in weeks`} type="number" value={plan.weeks} min="1" max="12" step="1"
        aria-invalid={!!issues.timing} aria-describedby={issues.timing ? timingId : undefined}
        onChange={(event) => onChange("weeks", event.target.value)} /></label>
      {issues.timing && <p className={styles.fieldError} id={timingId} role="status">{issues.timing}</p>}
    </>}
    {stage === 1 && <>
      {channels.map(([key, label, Icon]) => {
        const invalid = !validChannel(plan[key]) || invalidTotal;
        return <label className={styles.channelField} key={key}><span><Icon size={17} weight="duotone" aria-hidden="true" />{label}</span>
          <span className={styles.budgetInput}><small aria-hidden="true">€</small>
            <input type="number" aria-label={`${title} ${label} in euros`} inputMode="numeric" min="0" max="100000" step="1"
              aria-invalid={invalid} aria-describedby={invalid ? budgetId : undefined}
              value={plan[key]} onChange={(event) => onChange(key, event.target.value)} />
          </span>
        </label>;
      })}
      <p className={styles.planTotal}><span>Total budget</span><strong>{euro(sum(plan))}</strong></p>
      {issues.budget && <p className={styles.fieldError} id={budgetId} role="status">{issues.budget}</p>}
    </>}
    {stage === 2 && <>
      <p className={styles.planTotal}><span>Campaign budget</span><strong>{euro(sum(plan))}</strong></p>
      <p className={styles.muted}>{plan.weeks || 0} weeks{plan.objective?.trim() && ` · ${plan.objective.trim()}`}</p>
      <dl className={styles.planBreakdown}>{channels.map(([key, label]) => <div key={key}><dt>{label}</dt><dd>{euro(Number(plan[key]))}</dd></div>)}</dl>
      {(issues.timing || issues.budget) && <p className={styles.fieldError}>{issues.timing || issues.budget}</p>}
      <button type="button" className="secondary-button" disabled={disabled} onClick={onSchedule}>Schedule {title.toLowerCase()}</button>
    </>}
  </fieldset>;
}

function Forecast({ report }) {
  return <section className={styles.forecast} aria-label="Campaign comparison">
    <h3>Campaign forecast</h3><p className={styles.muted}>{report.samples} matched simulations · {euro(report.investment)} per plan</p>
    <div className={styles.forecastGrid}>{[["Plan A", report.plan_a], ["Plan B", report.plan_b]].map(([name, plan]) => <article key={name}>
      <h4>{name}</h4>
      <strong>{signedEuro(plan.profit.median)}</strong><small>Median profit</small>
      <p>{signedEuro(plan.profit.low)} to {signedEuro(plan.profit.high)} · P10–P90</p>
      <p>Listener growth <b>{percent(plan.listener_growth_percent.median)}</b></p>
      <p>Profit chance <b>{percent(plan.profit_chance_percent)}</b></p>
    </article>)}</div>
  </section>;
}

function CampaignDesk({ label, artistId, setArtistId, busy, act, openMarket, imported, headingRef }) {
  const [stage, setStage] = useState(0);
  const [firstDefault, setFirstDefault] = useState(startA);
  const [firstImported, setFirstImported] = useState(imported ? { ...imported.plan, objective: imported.objective } : null);
  const [second, setSecond] = useState(startB);
  const [seed, setSeed] = useState("42");
  const [forecast, setForecast] = useState(null);
  const [confirmation, setConfirmation] = useState(null);
  const stepHeading = useRef(null);
  const focusStep = useRef(false);
  const artist = label.signed_artists.find(({ id }) => id === artistId) ?? label.signed_artists[0];
  const selectedId = artist?.id;
  const showImported = !!imported && imported.artist_ref.id === selectedId;
  const first = showImported ? firstImported : firstDefault;
  const setFirst = showImported ? setFirstImported : setFirstDefault;
  const locked = selectedId && label.active_campaigns.some((campaign) => campaign.artist_id === selectedId);
  const firstIssues = planIssues(first, label.available_budget);
  const secondIssues = planIssues(second, label.available_budget);
  const seedValid = seed === "" || Number.isSafeInteger(Number(seed));
  const disableA = !artist || !!locked || !!busy || !!(firstIssues.timing || firstIssues.budget) || !seedValid;
  const disableB = !artist || !!locked || !!busy || !!(secondIssues.timing || secondIssues.budget) || !seedValid;
  const canCompare = !disableA && !disableB && sum(first) === sum(second);
  const confirmPlan = confirmation?.artist === selectedId ? confirmation?.plan : null;
  const confirmedPlan = confirmPlan === "a" ? first : second;
  const confirmDisabled = confirmPlan === "a" ? disableA : disableB;
  const labelRevision = `${label.game_week}:${label.signed_artists.length}:${label.active_campaigns.length}:${label.total_expenses}:${label.reputation}:${label.available_budget}`;

  useEffect(() => {
    if (focusStep.current) {
      focusStep.current = false;
      stepHeading.current?.focus();
    }
  }, [stage]);

  function changeStage(next) {
    focusStep.current = true;
    setConfirmation(null);
    setStage(next);
  }

  function allocation(plan) {
    return { artist_id: selectedId, weeks: Number(plan.weeks), ...Object.fromEntries(channels.map(([id]) => [id, Number(plan[id])])) };
  }

  async function compare() {
    const report = await act("compare", { plan_a: allocation(first), plan_b: allocation(second), seed: seed === "" ? 42 : Number(seed) });
    if (report) setForecast({ report, revision: labelRevision });
  }

  async function schedule(plan) {
    const result = await act("schedule", { ...allocation(plan), seed: seed === "" ? null : Number(seed),
      objective: plan.objective?.trim() || null, concept: showImported && confirmPlan === "a" ? imported.concept : null });
    if (result) {
      setForecast(null);
      setConfirmation(null);
    }
  }

  function update(setPlan, id, value) {
    setPlan((previous) => ({ ...previous, [id]: value }));
    setForecast(null);
    setConfirmation(null);
  }

  return <div className={styles.stack}>
    <section className={styles.panel} aria-labelledby="label-campaign-heading">
      <header className={styles.panelHead}><h2 id="label-campaign-heading" ref={headingRef} tabIndex={-1}>Plan a campaign</h2><StackIcon size={24} weight="duotone" aria-hidden="true" /></header>
      {!artist ? <div className={styles.empty}><p>Sign an artist before planning a campaign.</p><button className="secondary-button" type="button" onClick={openMarket}>Open artist market</button></div>
      : <>
        <ol className={styles.steps} aria-label="Campaign setup progress">
          {campaignSteps.map((step, index) => <li key={step} aria-current={index === stage ? "step" : undefined} data-completed={index < stage}>
            <span>{index + 1}</span> {step}
          </li>)}
        </ol>
        <div className={styles.stepHeader}>
          <h3 ref={stepHeading} tabIndex={-1}>{campaignSteps[stage]}</h3>
          <p>Remaining budget <b>{euro(label.available_budget)}</b></p>
        </div>
        {stage === 0 ? <div className={styles.planSelect}>
          <label>Artist<select value={artist.id} disabled={!!busy} onChange={(event) => { setArtistId(event.target.value); setForecast(null); setConfirmation(null); }}>
            {label.signed_artists.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
          </select></label>
          <label>Simulation seed (optional)<input type="number" value={seed} step="1" disabled={!!busy}
            aria-invalid={!seedValid} aria-describedby={!seedValid ? "label-seed-error" : undefined}
            onChange={(event) => { setSeed(event.target.value); setForecast(null); setConfirmation(null); }} /></label>
          {!seedValid && <p className={styles.fieldError} id="label-seed-error" role="status">Enter a whole number or leave the seed blank.</p>}
        </div> : <p className={styles.muted}>Artist <strong>{artist.name}</strong></p>}
        {showImported && <div className="tool-note"><strong>AI Studio · {imported.title}</strong><p>{imported.objective}</p>
          <p>{imported.concept}</p><p>{imported.duration_days} campaign days → {imported.plan.weeks} simulator weeks. Review and edit Plan A before scheduling.</p></div>}
        <div className={styles.planGrid}>
          <CampaignPlan id="a" title="Plan A" stage={stage} plan={first} issues={firstIssues} onChange={(id, value) => update(setFirst, id, value)}
            onSchedule={() => setConfirmation({ plan: "a", artist: selectedId })} disabled={disableA} busy={busy} />
          <CampaignPlan id="b" title="Plan B" stage={stage} plan={second} issues={secondIssues} onChange={(id, value) => update(setSecond, id, value)}
            onSchedule={() => setConfirmation({ plan: "b", artist: selectedId })} disabled={disableB} busy={busy} />
        </div>
        {stage === 2 && confirmPlan && <section className="tool-note" aria-labelledby="label-confirm-campaign">
          <strong id="label-confirm-campaign">Confirm campaign for {artist.name}</strong>
          <p>Spend {euro(sum(confirmedPlan))} in virtual funds over {confirmedPlan.weeks} weeks. Your balance after scheduling will be {euro(label.available_budget - sum(confirmedPlan))}.</p>
          <div className="lab-draft-actions"><button type="button" className="secondary-button" disabled={!!busy} onClick={() => setConfirmation(null)}>Cancel</button>
            <button type="button" className="primary-button" disabled={confirmDisabled} onClick={() => schedule(confirmedPlan)}>Confirm schedule</button></div>
        </section>}
        <div className={styles.planActions}>
          {stage > 0 && <button type="button" className="secondary-button" disabled={!!busy} onClick={() => changeStage(stage - 1)}>
            <ArrowLeftIcon size={17} aria-hidden="true" /> Back
          </button>}
          {stage < 2 ? <button type="button" className="primary-button" disabled={!!busy || !seedValid
            || (stage === 0 && !!firstIssues.timing && !!secondIssues.timing)
            || (stage === 1 && !!(firstIssues.timing || firstIssues.budget) && !!(secondIssues.timing || secondIssues.budget))}
            onClick={() => changeStage(stage + 1)}>
            {stage === 0 ? "Set channel budgets" : "Review plans"} <ArrowRightIcon size={17} aria-hidden="true" />
          </button> : <>
            <button type="button" className="primary-button" disabled={!canCompare} onClick={compare}>
              <ChartLineUpIcon size={17} aria-hidden="true" />{busy === "compare" ? "Comparing…" : "Compare plans"}
            </button>
            <p className={styles.muted}>{locked ? "This artist already has an active campaign."
              : "Compare two valid plans with the same total budget."}</p>
          </>}
        </div>
        {stage === 2 && forecast?.revision === labelRevision && <Forecast report={forecast.report} />}
      </>}
    </section>
    <section className={styles.panel}>
      <header className={styles.panelHead}><h2>Active campaigns</h2><WaveformIcon size={22} weight="duotone" /></header>
      {!label.active_campaigns.length ? <p className={styles.muted}>No active campaigns.</p> : <ul className={styles.activeList}>
        {label.active_campaigns.map((campaign) => <li key={campaign.campaign_id}>
          <div><strong>{campaign.artist_name}</strong><span>{campaign.weeks_elapsed}/{campaign.duration} weeks · {euro(campaign.revenue_to_date)} earned</span></div>
          {campaign.allocation?.objective && <p>{campaign.allocation.objective}</p>}
          <progress aria-label={`${campaign.artist_name} campaign progress`} value={campaign.weeks_elapsed} max={campaign.duration} />
        </li>)}
      </ul>}
    </section>
  </div>;
}

function AudienceTrace({ campaign }) {
  const values = [campaign.initial_listeners, ...campaign.weekly_results.map(({ listeners }) => listeners)];
  const min = Math.min(...values);
  const range = Math.max(1, Math.max(...values) - min);
  const points = values.map((value, index) => `${index / Math.max(1, values.length - 1) * 280},${61 - (value - min) / range * 52}`).join(" ");
  return <figure className={styles.audience}>
    <svg viewBox="0 0 280 66" preserveAspectRatio="none" aria-hidden="true"><polyline points={points} fill="none" stroke="var(--sim-accent)" strokeWidth="2" vectorEffect="non-scaling-stroke" /></svg>
    <figcaption>{quantity.format(campaign.initial_listeners)} → {quantity.format(campaign.final_listeners)} listeners</figcaption>
  </figure>;
}

function Roster({ label, busy, openMarket, planArtist }) {
  const finances = new Map(label.artist_finances.map((row) => [row.artist_id, row]));
  return <section className={styles.panel}>
    <header className={styles.panelHead}><h2>Signed artists</h2><UsersThreeIcon size={23} weight="duotone" aria-hidden="true" /></header>
    {!label.signed_artists.length ? <div className={styles.empty}>
      <p>No artists signed yet.</p><button className="secondary-button" type="button" onClick={openMarket}>Open artist market</button>
    </div> : <ul className={styles.rosterList}>{label.signed_artists.map((artist) => {
      const row = finances.get(artist.id);
      return <li key={artist.id}>
        <div className={styles.rosterRow}>
          <span className={styles.rosterIcon} aria-hidden="true">{Array.from(artist.name)[0]}</span>
          <div><h3>{artist.name}</h3><p className={styles.muted}>{artist.genre} · {artist.country}</p></div>
          <button type="button" className="secondary-button" disabled={!!busy} onClick={() => planArtist(artist.id)}>
            Plan campaign <ArrowUpRightIcon size={15} aria-hidden="true" />
          </button>
        </div>
        {row && <details className={styles.result}><summary>Artist finances <CaretDownIcon size={15} aria-hidden="true" /></summary>
          <dl className={styles.financeGrid}>
            {[["Signing", euro(row.signing_cost)], ["Marketing", euro(row.marketing_investment)], ["Revenue", euro(row.total_revenue)],
              ["Profit", signedEuro(row.profit)], ["To recoup", euro(row.remaining_to_recoup)]].map(([title, value]) => (
              <div key={title}><dt>{title}</dt><dd>{value}</dd></div>
            ))}
          </dl>
        </details>}
      </li>;
    })}</ul>}
  </section>;
}

function CampaignHistory({ campaigns }) {
  return <section className={styles.panel}>
    <header className={styles.panelHead}><h2>Campaign history</h2><ChartLineUpIcon size={22} weight="duotone" aria-hidden="true" /></header>
    {!campaigns.length ? <p className={styles.muted}>Completed campaigns will appear here.</p>
      : [...campaigns].reverse().map((campaign) => <details className={styles.result} key={campaign.campaign_id}>
        <summary><span><strong>{campaign.artist_name}</strong><small>Campaign budget {euro(campaign.investment)}</small></span><CaretDownIcon size={16} aria-hidden="true" /></summary>
        <div className={styles.resultContent}>
          {campaign.allocation?.objective && <p><b>Objective</b> {campaign.allocation.objective}</p>}
          {campaign.allocation?.concept && <p><b>Concept</b> {campaign.allocation.concept}</p>}
          <dl className={styles.financeGrid}>
            {[["Net profit", signedEuro(campaign.profit)], ["Revenue", euro(campaign.total_revenue)],
              ["ROI", percent(campaign.roi)], ["Listener growth", percent(campaign.listener_growth_percent)]].map(([title, value]) => (
              <div key={title}><dt>{title}</dt><dd>{value}</dd></div>
            ))}
          </dl>
          <AudienceTrace campaign={campaign} />
        </div>
      </details>)}
  </section>;
}

function SeasonHistory({ label, busy, reset }) {
  const [confirm, setConfirm] = useState(false);
  return <div className={styles.stack}>
    <section className={styles.panel}>
      <header className={styles.panelHead}><h2>Season archive</h2><FlagCheckeredIcon size={22} weight="duotone" /></header>
      {!label.season_history.length ? <p className={styles.muted}>Finish a 12-week season to see its results.</p>
        : <ul className={styles.activeList}>{[...label.season_history].reverse().map((season) => <li key={season.number}><div><strong>Season {season.number}</strong><span>{season.goals_met}/{season.goals.length} goals met</span></div></li>)}</ul>}
    </section>
    <section className={styles.panel}><h2>Reset this game</h2>
      {confirm ? <div className={styles.resetGroup}><p>This clears your roster, campaigns and season progress.</p>
        <button className="secondary-button" type="button" onClick={() => setConfirm(false)}>Cancel</button>
        <button className={styles.danger} type="button" disabled={!!busy} onClick={async () => { if (await reset()) setConfirm(false); }}>Confirm reset</button>
      </div> : <button className={styles.reset} type="button" onClick={() => setConfirm(true)}>Reset progress…</button>}
    </section>
  </div>;
}

const subscribeHandoff = () => () => {};
const emptyHandoff = () => "";
const simulatorViews = [["market", "Artist market"], ["roster", "Roster"], ["campaigns", "Campaigns"], ["seasons", "Seasons"]];

export default function LabelSimulator({ preferredArtist, asOf, fromStudio, uid }) {
  const rawHandoff = useSyncExternalStore(subscribeHandoff, () => {
    try { return fromStudio ? sessionStorage.getItem(handoffKey(uid)) ?? "" : ""; } catch { return ""; }
  }, emptyHandoff);
  const candidate = readHandoff(rawHandoff);
  const handoff = candidate?.artist_ref.id === preferredArtist && candidate?.artist_ref.asOf === asOf ? candidate : null;
  const game = useSimulator(preferredArtist, asOf);
  const [active, setActive] = useState("market");
  const [artistId, setArtistId] = useState(preferredArtist ?? "");
  const [imported, setImported] = useState(null);
  const [gameVersion, setGameVersion] = useState(0);
  const campaignHeading = useRef(null);
  const focusCampaign = useRef(false);
  const label = game.data?.label;
  const hypothetical = game.data?.hypothetical;
  const week = label?.game_week;

  useEffect(() => {
    if (active === "campaigns" && focusCampaign.current) {
      focusCampaign.current = false;
      campaignHeading.current?.focus();
    }
  }, [active, gameVersion]);

  function showCampaigns() {
    if (active === "campaigns") campaignHeading.current?.focus();
    else {
      focusCampaign.current = true;
      setActive("campaigns");
    }
  }

  function planArtist(id) {
    setArtistId(id);
    showCampaigns();
  }

  async function reset() {
    const result = await game.act("reset", {});
    if (result) {
      setArtistId("");
      setImported(null);
      setGameVersion((version) => version + 1);
    }
    return result;
  }

  return <div className={styles.simulator}>
    <Hero label={label} busy={game.busy || game.loading} onPlan={showCampaigns}
      onAdvance={week === undefined ? undefined : () => game.act("advance", { expected_week: week })} />
    {!label ? <SimulatorStatus {...game} /> : <>
      <MetricRow label={label} />
      <nav className={styles.subnav} aria-label="Simulator views">
        {simulatorViews.map(([id, title]) => <button key={id} type="button" aria-pressed={id === active}
          aria-controls={`label-view-${id}`} onClick={() => setActive(id)}>{title}</button>)}
        <span>Virtual funds</span>
      </nav>
      {game.error && <p className={styles.error} role="alert">{game.error}</p>}
      {game.notice && <p className={styles.notice} role="status">{game.notice}</p>}
      {game.data.artistNotice && <p className="tool-note">{game.data.artistNotice}</p>}
      {game.data.signedHypotheticalId && <button type="button" className="secondary-button" onClick={() => {
        setArtistId(game.data.signedHypotheticalId); setActive("campaigns");
      }}>Open simulated campaign</button>}
      {hypothetical && !label.signed_artists.some(({ id }) => id === `scenario-${hypothetical.id}`) &&
        <section className={styles.panel}>
          <h2>Hypothetical scenario for {hypothetical.name}</h2>
          <p>All game scores use the neutral assumption of 50 out of 100. Enter the audience size and signing cost for this simulation.</p>
          <form className="tool-form" onSubmit={async (event) => {
            event.preventDefault();
            const values = new FormData(event.currentTarget);
            const result = await game.act("sign", {
              artist_id: hypothetical.id, source: "hypothetical", confirmed: values.has("confirmed"),
              listeners: Number(values.get("listeners")), signingCost: Number(values.get("cost")),
            });
            if (result?.scenarioArtistId) { setArtistId(result.scenarioArtistId); setActive("campaigns"); }
          }}>
            <label>Assumed monthly listeners<input type="number" name="listeners" min="0" max="1000000000" required /></label>
            <label>Assumed virtual signing cost (€)<input type="number" name="cost" min="0" max={label.available_budget} required /></label>
            <label><input type="checkbox" name="confirmed" required /> Use these hypothetical assumptions</label>
            <button type="submit" className="primary-button" disabled={!!game.busy}>Sign simulated artist</button>
          </form>
        </section>}
      {fromStudio && !handoff && <p className="tool-note">No Studio plan is available in this tab. Return to AI Studio and transfer it again.</p>}
      {handoff && <div className="tool-note">
        <strong>Plan ready to review · {handoff.title}</strong>
        <p>{euro(sum(handoff.plan))} in virtual funds · {handoff.plan.weeks} weeks.</p>
        {!label.signed_artists.some(({ id }) => id === preferredArtist) ? <p>Sign the selected artist in the market first.</p>
          : <button type="button" className="secondary-button" disabled={!!game.busy} onClick={() => {
            setImported(handoff); setArtistId(preferredArtist); setGameVersion((version) => version + 1);
            focusCampaign.current = true;
            setActive("campaigns");
          }}>Load into Plan A</button>}
      </div>}
      <div className={styles.tableau}>
        <div id="label-view-market" hidden={active !== "market"}><ArtistMarket artists={game.data.artists} label={label} busy={game.busy}
          preferredArtist={preferredArtist} signArtist={(id, source, cutoff) => game.act("sign", { artist_id: id, source, asOf: cutoff })}
          planArtist={planArtist} /></div>
        <div id="label-view-roster" hidden={active !== "roster"}><Roster label={label} busy={game.busy} openMarket={() => setActive("market")} planArtist={planArtist} /></div>
        <div id="label-view-campaigns" hidden={active !== "campaigns"}>
          <div className={styles.stack}><CampaignDesk key={gameVersion} label={label} artistId={artistId} setArtistId={setArtistId}
            busy={game.busy} act={game.act} openMarket={() => setActive("market")} imported={imported} headingRef={campaignHeading} />
            <CampaignHistory campaigns={label.campaign_history} />
          </div>
        </div>
        <div id="label-view-seasons" hidden={active !== "seasons"}><SeasonHistory label={label} busy={game.busy} reset={reset} /></div>
        <SeasonObjectives season={label.season} />
      </div>
    </>}
  </div>;
}

