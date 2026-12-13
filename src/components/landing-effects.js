"use client";

import { createContext, useContext, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { PauseIcon, PlayIcon } from "@phosphor-icons/react";
import SilkAurora from "./landing-aurora";
import styles from "./landing.module.css";

const MotionContext = createContext(true);
const motionQuery = "(prefers-reduced-motion: reduce)";
const finePointer = "(hover: hover) and (pointer: fine)";

function subscribeToMotion(callback) {
  const media = window.matchMedia(motionQuery);
  media.addEventListener("change", callback);
  return () => media.removeEventListener("change", callback);
}

function reducedMotion() {
  return window.matchMedia(motionQuery).matches;
}

export function LandingMotion({ children }) {
  const reduced = useSyncExternalStore(subscribeToMotion, reducedMotion, () => false);
  const [paused, setPaused] = useState(false);
  const enabled = !reduced && !paused;
  return <MotionContext.Provider value={enabled}>
    <div className={styles.landing} lang="en" data-motion={enabled ? "playing" : "paused"}>
      {children}
      {!reduced && <button className={styles.motionToggle} type="button" onClick={() => setPaused(!paused)}
        aria-label={paused ? "Resume animations" : "Pause animations"} title={paused ? "Resume animations" : "Pause animations"}>
        {paused ? <PlayIcon size={17} weight="fill" aria-hidden="true" /> : <PauseIcon size={17} weight="fill" aria-hidden="true" />}
      </button>}
    </div>
  </MotionContext.Provider>;
}

export function HeroAurora() {
  const enabled = useContext(MotionContext);
  return <div className={styles.aurora} aria-hidden="true">
    <SilkAurora className={styles.auroraCanvas} animate={enabled} />
  </div>;
}

const trackNames = ["Artist Discovery", "Trend Radar", "AI Studio", "Label Simulator", "Recruitment"];
const wrap = (value, limit) => ((value % limit) + limit) % limit;

export function ScrollBasedVelocity() {
  const enabled = useContext(MotionContext);
  const band = useRef(null);
  const phases = useRef([0, 0]);

  useEffect(() => {
    if (!enabled) return;
    const tracks = Array.from(band.current.querySelectorAll("[data-marquee-track]"));
    const periods = tracks.map((track) => track.firstElementChild);
    let widths = [];
    let visible = false;
    let frame = 0;
    let lastTime = 0;
    let lastY = window.scrollY;
    let velocity = 0;
    let direction = 1;
    let impulse = 0;

    function tick(time) {
      const step = lastTime ? Math.min((time - lastTime) / 1000, .04) : 0;
      lastTime = time;
      const y = window.scrollY;
      if (step) impulse += (Math.max(-1800, Math.min(1800, (y - lastY) / step)) - impulse) * Math.min(step * 10, 1);
      if (Math.abs(impulse) > 22) direction = Math.sign(impulse);
      lastY = y;
      velocity += (direction * (24 + Math.abs(impulse) * .17) - velocity) * Math.min(step * 7, 1);
      tracks.forEach((track, index) => {
        const width = widths[index];
        if (!width) return;
        const offset = wrap(phases.current[index] + velocity * step * (index ? -1.12 : 1), width);
        phases.current[index] = offset;
        track.style.transform = `translate3d(${-offset}px, 0, 0)`;
      });
      frame = requestAnimationFrame(tick);
    }

    function sync() {
      cancelAnimationFrame(frame);
      lastTime = 0;
      lastY = window.scrollY;
      if (visible && !document.hidden) frame = requestAnimationFrame(tick);
    }

    const resize = new ResizeObserver(() => { widths = periods.map((period) => period.getBoundingClientRect().width); });
    const visibility = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; sync(); });
    periods.forEach((period) => resize.observe(period));
    visibility.observe(band.current);
    document.addEventListener("visibilitychange", sync);
    return () => {
      cancelAnimationFrame(frame);
      resize.disconnect();
      visibility.disconnect();
      document.removeEventListener("visibilitychange", sync);
    };
  }, [enabled]);

  return <div ref={band} className={styles.marquee} aria-hidden="true">
    {[0, 1].map((row) => <div key={row} className={styles.marqueeRow}>
      <div className={styles.marqueeTrack} data-marquee-track>
        {[0, 1].map((copy) => <div key={copy} className={styles.marqueeGroup}>
          {trackNames.map((name) => <span key={name}>{name}<b>✳</b></span>)}
        </div>)}
      </div>
    </div>)}
  </div>;
}

export function RecordEffects({ children }) {
  const enabled = useContext(MotionContext);
  const frame = useRef(null);
  const canvas = useRef(null);

  useEffect(() => {
    if (!enabled || !window.matchMedia(finePointer).matches) return;
    const surface = frame.current;
    const layer = canvas.current;
    const context = layer.getContext("2d");
    if (!context) return;
    let raf = 0;
    let pointer = null;
    let points = [];
    let width = 0;
    let height = 0;

    function draw() {
      context.clearRect(0, 0, width, height);
      let unsettled = false;
      for (const point of points) {
        const dx = point.x - (pointer?.x ?? -1000);
        const dy = point.y - (pointer?.y ?? -1000);
        const distance = Math.hypot(dx, dy);
        const push = Math.max(0, 1 - distance / 84) * 27 / Math.max(distance, 1);
        const targetX = dx * push;
        const targetY = dy * push;
        point.offsetX += (targetX - point.offsetX) * .2;
        point.offsetY += (targetY - point.offsetY) * .2;
        unsettled ||= Math.abs(targetX - point.offsetX) + Math.abs(targetY - point.offsetY) > .3;
        context.fillStyle = point.bright ? "#dceba0" : "#b8a8cf";
        context.globalAlpha = point.bright ? .65 : .26;
        context.fillRect(point.x + point.offsetX, point.y + point.offsetY, point.bright ? 2 : 1, point.bright ? 2 : 1);
      }
      raf = unsettled ? requestAnimationFrame(draw) : 0;
    }

    function schedule() {
      if (!raf) raf = requestAnimationFrame(draw);
    }

    const size = new ResizeObserver(([entry]) => {
      width = entry.contentRect.width;
      height = entry.contentRect.height;
      const density = Math.min(window.devicePixelRatio || 1, 1.5);
      layer.width = Math.round(width * density);
      layer.height = Math.round(height * density);
      context.setTransform(density, 0, 0, density, 0, 0);
      points = Array.from({ length: 136 }, (_, index) => {
        const angle = index * 2.399963;
        const radius = .43 + ((index * 19) % 13) / 150;
        return {
          x: width * (.5 + Math.cos(angle) * radius * .9),
          y: height * (.5 + Math.sin(angle) * radius * .96),
          offsetX: 0, offsetY: 0, bright: index % 8 === 0,
        };
      });
      schedule();
    });

    function move(event) {
      const rect = surface.getBoundingClientRect();
      pointer = { x: event.clientX - rect.left, y: event.clientY - rect.top };
      surface.style.setProperty("--light-x", `${(pointer.x / rect.width - .5) * 28}px`);
      surface.style.setProperty("--light-y", `${(pointer.y / rect.height - .5) * 22}px`);
      schedule();
    }

    function leave() {
      pointer = null;
      surface.style.removeProperty("--light-x");
      surface.style.removeProperty("--light-y");
      schedule();
    }

    size.observe(surface);
    surface.addEventListener("pointermove", move, { passive: true });
    surface.addEventListener("pointerleave", leave);
    return () => {
      size.disconnect();
      cancelAnimationFrame(raf);
      context.clearRect(0, 0, width, height);
      surface.removeEventListener("pointermove", move);
      surface.removeEventListener("pointerleave", leave);
      surface.style.removeProperty("--light-x");
      surface.style.removeProperty("--light-y");
    };
  }, [enabled]);

  return <div className={styles.recordSurface} ref={frame}>
    {children}
    <div className={styles.shine} />
    <canvas className={styles.particles} aria-hidden="true" ref={canvas} />
  </div>;
}

const glyphs = {
  V: ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
  Y: ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
  B: ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
  E: ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
};

export function DotMatrix() {
  return <svg className={styles.dotMatrix} viewBox="0 0 95 28" aria-hidden="true">
    {Object.values(glyphs).map((rows, column) => rows.map((row, y) => Array.from(row, (filled, x) =>
      <circle key={`${column}-${y}-${x}`} cx={2 + column * 24 + x * 4} cy={2 + y * 4}
        r={filled === "1" ? 1.65 : .85} className={filled === "1" ? styles.litDot : styles.dimDot}
        style={{ "--dot-delay": `${(column * 5 + x) * 32}ms` }} />)))}
  </svg>;
}

export function MorphDisplay({ children }) {
  const enabled = useContext(MotionContext);
  const surface = useRef(null);

  useEffect(() => {
    if (!enabled) return;
    const node = surface.current;
    const observer = new IntersectionObserver(([entry]) => {
      node.dataset.inView = String(entry.isIntersecting);
    }, { threshold: .35 });
    observer.observe(node);
    return () => {
      observer.disconnect();
      delete node.dataset.inView;
    };
  }, [enabled]);

  return <div aria-hidden="true" className={styles.workflowDisplay} ref={surface}>{children}</div>;
}

export function RepelWordmark() {
  const enabled = useContext(MotionContext);
  const mark = useRef(null);

  function move(event) {
    if (!enabled || event.pointerType !== "mouse") return;
    const target = mark.current;
    const bounds = target.getBoundingClientRect();
    const x = (event.clientX - bounds.left) / bounds.width;
    Array.from(target.children).forEach((letter, index) => {
      const delta = (index + .5) / target.children.length - x;
      const distance = Math.abs(delta);
      letter.style.setProperty("--letter-x", `${Math.sign(delta) * Math.max(0, .36 - distance) * 42}px`);
      letter.style.setProperty("--letter-y", `${-Math.max(0, .4 - distance) * 23}px`);
    });
  }

  function leave() {
    Array.from(mark.current.children).forEach((letter) => {
      letter.style.removeProperty("--letter-x");
      letter.style.removeProperty("--letter-y");
    });
  }

  return <span aria-hidden="true" className={styles.endWordmark} ref={mark} onPointerMove={move} onPointerLeave={leave}>
    {Array.from("vybe.", (letter, index) => <span key={index}>{letter}</span>)}
  </span>;
}
