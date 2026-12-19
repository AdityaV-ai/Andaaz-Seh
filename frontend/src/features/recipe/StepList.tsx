import { AnimatePresence, motion } from "motion/react";

import type { Step } from "../../api/types";
import { CueIcon, cueLabel } from "../../components/CueIcon";
import { Icon } from "../../components/Icon";
import { Caret, useRevealLine } from "../../components/Typewriter";
import { inkLine } from "../../design/motion";
import { SourceQuote } from "./IngredientList";
import styles from "./ReadyView.module.css";

export function StepList({ steps, showSources, offset = 0 }: { steps: Step[]; showSources: boolean; offset?: number }) {
  if (!steps.length) {
    return <p className={styles.empty}>No cooking steps were described.</p>;
  }
  return (
    <ol className={styles.steps}>
      {steps.map((s, i) => (
        <StepItem key={s.id} step={s} index={offset + i} showSources={showSources} />
      ))}
    </ol>
  );
}

function StepItem({ step: s, index, showSources }: { step: Step; index: number; showSources: boolean }) {
  const { shown, phase } = useRevealLine(`step-${s.id}`, s.instruction);
  return (
    <motion.li
      className={styles.step}
      variants={inkLine}
      custom={index}
      style={phase === "hidden" ? { visibility: "hidden" } : undefined}
    >
      <span className={styles.stepNum} aria-hidden>{s.order}.</span>
      <div className={styles.stepBody}>
        <p className={styles.instruction}>
          {phase === "done" ? s.instruction : (
            <>
              <span aria-hidden>{shown}</span>
              <span className="visually-hidden">{s.instruction}</span>
              <Caret />
            </>
          )}
        </p>
        <AnimatePresence initial={false}>
          {phase === "done" && (s.cue || s.duration_hint) ? (
            <motion.div
              className={styles.stepMeta}
              initial={{ opacity: 0, y: -4 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.3 }}
            >
              {s.cue ? (
                <span className={`${styles.cue} ${styles[`cue_${s.cue.type}`]}`}>
                  <CueIcon type={s.cue.type} size={18} />
                  <span>
                    <span className="visually-hidden">{cueLabel(s.cue.type)}: </span>
                    {s.cue.text}
                  </span>
                </span>
              ) : null}
              {s.duration_hint ? (
                <span className={styles.duration}>
                  <Icon name="clock" size={16} /> {s.duration_hint}
                </span>
              ) : null}
            </motion.div>
          ) : null}
        </AnimatePresence>
        {showSources ? <SourceQuote quote={s.source_quote} verified={s.quote_verified} /> : null}
      </div>
    </motion.li>
  );
}
