import {
  SparkleIcon, WaveformIcon,
} from "@phosphor-icons/react/ssr";
import HeroGeometric from "./hero-geometric";
import { CaseStudyFlipStack, CircuitBoard } from "./landing-showcase";
import PublicHeader from "./public-header";
import styles from "./landing.module.css";

const amplitudes = [20, 33, 48, 36, 64, 81, 57, 91, 73, 52, 69, 44, 60, 33, 42, 26, 39, 20, 28, 14];

function OrbitArtwork() {
  return (
    <div className={styles.art} aria-hidden="true">
      <div className={styles.grid} />
      <div className={styles.halo} />
      <div className={styles.orbit}><i /><i /><i /></div>
      <div className={styles.turntable}>
        <div className={styles.record}>
          <div className={styles.recordLabel}><SparkleIcon weight="fill" /><strong>vybe.</strong></div>
        </div>
      </div>
      <div className={styles.tonearm}><span /></div>
      <SparkleIcon className={styles.astroStar} weight="fill" />
      <div className={styles.tile}>
        <span><WaveformIcon size={16} weight="bold" /> TREND RADAR</span>
        <div className={styles.wave}>{amplitudes.map((amplitude, index) => (
          <i key={index} style={{ "--amplitude": `${amplitude}%`, "--delay": `${index * -.09}s` }} />
        ))}</div>
      </div>
      <div className={styles.signal}>
        <svg viewBox="0 0 120 48" aria-hidden="true">
          <path d="M5 36H27L43 21H65L76 9H113M38 27L57 42H99" />
          <path className={styles.pulse} d="M5 36H27L43 21H65L76 9H113" />
          <circle cx="5" cy="36" r="3" /><circle cx="113" cy="9" r="3" /><circle cx="99" cy="42" r="3" />
        </svg>
        <span>ARTIST SIGNALS</span>
      </div>
    </div>
  );
}

export default function Landing() {
  return (
    <div className={styles.landing} lang="ro">
      <PublicHeader />
      <main className={styles.main}>
        <section className={styles.hero} aria-labelledby="landing-title">
          <HeroGeometric className={styles.heroShader} />
          <OrbitArtwork />
          <div className={styles.heroCopy}>
            <p className={styles.kicker}><WaveformIcon size={17} weight="bold" /> THE BREAKOUT LAB</p>
            <h1 id="landing-title" aria-label="Descoperă următorul hit.">
              <span aria-hidden="true">Descoperă</span><span aria-hidden="true">următorul</span><span aria-hidden="true">hit.</span>
            </h1>
            <p className={styles.lede}>Descoperă artiști în ascensiune și vezi ce schimbă scena muzicală. Folosește semnalele din date ca să planifici ce urmează.</p>
          </div>
        </section>
        <CaseStudyFlipStack />
        <section className={styles.workflow} aria-labelledby="landing-workflow">
          <div className={styles.workflowCopy}>
            <h2 id="landing-workflow">Cum funcționează VYBE</h2>
            <p>Analiza datelor alimentează profilurile artiștilor și radarul de tendințe. Semnalele rezultate îți oferă context când pregătești un brief în Lab.</p>
          </div>
          <CircuitBoard />
        </section>
      </main>
      <footer className={styles.footer}><span>VYBE · The Breakout Lab</span><WaveformIcon size={21} weight="duotone" aria-hidden="true" /></footer>
    </div>
  );
}
