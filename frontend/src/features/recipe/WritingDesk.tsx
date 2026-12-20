import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Fragment, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import type { RecipeView } from "../../api/types";
import { Button } from "../../components/Button";
import { Paper } from "../../components/Paper";
import { TypedText } from "../../components/Typewriter";
import { amountFor, formatDuration } from "../../lib/format";
import { findQuotes, splitTranscript } from "../../lib/transcript";
import styles from "./WritingDesk.module.css";

/** Pause between two lines being written on the card, in ms. */
const LINE_MS = 430;
const MAX_INGREDIENTS = 14;
const MAX_STEPS = 3;

interface Props {
  recipe: RecipeView;
  /** True when we're holding a finished recipe on screen to show how it was written. */
  holding?: boolean;
  /** Called once the writing has played out (or been skipped). */
  onDone?: () => void;
}

/**
 * The recipe being written: on the left, the words as they were said (typed live while we listen);
 * on the right, a recipe card. When the recipe is ready, each line is written onto the card while the
 * words it came from are marked in the transcript, in the order the cook said them.
 */
export function WritingDesk({ recipe, holding = false, onDone }: Props) {
  const reduce = useReducedMotion();
  const ready = recipe.status === "READY";
  const text = recipe.transcript ?? "";
  const listening = !ready && (recipe.status === "UPLOADING" || recipe.status === "TRANSCRIBING");
  const [typed, setTyped] = useState(false);
  const elapsed = useElapsed(recipe.created_at);

  // The lines that will be written on the card, in order.
  const lines = useMemo(() => {
    const r = recipe.recipe;
    if (!r) return [];
    const ings = r.ingredients.slice(0, MAX_INGREDIENTS).map((i) => ({
      key: `ing-${i.id}`, kind: "ingredient" as const, text: i.name, amount: amountFor(i, recipe.confirmations[i.id]), quote: i.source_quote,
    }));
    const steps = r.steps.slice(0, MAX_STEPS).map((s) => ({
      key: `step-${s.id}`, kind: "step" as const, text: s.instruction, amount: null, quote: s.source_quote,
    }));
    return [...ings, ...steps];
    // Written once; later edits to the recipe don't replay the writing.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [Boolean(recipe.recipe)]);

  // How many card lines have been written so far.
  const [written, setWritten] = useState(0);
  const playing = ready && holding && typed && !reduce;
  const finished = ready && (!holding || reduce || written >= lines.length);

  useEffect(() => {
    if (!playing || written >= lines.length) return;
    const t = window.setTimeout(() => setWritten((n) => n + 1), written === 0 ? 500 : LINE_MS);
    return () => window.clearTimeout(t);
  }, [playing, written, lines.length]);

  const doneRef = useRef(onDone);
  doneRef.current = onDone;
  const [skipped, setSkipped] = useState(false);
  useEffect(() => {
    if (!ready || !holding) return;
    if (skipped || reduce || (typed && written >= lines.length)) {
      const t = window.setTimeout(() => doneRef.current?.(), skipped || reduce ? 0 : 1300);
      return () => window.clearTimeout(t);
    }
  }, [ready, holding, skipped, reduce, typed, written, lines.length]);

  const shownLines = finished ? lines : lines.slice(0, written);
  const current = playing && written > 0 && written <= lines.length ? lines[written - 1]!.key : null;
  const r = recipe.recipe;
  const moreIngredients = r ? Math.max(0, r.ingredients.length - MAX_INGREDIENTS) : 0;
  const moreSteps = r ? Math.max(0, r.steps.length - MAX_STEPS) : 0;
  const sourceWord = recipe.source === "video" ? "the video" : recipe.source === "text" ? "your text" : "the recording";

  const headline = ready
    ? finished ? "Your recipe is written" : "Writing it into the book"
    : listening
      ? recipe.source === "video" ? "Reading the video" : "Listening"
      : "Picking out what matters";

  return (
    <motion.section
      className={styles.desk}
      aria-busy={!finished}
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -18, scale: 0.985, transition: { duration: 0.35, ease: [0.4, 0, 1, 1] } }}
      transition={{ duration: 0.5, ease: [0.22, 0.8, 0.24, 1] }}
    >
      <header className={styles.head}>
        <AnimatePresence mode="wait" initial={false}>
          <motion.h1
            key={headline}
            className={styles.headline}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.28 }}
          >
            {headline}
          </motion.h1>
        </AnimatePresence>
        <Progress recipe={recipe} finished={finished} />
      </header>

      <div className={styles.grid}>
        {/* ---------- What was said ---------- */}
        <Paper as="section" className={styles.heard} aria-label={`What ${sourceWord} says`}>
          <h2 className={styles.label}>
            {listening ? <span className={styles.liveDot} aria-hidden /> : null}
            {recipe.source === "video" ? "From the video" : recipe.source === "text" ? "What you wrote" : listening ? "What we're hearing" : "What was said"}
          </h2>
          {!text ? (
            <p className={styles.placeholder}>
              {recipe.source === "video" ? "Fetching the captions" : "Waiting for the first words"}
              <span className={styles.dots} aria-hidden />
            </p>
          ) : !typed || !ready ? (
            <div className={recipe.status === "STRUCTURING" ? styles.reading : undefined}>
              <TypedText text={text} typing={listening} className={styles.words} onDone={() => setTyped(true)} />
            </div>
          ) : (
            <MarkedTranscript text={text} lines={lines} written={finished ? lines.length : written} current={current} />
          )}
        </Paper>

        {/* ---------- The recipe card ---------- */}
        <Paper as="section" className={styles.card} ruled margin stain="b" aria-label="The recipe card">
          <AnimatePresence mode="wait" initial={false}>
            {ready && (finished || written > 0) ? (
              <motion.h2 key="title" className={styles.cardTitle} initial={{ opacity: 0, filter: "blur(3px)" }} animate={{ opacity: 1, filter: "blur(0px)" }} transition={{ duration: 0.6 }}>
                {recipe.title ?? "A family recipe"}
              </motion.h2>
            ) : (
              <motion.div key="sketch" className={styles.titleSketch} exit={{ opacity: 0 }} aria-hidden />
            )}
          </AnimatePresence>

          <h3 className={styles.cardLabel}>Ingredients</h3>
          <ul className={styles.cardLines}>
            {shownLines.filter((l) => l.kind === "ingredient").map((l) => (
              <motion.li
                key={l.key}
                className={`${styles.cardLine} ${current === l.key ? styles.now : ""}`}
                initial={finished && !playing ? false : { clipPath: "inset(0 100% 0 0)", opacity: 0.4 }}
                animate={{ clipPath: "inset(0 0% 0 0)", opacity: 1 }}
                transition={{ duration: 0.38, ease: "easeOut" }}
              >
                <span className={`${styles.amount} ${styles[l.amount!.state]}`}>{l.amount!.label}</span>
                <span>{l.text}</span>
              </motion.li>
            ))}
            {!ready || (playing && written < lines.length && lines[written]?.kind === "ingredient") ? (
              <Sketch count={ready ? 1 : 4} />
            ) : null}
            {finished && moreIngredients ? <li className={styles.more}>and {moreIngredients} more</li> : null}
          </ul>

          <h3 className={styles.cardLabel}>Method</h3>
          <ol className={styles.cardLines}>
            {shownLines.filter((l) => l.kind === "step").map((l, i) => (
              <motion.li
                key={l.key}
                className={`${styles.cardLine} ${styles.step} ${current === l.key ? styles.now : ""}`}
                initial={finished && !playing ? false : { clipPath: "inset(0 100% 0 0)", opacity: 0.4 }}
                animate={{ clipPath: "inset(0 0% 0 0)", opacity: 1 }}
                transition={{ duration: 0.42, ease: "easeOut" }}
              >
                <span className={styles.stepNo}>{i + 1}</span>
                <span className={styles.clamp}>{l.text}</span>
              </motion.li>
            ))}
            {!ready || (playing && written < lines.length) ? <Sketch count={ready ? 1 : 3} /> : null}
            {finished && moreSteps ? <li className={styles.more}>and {moreSteps} more steps</li> : null}
          </ol>
        </Paper>
      </div>

      <footer className={styles.foot}>
        {ready && holding ? (
          finished ? (
            <Button variant="primary" iconRight="arrowRight" onClick={() => setSkipped(true)}>
              Open the recipe
            </Button>
          ) : (
            <button type="button" className={styles.skip} onClick={() => setSkipped(true)}>
              Skip to the recipe
            </button>
          )
        ) : !ready ? (
          <p className={styles.note} aria-live="polite">
            {formatDuration(elapsed)} so far.{" "}
            {recipe.source === "audio"
              ? "Listening takes about as long as the recording. You can leave; it will be in your book."
              : recipe.source === "video"
                ? "Usually under a minute. You can leave; it will be in your book."
                : "A few seconds."}
          </p>
        ) : null}
      </footer>
    </motion.section>
  );
}

/** Faint pencil lines where writing will go. */
function Sketch({ count }: { count: number }) {
  return (
    <>
      {Array.from({ length: count }, (_, i) => (
        <li key={`sketch-${i}`} className={styles.sketch} style={{ animationDelay: `${i * 0.22}s`, width: `${88 - ((i * 17) % 40)}%` }} aria-hidden />
      ))}
    </>
  );
}

interface Line {
  key: string;
  quote: string;
}

/** The transcript with the words behind each written line marked, one by one. */
function MarkedTranscript({ text, lines, written, current }: { text: string; lines: Line[]; written: number; current: string | null }) {
  const spans = useMemo(() => findQuotes(text, lines.map((l) => [l.key, l.quote])), [text, lines]);
  const order = useMemo(() => new Map(lines.map((l, i) => [l.key, i])), [lines]);
  const { translationAt } = useMemo(() => splitTranscript(text), [text]);
  const box = useRef<HTMLDivElement>(null);

  // Keep the newest mark in view inside the transcript box (without scrolling the page).
  useEffect(() => {
    const el = box.current;
    const mark = current ? el?.querySelector<HTMLElement>(`[data-key="${current}"]`) : null;
    if (!el || !mark) return;
    const top = mark.offsetTop - el.clientHeight / 2;
    el.scrollTo({ top: Math.max(0, top), behavior: "smooth" });
  }, [current]);

  // Render text as pieces: plain, marked quotes, and the translation heading.
  const pieces: ReactNode[] = [];
  let at = 0;
  const pushPlain = (from: number, to: number) => {
    if (to <= from) return;
    const chunk = text.slice(from, to);
    if (translationAt > from && translationAt <= to) {
      const header = text.lastIndexOf("English translation", translationAt);
      pieces.push(<Fragment key={`p${from}`}>{text.slice(from, header)}</Fragment>);
      pieces.push(<span key="tr" className={styles.translationHead}>English translation, to help reading</span>);
      pieces.push(<Fragment key={`p${translationAt}`}>{text.slice(translationAt, to).replace(/^\s+/, "")}</Fragment>);
    } else {
      pieces.push(<Fragment key={`p${from}`}>{chunk}</Fragment>);
    }
  };
  for (const s of spans) {
    pushPlain(at, s.start);
    const on = (order.get(s.key) ?? Infinity) < written;
    pieces.push(
      <mark key={s.key} data-key={s.key} className={`${styles.mark} ${on ? styles.markOn : ""} ${current === s.key ? styles.markNow : ""}`}>
        {text.slice(s.start, s.end)}
      </mark>,
    );
    at = s.end;
  }
  pushPlain(at, text.length);

  return (
    <div ref={box} className={styles.words}>
      {pieces}
    </div>
  );
}

const STAGES: Record<RecipeView["source"], string[]> = {
  audio: ["Listening", "Picking out what matters", "Writing it down"],
  video: ["Reading the captions", "Picking out what matters", "Writing it down"],
  text: ["Reading", "Picking out what matters", "Writing it down"],
};

function stageIndex(recipe: RecipeView): number {
  switch (recipe.status) {
    case "UPLOADING":
    case "TRANSCRIBING":
      return 0;
    case "STRUCTURING":
      return 1;
    default:
      return 2;
  }
}

/** A thin ink line that fills as the work moves along, with the three stages named under it. */
function Progress({ recipe, finished }: { recipe: RecipeView; finished: boolean }) {
  const labels = STAGES[recipe.source];
  const index = stageIndex(recipe);
  const fill = finished ? 1 : (index + 0.5) / labels.length;
  return (
    <div className={styles.progress}>
      <div className={styles.track} aria-hidden>
        <motion.div className={styles.fill} initial={false} animate={{ scaleX: fill }} transition={{ duration: 0.9, ease: [0.22, 0.8, 0.24, 1] }} />
      </div>
      <ol className={styles.stages}>
        {labels.map((label, i) => (
          <li key={label} className={i < index || finished ? styles.stageDone : i === index ? styles.stageNow : undefined} aria-current={i === index && !finished ? "step" : undefined}>
            {label}
          </li>
        ))}
      </ol>
    </div>
  );
}

function useElapsed(fromIso: string): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, []);
  return Math.max(0, (now - new Date(fromIso).getTime()) / 1000);
}
