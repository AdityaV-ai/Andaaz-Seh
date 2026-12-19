import { AnimatePresence, motion } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router";

import { Button, LinkButton } from "../../components/Button";
import { CueIcon, cueLabel } from "../../components/CueIcon";
import { Icon } from "../../components/Icon";
import { Paper } from "../../components/Paper";
import { useToast } from "../../components/Toast";
import { amountFor, formatDuration } from "../../lib/format";
import { parseDurationSeconds, useTimers } from "../../lib/timers";
import { useRecipe } from "../../lib/useRecipe";
import { useWakeLock } from "../../lib/useWakeLock";
import styles from "./CookMode.module.css";

/** Ingredients ticked off while cooking; kept for this browser session only. */
function useTickedIngredients(recipeId: string): [Set<string>, (s: Set<string>) => void] {
  const key = `andaaz.cook.${recipeId}`;
  const [ticked, setState] = useState<Set<string>>(() => {
    try {
      return new Set(JSON.parse(sessionStorage.getItem(key) ?? "[]") as string[]);
    } catch {
      return new Set();
    }
  });
  const set = (next: Set<string>) => {
    setState(next);
    try {
      sessionStorage.setItem(key, JSON.stringify([...next]));
    } catch {
      // storage blocked: ticks just won't survive a reload
    }
  };
  return [ticked, set];
}

/** One step at a time, big type, keyboard and swipe navigation, screen kept awake. */
export function CookMode() {
  const { id = "" } = useParams();
  const { state } = useRecipe(id);
  const [index, setIndex] = useState(0);
  const [direction, setDirection] = useState(1);
  const [showIngredients, setShowIngredients] = useState(false);
  const [showSource, setShowSource] = useState(false);
  const touchStart = useRef<number | null>(null);
  const toast = useToast();
  const timers = useTimers((t) => toast(`${t.label} timer is done.`, "success"));
  const [ticked, setTicked] = useTickedIngredients(id);

  const recipe = state.status === "loaded" && state.recipe.status === "READY" ? state.recipe : null;
  const steps = recipe?.recipe?.steps ?? [];
  const total = steps.length;
  useWakeLock(!!recipe);
  useEffect(() => {
    if (!recipe) return;
    document.title = `Cooking ${recipe.title ?? "a recipe"} · Andaaz Se`;
    return () => {
      document.title = "Andaaz Se · Recipes the way they were told";
    };
  }, [recipe]);

  const go = useCallback(
    (delta: number) => {
      setIndex((i) => {
        const next = Math.min(Math.max(i + delta, 0), Math.max(total - 1, 0));
        if (next !== i) setDirection(delta);
        return next;
      });
      setShowSource(false);
    },
    [total],
  );

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") return setShowIngredients(false);
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      if (e.key === "ArrowRight" || e.key === " " || e.key === "PageDown") (e.preventDefault(), go(1));
      if (e.key === "ArrowLeft" || e.key === "PageUp") (e.preventDefault(), go(-1));
      if (e.key.toLowerCase() === "i") setShowIngredients((v) => !v);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go]);

  if (state.status === "loading") return <p className={styles.loading}>Opening the recipe…</p>;
  if (!recipe) {
    return (
      <Paper className={styles.missing} ruled>
        <p>{state.status === "loaded" ? "This recipe isn't ready to cook from yet." : "We couldn't open this recipe."}</p>
        <LinkButton to={`/r/${id}`} variant="primary" icon="arrowLeft">Back to the recipe</LinkButton>
      </Paper>
    );
  }

  const step = steps[index];
  const r = recipe.recipe!;
  const stepSeconds = parseDurationSeconds(step?.duration_hint);

  return (
    <div
      className={styles.cook}
      onTouchStart={(e) => (touchStart.current = e.touches[0]?.clientX ?? null)}
      onTouchEnd={(e) => {
        const start = touchStart.current;
        const end = e.changedTouches[0]?.clientX;
        touchStart.current = null;
        if (start == null || end == null || Math.abs(end - start) < 60) return;
        go(end < start ? 1 : -1);
      }}
    >
      <header className={styles.bar}>
        <Link to={`/r/${id}`} className={styles.back} aria-label="Leave cook mode">
          <Icon name="close" size={22} />
        </Link>
        <span className={styles.dish}>{recipe.title ?? "Cook mode"}</span>
        <Button variant="onTableGhost" size="small" icon="list" onClick={() => setShowIngredients((v) => !v)} aria-expanded={showIngredients}>
          Ingredients{ticked.size ? ` ${ticked.size}/${r.ingredients.length}` : ""}
        </Button>
      </header>

      {timers.timers.length ? (
        <div className={styles.timers} role="status" aria-live="polite">
          {timers.timers.map((t) => (
            <div key={t.id} className={`${styles.timer} ${t.done ? styles.timerDone : ""}`}>
              <Icon name="clock" size={16} />
              <span className={styles.timerLabel}>{t.label}</span>
              <span className={styles.timerTime}>{t.done ? "Done!" : formatDuration(Math.ceil(timers.left(t)))}</span>
              {!t.done ? (
                <button type="button" onClick={() => timers.toggle(t.id)} className={styles.timerBtn}>
                  {t.endsAt ? "Pause" : "Resume"}
                </button>
              ) : null}
              <button type="button" onClick={() => timers.remove(t.id)} className={styles.timerBtn} aria-label={`Clear ${t.label} timer`}>
                <Icon name="close" size={14} />
              </button>
            </div>
          ))}
        </div>
      ) : null}

      {total === 0 ? (
        <Paper className={styles.missing} ruled>
          <p>This recipe has no steps to cook from.</p>
        </Paper>
      ) : (
        <div className={styles.stage}>
          <AnimatePresence mode="popLayout" custom={direction} initial={false}>
            <motion.div
              key={step!.id}
              custom={direction}
              initial={{ opacity: 0, x: direction * 60, rotate: direction * 1.5 }}
              animate={{ opacity: 1, x: 0, rotate: 0 }}
              exit={{ opacity: 0, x: direction * -60, rotate: direction * -1.5 }}
              transition={{ duration: 0.32, ease: [0.22, 0.8, 0.24, 1] }}
              className={styles.cardWrap}
            >
              <Paper className={styles.card} ruled margin stain={index % 2 ? "a" : "b"}>
                <p className={styles.count}>
                  Step {index + 1} <span>of {total}</span>
                </p>
                <p className={styles.instruction} aria-live="polite">{step!.instruction}</p>
                {step!.cue ? (
                  <div className={styles.cue}>
                    <CueIcon type={step!.cue.type} size={30} />
                    <div>
                      <small>{cueLabel(step!.cue.type)}</small>
                      <p>{step!.cue.text}</p>
                    </div>
                  </div>
                ) : null}
                {step!.duration_hint ? (
                  <div className={styles.durationRow}>
                    <p className={styles.duration}>
                      <Icon name="clock" size={22} /> {step!.duration_hint}
                    </p>
                    {stepSeconds ? (
                      <Button
                        variant="secondary"
                        size="small"
                        icon="clock"
                        onClick={() => timers.start(step!.id, `Step ${index + 1}`, stepSeconds)}
                      >
                        {timers.timers.some((t) => t.id === step!.id && !t.done) ? "Restart timer" : `Start ${formatDuration(stepSeconds)} timer`}
                      </Button>
                    ) : null}
                  </div>
                ) : null}
                <button type="button" className={styles.sourceBtn} onClick={() => setShowSource((v) => !v)} aria-expanded={showSource}>
                  {showSource ? "Hide what was said" : "What exactly was said?"}
                </button>
                {showSource ? <p className={styles.source}>“{step!.source_quote}”</p> : null}
              </Paper>
            </motion.div>
          </AnimatePresence>
        </div>
      )}

      <footer className={styles.nav}>
        <Button variant="onTableGhost" size="large" icon="arrowLeft" onClick={() => go(-1)} disabled={index === 0} aria-label="Previous step">
          Back
        </Button>
        <div className={styles.dots} aria-hidden>
          {steps.map((s, i) => (
            <span key={s.id} className={i === index ? styles.dotOn : i < index ? styles.dotDone : styles.dot} />
          ))}
        </div>
        {index < total - 1 ? (
          <Button variant="onTable" size="large" iconRight="arrowRight" onClick={() => go(1)} aria-label="Next step">
            Next
          </Button>
        ) : (
          <LinkButton to={`/r/${id}`} variant="onTable" size="large" icon="check">
            Done
          </LinkButton>
        )}
      </footer>

      <AnimatePresence>
        {showIngredients ? (
          <motion.div
            key="backdrop"
            className={styles.backdrop}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={() => setShowIngredients(false)}
            aria-hidden
          />
        ) : null}
        {showIngredients ? (
          <motion.aside
            key="drawer"
            className={styles.drawer}
            initial={{ y: "100%" }}
            animate={{ y: 0 }}
            exit={{ y: "100%" }}
            transition={{ type: "spring", stiffness: 380, damping: 36 }}
            aria-label="Ingredients"
          >
            <Paper className={styles.drawerPaper} ruled>
              <div className={styles.drawerHead}>
                <h2>Ingredients</h2>
                <button type="button" className={styles.back} onClick={() => setShowIngredients(false)} aria-label="Close ingredients">
                  <Icon name="close" size={22} />
                </button>
              </div>
              <p className={styles.drawerHint}>Tick things off as they go in.</p>
              <ul>
                {r.ingredients.map((ing) => {
                  const a = amountFor(ing, recipe.confirmations[ing.id]);
                  const done = ticked.has(ing.id);
                  return (
                    <li key={ing.id}>
                      <label className={`${styles.tick} ${done ? styles.ticked : ""}`}>
                        <input
                          type="checkbox"
                          checked={done}
                          onChange={() => {
                            const next = new Set(ticked);
                            if (done) next.delete(ing.id);
                            else next.add(ing.id);
                            setTicked(next);
                          }}
                        />
                        <span>
                          <span className={a.state === "assumed" || a.state === "missing" ? styles.amountGuess : styles.amount}>{a.label}</span> {ing.name}
                        </span>
                      </label>
                    </li>
                  );
                })}
              </ul>
            </Paper>
          </motion.aside>
        ) : null}
      </AnimatePresence>
    </div>
  );
}
