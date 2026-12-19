import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import styles from "./Typewriter.module.css";

const prefersReducedMotion = () =>
  typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * Types `target` out character by character. When `target` grows (a live transcript getting longer),
 * it continues from where it was; if it changes completely, it starts again.
 */
export function useTypewriter(target: string, charsPerSecond = 45): string {
  const [shown, setShown] = useState(() => (prefersReducedMotion() ? target : ""));
  const shownRef = useRef(shown);
  shownRef.current = shown;

  useEffect(() => {
    if (prefersReducedMotion()) {
      setShown(target);
      return;
    }
    let from = target.startsWith(shownRef.current) ? shownRef.current.length : 0;
    if (from === 0) setShown("");
    if (from >= target.length) return;
    // Long backlogs (a big chunk arriving at once) speed up so we never fall far behind.
    const backlog = target.length - from;
    const cps = Math.max(charsPerSecond, backlog / 4);
    let raf = 0;
    let last = performance.now();
    let carry = 0;
    const step = (now: number) => {
      carry += ((now - last) / 1000) * cps;
      last = now;
      const add = Math.floor(carry);
      if (add > 0) {
        carry -= add;
        from = Math.min(target.length, from + add);
        setShown(target.slice(0, from));
      }
      if (from < target.length) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [target, charsPerSecond]);

  return shown;
}

export function Caret({ active = true }: { active?: boolean }) {
  return active ? <span className={styles.caret} aria-hidden /> : null;
}

/** Live text that types itself out, with a blinking caret while more is expected. */
export function TypedText({ text, typing, className, onDone }: {
  text: string; typing: boolean; className?: string; onDone?: () => void;
}) {
  const shown = useTypewriter(text);
  const done = shown.length >= text.length;
  const box = useRef<HTMLParagraphElement>(null);
  // Follow the newest words, unless the reader has scrolled up to re-read.
  useEffect(() => {
    const el = box.current;
    if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 60) el.scrollTop = el.scrollHeight;
  }, [shown]);
  const doneRef = useRef(onDone);
  doneRef.current = onDone;
  useEffect(() => {
    if (done && !typing && text) doneRef.current?.();
  }, [done, typing, text]);
  return (
    <p className={className} ref={box}>
      {shown}
      <Caret active={typing || !done} />
    </p>
  );
}

/* ------------------------------------------------------------------------------------------------
 * Timed reveal: a whole page of lines typed one after another (the finished recipe being written).
 * ---------------------------------------------------------------------------------------------- */

interface RevealContextValue {
  active: boolean;
  startedAt: number;
  cps: number;
  offsets: Map<string, number>;
  skipped: boolean;
}

const RevealContext = createContext<RevealContextValue>({
  active: false, startedAt: 0, cps: 1, offsets: new Map(), skipped: true,
});

interface RevealProviderProps {
  /** Lines in reading order: [key, text]. */
  lines: [string, string][];
  enabled: boolean;
  /** Longest the whole reveal may take. */
  maxSeconds?: number;
  children: ReactNode;
}

export function RevealProvider({ lines, enabled, maxSeconds = 9, children }: RevealProviderProps) {
  const [skipped, setSkipped] = useState(!enabled || prefersReducedMotion());
  const [startedAt] = useState(() => performance.now());
  const value = useMemo(() => {
    const total = lines.reduce((n, [, t]) => n + t.length, 0) || 1;
    const cps = Math.max(70, total / maxSeconds);
    const offsets = new Map<string, number>();
    let at = 250;
    for (const [key, text] of lines) {
      offsets.set(key, at);
      at += (text.length / cps) * 1000 + 60;
    }
    return { active: !skipped, startedAt, cps, offsets, skipped, totalMs: at };
  }, [lines, maxSeconds, skipped, startedAt]);

  useEffect(() => {
    if (skipped) return;
    const t = window.setTimeout(() => setSkipped(true), value.totalMs + 200);
    return () => window.clearTimeout(t);
  }, [skipped, value.totalMs]);

  return (
    <RevealContext.Provider value={value}>
      {children}
      {!skipped ? (
        <button type="button" className={`${styles.skip} no-print`} onClick={() => setSkipped(true)}>
          Skip the writing
        </button>
      ) : null}
    </RevealContext.Provider>
  );
}

export type RevealPhase = "hidden" | "typing" | "done";

/** One line of the reveal: renders the visible part of `text` and reports its phase. */
export function useRevealLine(key: string, text: string): { shown: string; phase: RevealPhase } {
  const ctx = useContext(RevealContext);
  const offset = ctx.offsets.get(key);
  const [now, setNow] = useState(() => performance.now());

  const active = ctx.active && offset !== undefined;
  useEffect(() => {
    if (!active) return;
    let raf = 0;
    const tick = (t: number) => {
      setNow(t);
      const elapsed = t - ctx.startedAt - (offset ?? 0);
      if (elapsed * (ctx.cps / 1000) < text.length) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [active, ctx.startedAt, ctx.cps, offset, text.length]);

  if (!active) return { shown: text, phase: "done" };
  const elapsed = now - ctx.startedAt - (offset ?? 0);
  if (elapsed <= 0) return { shown: "", phase: "hidden" };
  const count = Math.floor(elapsed * (ctx.cps / 1000));
  if (count >= text.length) return { shown: text, phase: "done" };
  return { shown: text.slice(0, count), phase: "typing" };
}

/** Text typed as part of the page reveal, with a caret while it's being written. */
export function RevealText({ id, text }: { id: string; text: string }) {
  const { shown, phase } = useRevealLine(id, text);
  return (
    <>
      <span aria-hidden={phase !== "done"}>{shown}</span>
      {phase !== "done" ? <span className="visually-hidden">{text}</span> : null}
      <Caret active={phase === "typing"} />
    </>
  );
}
