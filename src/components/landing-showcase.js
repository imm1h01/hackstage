import { useId } from "react";
import {
  ArrowDownIcon, ChartLineUpIcon, FlaskIcon, MagnifyingGlassIcon, SparkleIcon, TargetIcon, WaveformIcon,
} from "@phosphor-icons/react/ssr";
import styles from "./landing.module.css";

const nodes = [
  { id: "data", x: 67, y: 121, label: "Date", icon: WaveformIcon, tone: "violet" },
  { id: "trends", x: 209, y: 56, label: "Tendințe", icon: TargetIcon, tone: "green" },
  { id: "profiles", x: 209, y: 185, label: "Profiluri", icon: MagnifyingGlassIcon, tone: "pink" },
  { id: "signals", x: 359, y: 121, label: "Semnale", icon: SparkleIcon, tone: "violet" },
  { id: "lab", x: 505, y: 121, label: "Lab", icon: FlaskIcon, tone: "green" },
];

const connections = [
  ["data", "trends"], ["data", "profiles"], ["trends", "signals"], ["profiles", "signals"], ["signals", "lab"],
];

const cards = [
  {
    name: "Artist Discovery", title: "Găsește artiștii care câștigă tracțiune.",
    description: "Filtrează după gen și țară, compară profiluri și păstrează artiștii pe care vrei să-i urmărești.",
    tone: "lilac", icon: MagnifyingGlassIcon,
  },
  {
    name: "Trend Radar", title: "Vezi ce se schimbă în muzică.",
    description: "Urmărește cum evoluează tendințele și ce genuri intră în ascensiune.",
    tone: "green", icon: TargetIcon,
  },
  {
    name: "The Lab", title: "Pregătește următoarea lansare.",
    description: "Alege un artist, stabilește obiectivul campaniei și salvează brief-ul pentru echipă.",
    tone: "pink", icon: FlaskIcon,
  },
];

function traceBetween(from, to) {
  const start = from.x + 23;
  const finish = to.x - 23;
  const middle = (start + finish) / 2;
  return `M${start} ${from.y} H${middle} V${to.y} H${finish}`;
}

export function CircuitBoard() {
  const dotId = useId();
  return (
    <figure className={styles.circuit}>
      <svg viewBox="0 0 572 254" role="img" aria-label="Datele alimentează analiza tendințelor și a profilurilor. Semnalele obținute oferă context pentru Lab.">
        <defs>
          <pattern id={dotId} width="12" height="12" patternUnits="userSpaceOnUse"><circle cx="6" cy="6" r="1" fill="#c6a9ec" opacity=".19" /></pattern>
        </defs>
        <rect width="572" height="254" fill={`url(#${dotId})`} />
        {connections.map(([from, to], index) => {
          const path = traceBetween(nodes.find(({ id }) => id === from), nodes.find(({ id }) => id === to));
          return <g key={from + to} aria-hidden="true">
            <path d={path} className={styles.circuitTrace} />
            <path d={path} pathLength="100" className={styles.circuitCurrent} style={{ "--trace-delay": `${index * -.47}s` }} />
          </g>;
        })}
        {nodes.map(({ id, x, y, label, icon: Icon, tone }) => (
          <g key={id} transform={`translate(${x} ${y})`} data-tone={tone} className={styles.circuitNode} aria-hidden="true">
            <rect className={styles.circuitNodeGlow} x="-22" y="-22" width="44" height="44" rx="11" />
            <rect x="-20" y="-20" width="40" height="40" rx="10" />
            <Icon x="-10" y="-10" size={20} weight="duotone" />
            <text textAnchor="middle" y="39">{label}</text>
          </g>
        ))}
      </svg>
    </figure>
  );
}

function CardPreview({ tone }) {
  if (tone === "lilac") return <div className={styles.preview} aria-hidden="true">
    <div className={styles.previewWindow}>
      <span className={styles.previewHeading}><MagnifyingGlassIcon size={16} /> ARTISTS TO WATCH</span>
      {["Maya Rivers", "KAIRO", "Noa Sol"].map((artist, index) => (
        <div className={styles.previewRow} key={artist}><i style={{ "--hue": 260 + index * 36 }}>{artist[0]}</i><b>{artist}</b><WaveformIcon size={21} weight="duotone" /></div>
      ))}
    </div>
  </div>;
  if (tone === "green") return <div className={styles.preview} aria-hidden="true">
    <div className={styles.previewWindow}>
      <span className={styles.previewHeading}><TargetIcon size={16} /> GENRE MOMENTUM</span>
      <svg viewBox="0 0 250 95" className={styles.previewGraph}>
        <path d="M0 25H250 M0 50H250 M0 75H250" className={styles.previewAxis} />
        <path d="M0 81 20 64 42 73 66 44 87 49 112 31 134 39 159 14 178 23 201 10 225 15 250 3" pathLength="100" className={styles.previewTrend} />
        <path d="M0 92 20 89 42 70 66 78 87 72 112 68 134 53 159 59 178 52 201 39 225 33 250 35" className={styles.previewSecondary} />
      </svg>
      <div className={styles.previewLegend}><span>Neo-soul</span><span>Alt-pop</span></div>
    </div>
  </div>;
  return <div className={styles.preview} aria-hidden="true">
    <div className={styles.previewWindow}>
      <span className={styles.previewHeading}><FlaskIcon size={16} /> RELEASE BRIEF</span>
      <div className={styles.previewInput}><small>ARTIST</small><b>Maya Rivers</b></div>
      <div className={styles.previewInput}><small>OBIECTIV</small><b>Planifică o lansare</b></div>
    </div>
  </div>;
}

export function CaseStudyFlipStack() {
  return (
    <section className={styles.features} aria-labelledby="landing-features">
      <header className={styles.showcaseHeading}>
        <div className={styles.sectionTitle}><ChartLineUpIcon size={22} weight="duotone" /><h2 id="landing-features">De la primul semnal la următoarea lansare.</h2></div>
        <span className={styles.scrollHint}><ArrowDownIcon size={16} aria-hidden="true" /> Derulează ca să vezi modulele</span>
      </header>
      <div className={styles.flipTrack}>
        <div className={styles.flipStage}>
          {cards.map(({ name, title, description, tone, icon: Icon }, index) => (
            <article key={name} data-color={tone} className={styles.flipCard}
              style={{ "--layer": cards.length - index, "--flip-start": `${11 + index * 43}%`, "--flip-end": `${46 + index * 43}%` }}>
              <div className={styles.flipCopy}>
                <span className={styles.flipLabel}><Icon size={20} weight="duotone" aria-hidden="true" />{name}</span>
                <h3>{title}</h3>
                <p>{description}</p>
              </div>
              <CardPreview tone={tone} />
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}
