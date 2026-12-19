import { AnimatePresence, motion } from "motion/react";
import { useState, type ReactNode } from "react";

import { RevealText, useRevealLine } from "../../components/Typewriter";

import type { Confirmation, Ingredient } from "../../api/types";
import { Icon } from "../../components/Icon";
import { Stamp } from "../../components/Stamp";
import { inkLine } from "../../design/motion";
import { amountFor } from "../../lib/format";
import { ConfirmEditor } from "./ConfirmEditor";
import styles from "./ReadyView.module.css";

interface Props {
  ingredients: Ingredient[];
  confirmations: Record<string, Confirmation>;
  showSources: boolean;
  savingId: string | null;
  justConfirmed: string | null;
  /** Visitors who don't own a shared recipe can read amounts but not confirm them. */
  readOnly?: boolean;
  onConfirm: (id: string, c: Confirmation) => Promise<boolean>;
  onClear: (id: string) => Promise<boolean>;
}

export function IngredientList({ ingredients, confirmations, showSources, savingId, justConfirmed, readOnly = false, onConfirm, onClear }: Props) {
  const [open, setOpen] = useState<string | null>(null);

  if (!ingredients.length) {
    return <p className={styles.empty}>No ingredients were named in what was said.</p>;
  }

  return (
    <ul className={styles.ingredients}>
      {ingredients.map((ing, i) => {
        const amount = amountFor(ing, confirmations[ing.id]);
        const isOpen = open === ing.id;
        return (
          <IngredientRow key={ing.id} id={ing.id} index={i}>
            <div className={styles.ingredientLine}>
              <button
                type="button"
                className={`${styles.chip} ${styles[amount.state]}`}
                onClick={() => !readOnly && setOpen(isOpen ? null : ing.id)}
                disabled={readOnly}
                aria-expanded={isOpen}
                aria-label={`${ing.name}: ${amount.label}. ${amount.state === "assumed" || amount.state === "missing" ? "Needs confirming." : ""}${readOnly ? "" : " Edit amount"}`}
              >
                {amount.label}
                {amount.state === "assumed" || amount.state === "missing" ? <span className={styles.q} aria-hidden>?</span> : null}
              </button>
              <span className={styles.ingredientName}>
                <RevealText id={`ing-${ing.id}`} text={ing.name} />
              </span>
              {amount.state === "confirmed" ? (
                <Stamp tone="green" pressed={justConfirmed === ing.id} rotate={-6} className={styles.pakka}>
                  Pakka
                </Stamp>
              ) : null}
            </div>
            {amount.spoken && amount.state !== "confirmed" ? <span className={styles.spoken}>said “{amount.spoken}”</span> : null}
            {showSources ? <SourceQuote quote={ing.source_quote} verified={ing.quote_verified} /> : null}
            <AnimatePresence initial={false}>
              {isOpen ? (
                <ConfirmEditor
                  key="editor"
                  ingredient={ing}
                  confirmation={confirmations[ing.id]}
                  busy={savingId === ing.id}
                  onClose={() => setOpen(null)}
                  onConfirm={async (c) => {
                    if (await onConfirm(ing.id, c)) setOpen(null);
                  }}
                  onClear={async () => {
                    if (await onClear(ing.id)) setOpen(null);
                  }}
                />
              ) : null}
            </AnimatePresence>
          </IngredientRow>
        );
      })}
    </ul>
  );
}

/** A row that stays invisible until the page reveal reaches it, then fades in as its name is typed. */
function IngredientRow({ id, index, children }: { id: string; index: number; children: ReactNode }) {
  const { phase } = useRevealLine(`ing-${id}`, "");
  return (
    <motion.li
      className={styles.ingredient}
      variants={inkLine}
      custom={index}
      style={phase === "hidden" ? { visibility: "hidden" } : undefined}
    >
      {children}
    </motion.li>
  );
}

export function SourceQuote({ quote, verified }: { quote: string; verified: boolean }) {
  return (
    <span className={`${styles.source} ${verified ? "" : styles.unverified}`}>
      {verified ? <Icon name="quote" size={14} /> : <Icon name="alert" size={14} title="These exact words weren't found in the transcript" />}
      <span>{quote}</span>
    </span>
  );
}
