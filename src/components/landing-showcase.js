"use client";

import { useId, useRef, useState } from "react";
import {
  ArrowUpRightIcon, BuildingsIcon, CompassIcon, SparkleIcon, TargetIcon, UsersThreeIcon,
} from "@phosphor-icons/react";
import { authHref } from "@/lib/auth-routes";
import styles from "./landing.module.css";

const modules = [
  { name: "Artist Discovery", label: "Discover", slug: "discover", icon: CompassIcon, tone: "violet",
    title: "Find your next artist.",
    description: "Search the catalog, compare breakout signals, and save artists to your watchlist." },
  { name: "Trend Radar", label: "Radar", slug: "radar", icon: TargetIcon, tone: "lime",
    title: "See which genres are gaining ground.",
    description: "Follow observed activity and compare growth across genres." },
  { name: "AI Studio", label: "AI Studio", slug: "studio", icon: SparkleIcon, tone: "rose",
    title: "Turn an idea into a release plan.",
    description: "Build a brief and generate a strategy with an audience, channels, and a budget." },
  { name: "Label Simulator", label: "Simulator", slug: "label", icon: BuildingsIcon, tone: "violet",
    title: "Test a budget before release.",
    description: "Sign artists, compare campaigns, and see how your decisions affect a virtual label." },
  { name: "Recruitment", label: "Recruitment", slug: "recruitment", icon: UsersThreeIcon, tone: "lime",
    title: "Build a shortlist and track outreach.",
    description: "Compare artists and record conversations and offers in one place." },
];

const releaseStages = [
  { title: "Scout", description: "Find emerging artists and record who belongs on your shortlist.", icon: CompassIcon, tone: "violet" },
  { title: "Evaluate", description: "Compare growth and momentum before reaching out.", icon: TargetIcon, tone: "lime" },
  { title: "Release", description: "Build a campaign, test the budget, and choose where to invest.", icon: SparkleIcon, tone: "rose" },
];

function ScrollSplitCards() {
  return <ol className={styles.releaseCards} aria-label="Release workflow" style={{ "--release-image": "url('/vybe-vinyl.webp')" }}>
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
  </ol>;
}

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
        <h2 id="features-title">From discovery to release.</h2>
        <p>Tools for scouting artists, tracking trends, and planning releases.</p>
      </header>
      <ScrollSplitCards />
      <div className={styles.moduleTabs} role="tablist" aria-label="VYBE tools" ref={tabList}>
        {modules.map(({ label, icon: Icon }, index) => <button key={label} type="button" role="tab" id={`${id}-tab-${index}`}
          aria-selected={active === index} aria-controls={`${id}-panel-${index}`} tabIndex={active === index ? 0 : -1}
          onClick={() => setActive(index)} onKeyDown={(event) => navigate(event, index)}>
          <Icon size={20} weight="duotone" aria-hidden="true" />{label}
        </button>)}
      </div>
      {modules.map(({ name, slug, tone, title, description, icon: Icon }, index) => (
        <div key={slug} className={styles.tabPanel} role="tabpanel" data-tone={tone} hidden={active !== index}
          id={`${id}-panel-${index}`} aria-labelledby={`${id}-tab-${index}`}>
          <div className={styles.moduleCopy}>
            <span className={styles.moduleName}>{name}</span>
            <h3>{title}</h3>
            <p>{description}</p>
            <a className={styles.moduleLink} href={authHref()}>Enter platform <ArrowUpRightIcon size={17} weight="bold" aria-hidden="true" /></a>
          </div>
          <div className={styles.moduleArtwork} aria-hidden="true"><Icon weight="duotone" /></div>
        </div>
      ))}
    </div>
  </section>;
}
