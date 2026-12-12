import Image from "next/image";
import { ArrowDownIcon, ArrowUpRightIcon, ChartLineUpIcon, FlaskIcon, MagnifyingGlassIcon, WaveformIcon } from "@phosphor-icons/react/ssr";
import { authHref } from "@/lib/auth-routes";
import { DotMatrix, LandingMotion, MorphDisplay, RecordEffects, RepelWordmark, ScrollBasedVelocity } from "./landing-effects";
import ModuleShowcase from "./landing-showcase";
import PublicHeader from "./public-header";
import styles from "./landing.module.css";

const workflow = [
  { title: "Descoperă", detail: "Pornește de la artiști, genuri și piețe ca să găsești semnale relevante.", icon: MagnifyingGlassIcon },
  { title: "Analizează", detail: "Pune scorurile în context cu istoricul activității și tendințele pieței.", icon: ChartLineUpIcon },
  { title: "Planifică", detail: "Transformă observațiile într-un brief și testează alocarea bugetului în simulator.", icon: FlaskIcon },
];

function Cascade({ text }) {
  return <span className={styles.cascade} aria-hidden="true">{Array.from(text).map((letter, index) =>
    <span key={index} style={{ "--letter-delay": `${index * 34}ms` }}>{letter === " " ? "\u00a0" : letter}</span>)}</span>;
}

function Hero() {
  return <section className={styles.hero} aria-labelledby="landing-title">
    <div className={styles.heroCopy}>
      <p className={styles.kicker}><WaveformIcon size={19} weight="bold" aria-hidden="true" /> The Breakout Lab</p>
      <h1 id="landing-title" aria-label="Auzi ce urmează.">
        <Cascade text="Auzi ce" />
        <span className={styles.annotated} aria-hidden="true">
          <Cascade text="urmează." />
          <svg viewBox="0 0 475 25" preserveAspectRatio="none" aria-hidden="true">
            <path pathLength="1" d="M3 19C95 4 222 3 322 7c59 2 103 4 149 2M29 22C160 10 313 13 401 15" />
          </svg>
        </span>
      </h1>
      <p className={styles.lede}>Descoperă artiști în ascensiune, urmărește schimbările din muzică și planifică următoarea lansare cu date la îndemână.</p>
      <div className={styles.heroActions}>
        <a className={styles.primary} href={authHref()}>Intră în platformă <ArrowUpRightIcon size={19} weight="bold" aria-hidden="true" /></a>
        <a className={styles.inlineLink} href="#module">Explorează modulele <ArrowDownIcon size={16} aria-hidden="true" /></a>
      </div>
    </div>
    <figure className={styles.record} aria-hidden="true">
      <RecordEffects>
        <Image src="/vybe-vinyl.webp" width={1200} height={1200}
          sizes="(max-width: 760px) calc(100vw - 40px), (max-width: 1440px) 48vw, 650px"
          alt="" preload className={styles.vinyl} />
        <span className={styles.spindleMark}>vybe.</span>
      </RecordEffects>
      <div className={styles.recordMark}><DotMatrix /></div>
      <div className={styles.recordWave}>{[4, 9, 15, 8, 21, 12, 6, 14, 8, 4].map((height, index) =>
        <i key={index} style={{ "--height": `${height}px`, "--wave-delay": `${index * -90}ms` }} />)}</div>
    </figure>
  </section>;
}

function Workflow() {
  return <section id="flux" className={styles.workflow} aria-labelledby="workflow-title">
    <header className={styles.workflowHead}>
      <h2 id="workflow-title">Din date, decizii.</h2>
      <p>Un flux de lucru pentru echipe A&amp;R, manageri și artiști.</p>
    </header>
    <div className={styles.workflowDeck}>
      <MorphDisplay>
        <WaveformIcon size={25} weight="bold" />
        <span className={styles.morphWord}>{workflow.map(({ title }, index) =>
          <span key={title} style={{ "--word-delay": `${index * 2.8}s` }}>{title}</span>)}</span>
        <span className={styles.displayWave} />
      </MorphDisplay>
      <ol className={styles.workflowList}>{workflow.map(({ title, detail, icon: Icon }) =>
        <li key={title}>
          <span className={styles.workflowIcon}><Icon size={22} weight="duotone" aria-hidden="true" /></span>
          <div><h3>{title}</h3><p>{detail}</p></div>
        </li>)}
      </ol>
    </div>
  </section>;
}

export default function Landing() {
  return <LandingMotion>
    <a className={styles.skip} href="#prezentare">Sari la conținut</a>
    <PublicHeader />
    <main id="prezentare" tabIndex={-1}>
      <Hero />
      <ScrollBasedVelocity />
      <ModuleShowcase />
      <Workflow />
    </main>
    <footer className={styles.footer}>
      <a href="#prezentare" aria-label="VYBE, înapoi la început"><RepelWordmark /></a>
      <div><p>VYBE · The Breakout Lab</p>
        <a className={styles.inlineLink} href={authHref()}>Intră în platformă <ArrowUpRightIcon size={17} aria-hidden="true" /></a></div>
    </footer>
  </LandingMotion>;
}
