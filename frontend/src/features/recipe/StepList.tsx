import { motion } from "motion/react";

import type { Step } from "../../api/types";
import { CueIcon, cueLabel } from "../../components/CueIcon";
import { Icon } from "../../components/Icon";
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
        <motion.li key={s.id} className={styles.step} variants={inkLine} custom={offset + i}>
          <span className={styles.stepNum} aria-hidden>{s.order}.</span>
          <div className={styles.stepBody}>
            <p className={styles.instruction}>{s.instruction}</p>
            {s.cue || s.duration_hint ? (
              <div className={styles.stepMeta}>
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
              </div>
            ) : null}
            {showSources ? <SourceQuote quote={s.source_quote} verified={s.quote_verified} /> : null}
          </div>
        </motion.li>
      ))}
    </ol>
  );
}
