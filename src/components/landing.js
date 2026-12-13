import Image from "next/image";
import { ArrowDownIcon, ArrowUpRightIcon, ChartLineUpIcon, FlaskIcon, MagnifyingGlassIcon, WaveformIcon } from "@phosphor-icons/react/ssr";
import { authHref } from "@/lib/auth-routes";
import { DotMatrix, HeroAurora, LandingMotion, MorphDisplay, RecordEffects, RepelWordmark, ScrollBasedVelocity } from "./landing-effects";
import ReleaseShowcase from "./landing-showcase";
import PublicHeader from "./public-header";
import styles from "./landing.module.css";

const workflow = [
  { title: "Discover", detail: "Explore artists, genres, and markets to find the signals that matter.", icon: MagnifyingGlassIcon },
  { title: "Analyze", detail: "Put scores in context with activity history and market trends.", icon: ChartLineUpIcon },
  { title: "Plan", detail: "Turn insights into a campaign brief and test the budget in the simulator.", icon: FlaskIcon },
];

function Cascade({ text }) {
  return <span className={styles.cascade} aria-hidden="true">{Array.from(text).map((letter, index) =>
    <span key={index} style={{ "--letter-delay": `${index * 34}ms` }}>{letter === " " ? "\u00a0" : letter}</span>)}</span>;
}

function Hero() {
  return <section className={styles.heroFrame} aria-labelledby="landing-title">
    <HeroAurora />
    <div className={styles.hero}>
      <div className={styles.heroCopy}>
        <p className={styles.kicker}><WaveformIcon size={19} weight="bold" aria-hidden="true" /> The Breakout Lab</p>
        <h1 id="landing-title" aria-label="Hear what’s next.">
          <Cascade text="Hear what’s" />
          <span className={styles.annotated} aria-hidden="true">
            <Cascade text="next." />
            <svg viewBox="0 0 475 25" preserveAspectRatio="none" aria-hidden="true">
              <path pathLength="1" d="M3 19C95 4 222 3 322 7c59 2 103 4 149 2M29 22C160 10 313 13 401 15" />
            </svg>
          </span>
        </h1>
        <p className={styles.lede}>Discover emerging artists, track shifts in music, and plan your next release with data at your fingertips.</p>
        <div className={styles.heroActions}>
          <a className={styles.primary} href={authHref()}>Enter platform <ArrowUpRightIcon size={19} weight="bold" aria-hidden="true" /></a>
          <a className={styles.inlineLink} href="#module">Explore the tools <ArrowDownIcon size={16} aria-hidden="true" /></a>
        </div>
      </div>
      <figure className={styles.record} aria-hidden="true">
        <RecordEffects>
          <Image src="/vybe-vinyl.webp" width={1200} height={1200}
            sizes="(max-width: 760px) calc(100vw - 40px), (max-width: 1440px) 48vw, 650px"
            alt="" preload unoptimized className={styles.vinyl} />
          <span className={styles.spindleMark}>vybe.</span>
        </RecordEffects>
        <div className={styles.recordMark}><DotMatrix /></div>
        <div className={styles.recordWave}>{[4, 9, 15, 8, 21, 12, 6, 14, 8, 4].map((height, index) =>
          <i key={index} style={{ "--height": `${height}px`, "--wave-delay": `${index * -90}ms` }} />)}</div>
      </figure>
    </div>
  </section>;
}

function Workflow() {
  return <section id="flux" className={styles.workflow} aria-labelledby="workflow-title">
    <header className={styles.workflowHead}>
      <h2 id="workflow-title">Make decisions with data.</h2>
      <p>A workflow for A&amp;R teams, managers, and artists.</p>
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
    <a className={styles.skip} href="#introduction">Skip to content</a>
    <PublicHeader />
    <main id="introduction" tabIndex={-1}>
      <Hero />
      <ScrollBasedVelocity />
      <ReleaseShowcase />
      <Workflow />
    </main>
    <footer className={styles.footer}>
      <a href="#introduction" aria-label="VYBE, back to top"><RepelWordmark /></a>
      <div><p>VYBE · The Breakout Lab</p>
        <a className={styles.inlineLink} href={authHref()}>Enter platform <ArrowUpRightIcon size={17} aria-hidden="true" /></a></div>
    </footer>
  </LandingMotion>;
}
