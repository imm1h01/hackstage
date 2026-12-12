"use client";

import { useId, useRef, useState } from "react";
import {
  ArrowUpRightIcon, BuildingsIcon, CheckIcon, CompassIcon, SparkleIcon, TargetIcon, TrophyIcon, WaveformIcon,
} from "@phosphor-icons/react";
import { authHref } from "@/lib/auth-routes";
import styles from "./landing.module.css";

const modules = [
  {
    name: "Artist Discovery", label: "Discover", slug: "discover", icon: CompassIcon, tone: "violet",
    title: "Găsește artiștii înainte să-i audă toată lumea.",
    description: "Filtrează după gen și țară, compară semnalele și păstrează artiștii de urmărit în watchlist.",
  },
  {
    name: "Trend Radar", label: "Radar", slug: "radar", icon: TargetIcon, tone: "lime",
    title: "Vezi ce genuri câștigă teren.",
    description: "Urmărește evoluția genurilor și pune schimbările din piață în contextul activității observate.",
  },
  {
    name: "AI Studio", label: "AI Studio", slug: "studio", icon: SparkleIcon, tone: "rose",
    title: "Fă dintr-o idee un plan de lansare.",
    description: "Construiește brief-ul pe pași și generează o strategie cu public, canale și alocare de buget.",
  },
  {
    name: "Label Simulator", label: "Simulator", slug: "label", icon: BuildingsIcon, tone: "violet",
    title: "Testează bugetul înainte de lansare.",
    description: "Semnează artiști, compară campanii și urmărește impactul deciziilor asupra unui label virtual.",
  },
  {
    name: "A&R Arena", label: "Arena", slug: "arena", icon: TrophyIcon, tone: "lime",
    title: "Pune-ți instinctul de A&R la încercare.",
    description: "Compară candidații în trei runde. Fiecare misiune îți arată apoi ce semnal a făcut diferența.",
  },
];

const demoArtists = [
  { name: "NOVA", genre: "Alt-pop", value: 87, tint: "#cec0ff" },
  { name: "KAIRO", genre: "Electronic", value: 84, tint: "#cfff72" },
  { name: "LUNAR", genre: "Indie pop", value: 81, tint: "#f0accc" },
];

function TrendChart({ subdued = false }) {
  return <svg className={styles.demoChart} viewBox="0 0 360 125" preserveAspectRatio="none">
    <path d="M0 23H360M0 50H360M0 77H360M0 104H360" className={styles.chartGrid} />
    <path d="M0 99L32 88 60 93 86 69 114 75 147 55 172 64 207 38 234 43 258 28 286 36 318 16 360 8V125H0Z"
      className={styles.chartArea} />
    {!subdued && <path d="M0 103L32 102 60 107 86 94 114 99 147 81 172 88 207 73 234 80 258 68 286 74 318 64 360 56"
      className={styles.chartSecondary} />}
    <path d="M0 99L32 88 60 93 86 69 114 75 147 55 172 64 207 38 234 43 258 28 286 36 318 16 360 8"
      className={styles.chartLine} pathLength="1" />
  </svg>;
}

function DemoRows({ rows }) {
  return <ul className={styles.demoRows}>{rows.map(([name, value]) =>
    <li key={name}><span>{name}</span><strong>{value}</strong></li>)}</ul>;
}

function Allocation() {
  return <div className={styles.allocation}>
    {[["Social", 45], ["Playlists", 30], ["Live", 25]].map(([label, percent]) => <div key={label}>
      <span>{label}</span><div><i style={{ width: `${percent}%` }} /></div><strong>{percent}%</strong>
    </div>)}
  </div>;
}

function DiscoverPreview() {
  return <>
    <div className={styles.previewPane}>
      <span>Artiști de urmărit</span>
      <ul className={styles.demoArtists}>{demoArtists.map(({ name, genre, value, tint }) =>
        <li key={name}><i style={{ "--avatar-color": tint }}>{name[0]}</i><div><b>{name}</b><small>{genre}</small></div><strong>{value}</strong></li>)}
      </ul>
    </div>
    <div className={styles.previewPane}>
      <span>Breakout score</span><strong className={styles.bigScore}>87<small>/100</small></strong>
      <TrendChart subdued />
    </div>
  </>;
}

function RadarPreview() {
  return <>
    <div className={styles.previewPane}><span>Evoluția genurilor</span><TrendChart />
      <div className={styles.demoDates}><span>Ziua 1</span><span>Ziua 30</span></div></div>
    <div className={styles.previewPane}><span>Creștere în 30 de zile</span>
      <DemoRows rows={[["Alt-pop", "+18%"], ["Neo-soul", "+11%"], ["Electronic", "+7%"]]} /></div>
  </>;
}

function StudioPreview() {
  return <>
    <div className={styles.previewPane}><span>Brief de campanie</span>
      <DemoRows rows={[["Artist", "NOVA"], ["Obiectiv", "Lansare single"], ["Durată", "28 zile"]]} /></div>
    <div className={styles.previewPane}><span>Alocare recomandată</span><Allocation /></div>
  </>;
}

function SimulatorPreview() {
  return <>
    <div className={styles.previewPane}><span>Buget disponibil</span><strong className={styles.bigScore}>€32k</strong>
      <DemoRows rows={[["Buget inițial", "€50.000"], ["Rundă de simulare", "Săptămâna 04"]]} /></div>
    <div className={styles.previewPane}><span>Distribuția campaniei</span><Allocation /></div>
  </>;
}

function ArenaPreview() {
  return <>
    <div className={styles.previewPane}><span>Runde de scouting</span>
      <DemoRows rows={[["Early Bet", <CheckIcon key="check" size={17} />], ["Viral Breakout", "Runda 2"], ["Long Game", "Runda 3"]]} /></div>
    <div className={styles.previewPane}><span>Scoruri de breakout</span>
      <DemoRows rows={demoArtists.map(({ name, value }) => [name, `${value}/100`])} /></div>
  </>;
}

const previews = [DiscoverPreview, RadarPreview, StudioPreview, SimulatorPreview, ArenaPreview];

export default function ModuleShowcase() {
  const [active, setActive] = useState(0);
  const tabList = useRef(null);
  const id = useId();

  function navigate(event, index) {
    const directions = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: modules.length - 1 };
    if (!Object.hasOwn(directions, event.key)) return;
    event.preventDefault();
    const next = (directions[event.key] + modules.length) % modules.length;
    setActive(next);
    tabList.current.children[next].focus();
  }

  return <section className={styles.features} id="module" aria-labelledby="features-title">
    <div className={styles.featureInner}>
      <header className={styles.featureHead}>
        <h2 id="features-title">De la semnal<br /> la lansare.</h2>
        <p>Explorează instrumentele VYBE pentru scouting, analiză și planificarea lansărilor.</p>
      </header>
      <div className={styles.moduleTabs} role="tablist" aria-label="Module VYBE" ref={tabList}>
        {modules.map(({ label, icon: Icon }, index) => <button key={label} type="button" role="tab" id={`${id}-tab-${index}`}
          aria-selected={active === index} aria-controls={`${id}-panel-${index}`} tabIndex={active === index ? 0 : -1}
          onClick={() => setActive(index)} onKeyDown={(event) => navigate(event, index)}>
          <Icon size={20} weight="duotone" aria-hidden="true" />{label}
        </button>)}
      </div>
      {modules.map(({ name, slug, tone, title, description, icon: Icon }, index) => {
        const Preview = previews[index];
        return <div key={slug} className={styles.tabPanel} role="tabpanel" data-tone={tone} hidden={active !== index}
          id={`${id}-panel-${index}`} aria-labelledby={`${id}-tab-${index}`}>
          <div className={styles.moduleCopy}>
            <span className={styles.moduleName}><Icon size={19} weight="duotone" aria-hidden="true" /> {name}</span>
            <h3>{title}</h3>
            <p>{description}</p>
            <a className={styles.moduleLink} href={authHref({ next: `/${slug}` })}>Deschide modulul <ArrowUpRightIcon size={17} weight="bold" aria-hidden="true" /></a>
          </div>
          <figure className={styles.modulePreview}>
            <figcaption className={styles.previewTop}>
              <span><WaveformIcon size={17} aria-hidden="true" />{name}</span>
              <small>Date demonstrative</small>
            </figcaption>
            <div className={styles.previewPanes} aria-hidden="true"><Preview /></div>
          </figure>
        </div>;
      })}
    </div>
  </section>;
}
