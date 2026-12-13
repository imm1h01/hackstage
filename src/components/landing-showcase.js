import { CompassIcon, SparkleIcon, TargetIcon } from "@phosphor-icons/react/ssr";
import styles from "./landing.module.css";

const releaseStages = [
  { title: "Scout", description: "Find emerging artists and record who belongs on your shortlist.", icon: CompassIcon, tone: "violet" },
  { title: "Evaluate", description: "Compare growth and momentum before reaching out.", icon: TargetIcon, tone: "lime" },
  { title: "Release", description: "Build a campaign, test the budget, and choose where to invest.", icon: SparkleIcon, tone: "rose" },
];

export default function ReleaseShowcase() {
  return <section className={styles.features} id="module" aria-labelledby="features-title">
    <div className={styles.featureInner}>
      <header className={styles.featureHead}><h2 id="features-title">From discovery to release.</h2></header>
      <ol className={styles.releaseCards} aria-label="Release workflow" style={{ "--release-image": "url('/vybe-vinyl.webp')" }}>
        {releaseStages.map(({ title, description, icon: Icon, tone }) => (
          <li key={title} className={styles.releaseCard} data-tone={tone}>
            <div className={styles.releaseFlip}>
              <div className={styles.releaseArtwork} aria-hidden="true" />
              <div className={styles.releaseContent}>
                <Icon size={34} weight="duotone" aria-hidden="true" />
                <div><h3>{title}</h3><p>{description}</p></div>
              </div>
            </div>
          </li>
        ))}
      </ol>
    </div>
  </section>;
}
