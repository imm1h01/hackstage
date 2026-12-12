"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowRightIcon, CheckCircleIcon, CircleIcon, TrophyIcon } from "@phosphor-icons/react";
import { Avatar } from "./intelligence";
import styles from "./arena.module.css";

const missions = [
  { title: "Early Bet", metric: "acceleration", options: [0, 1, 2], prompt: "Pick the artist whose momentum is gaining speed fastest." },
  { title: "Viral Breakout", metric: "breakout", options: [5, 2, 3], prompt: "Pick the artist with the highest breakout score." },
  { title: "Long Game", metric: "consistency", options: [1, 4, 5], prompt: "Pick the artist with the most consistent performance." },
];
const signals = {
  acceleration: ["Acceleration", (artist) => artist.metrics.acceleration],
  breakout: ["Breakout", (artist) => artist.breakout_score],
  consistency: ["Consistency", (artist) => artist.metrics.consistency],
};

function Candidate({ artist, pick, selected, answer, metric, best }) {
  const matches = signals[metric][1](artist) === best;
  return <article className={styles.candidate} data-selected={selected}
    data-result={answer ? matches ? "correct" : selected ? "missed" : undefined : undefined}>
    <label className={styles.identity}>
      <Avatar artist={artist} />
      <span><strong>{artist.name}</strong><small>{artist.genre} · {artist.country}</small></span>
      <input type="radio" name="arena-artist" value={artist.id} checked={selected} disabled={!!answer} onChange={() => pick(artist.id)}
        aria-label={`Choose ${artist.name}`} />
    </label>
    <dl>{Object.entries(signals).map(([id, [label, score]]) => <div key={id} data-key-signal={id === metric}>
      <dt>{label}{id === metric && <span className="sr-only">, scored in this round</span>}</dt>
      <dd><strong>{score(artist)}<small>/100</small></strong><meter aria-label={label} min="0" max="100" value={score(artist)} /></dd>
    </div>)}</dl>
    {answer && (matches || selected) && <span className={styles.outcome}>
      {matches ? <CheckCircleIcon size={17} aria-hidden="true" /> : <CircleIcon size={17} aria-hidden="true" />}
      {matches ? selected ? "Your pick · Best score" : "Best score" : "Your pick"}
    </span>}
  </article>;
}

export default function Arena({ artists }) {
  const [offset, setOffset] = useState(0);
  const [round, setRound] = useState(0);
  const [selected, setSelected] = useState("");
  const [answers, setAnswers] = useState([]);
  const heading = useRef(null);
  const moveFocus = useRef(false);
  const mission = missions[round];
  const answer = answers[round];
  const candidates = mission?.options.map((index) => artists[(index + offset) % artists.length]) ?? [];
  const [criterion, score] = mission ? signals[mission.metric] : [];
  const best = mission ? Math.max(...candidates.map(score)) : 0;
  const total = answers.filter(({ correct }) => correct).length;

  useEffect(() => {
    if (moveFocus.current) {
      moveFocus.current = false;
      heading.current?.focus();
    }
  }, [round]);

  function confirm(event) {
    event.preventDefault();
    const pick = candidates.find(({ id }) => id === selected);
    if (!pick || answer) return;
    setAnswers([...answers, {
      name: pick.name, value: score(pick), correct: score(pick) === best, criterion, best,
      leaders: candidates.filter((artist) => score(artist) === best).map(({ name }) => name).join(", "),
    }]);
  }

  function advance() {
    moveFocus.current = true;
    setSelected("");
    setRound(round + 1);
  }

  function replay() {
    moveFocus.current = true;
    setAnswers([]);
    setSelected("");
    setOffset((offset + 1) % artists.length);
    setRound(0);
  }

  return <div className={styles.arena}>
    <header className="page-intro"><div><h1>A&amp;R Arena</h1>
      <p>Scout fictional artists across three missions. Each round tests a different signal.</p></div>
      <span className="demo-label"><i /> Simulation</span>
    </header>
    {mission ? <form className={`panel ${styles.board}`} onSubmit={confirm} aria-labelledby="arena-round">
      <ol className={styles.progress} aria-label="Mission progress">
        {missions.map(({ title }, index) => <li key={title} aria-current={index === round ? "step" : undefined}
          data-complete={index < round || undefined}>
          <span aria-hidden="true">{index < round ? "✓" : index + 1}</span> {title}
        </li>)}
      </ol>
      <header className={styles.mission}>
        <p>Round {round + 1} of {missions.length}</p>
        <h2 id="arena-round" ref={heading} tabIndex={-1}>{mission.title}</h2>
        <p id="arena-instruction">{mission.prompt} <strong>Scored on {criterion.toLowerCase()}.</strong></p>
      </header>
      <fieldset className={styles.candidates} aria-describedby="arena-instruction">
        <legend className="sr-only">Choose one artist</legend>
        {candidates.map((artist) => <Candidate key={artist.id} artist={artist} pick={setSelected} selected={selected === artist.id}
          answer={answer} metric={mission.metric} best={best} />)}
      </fieldset>
      <div className={styles.feedback} role="status">{answer && <p data-result={answer.correct ? "correct" : "missed"}>
        <strong>{answer.correct ? "Correct pick." : "A stronger pick was available."}</strong>{" "}
        {answer.name} scored {answer.value}/100 for {answer.criterion.toLowerCase()}.
        {!answer.correct && ` ${answer.leaders} scored ${answer.best}/100.`}
      </p>}</div>
      <div className={styles.actions}>{answer
        ? <button className="primary-button" type="button" onClick={advance}>{round + 1 === missions.length ? "See results" : "Next round"} <ArrowRightIcon size={17} aria-hidden="true" /></button>
        : <button className="primary-button" type="submit" disabled={!selected}>Confirm selection <CheckCircleIcon size={17} aria-hidden="true" /></button>}
      </div>
    </form> : <section className={`panel ${styles.board}`} aria-labelledby="arena-results">
      <header className={styles.mission}><TrophyIcon size={26} weight="duotone" aria-hidden="true" />
        <h2 id="arena-results" ref={heading} tabIndex={-1}>Mission results</h2><p>{total} of {missions.length} correct picks</p>
      </header>
      <ol className={styles.results}>{answers.map(({ name, value, correct, leaders, best }, index) => <li key={missions[index].title}>
        <strong>{missions[index].title}</strong><span>Your pick · {name} ({value}/100)</span>
        <span data-result={correct ? "correct" : "missed"}>{correct ? "Correct" : `Best score · ${leaders} (${best}/100)`}</span>
      </li>)}</ol>
      <div className={styles.actions}><button className="primary-button" type="button" onClick={replay}>Play again</button></div>
    </section>}
  </div>;
}
