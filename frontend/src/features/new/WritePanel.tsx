import { useEffect, useState } from "react";

import type { AppConfig } from "../../api/types";
import { Button } from "../../components/Button";
import styles from "./Panels.module.css";
import { SubmitProgress } from "./SubmitProgress";
import { useSubmitRecipe } from "./useSubmitRecipe";

const EXAMPLE = `Aaj hum aloo gobhi banayenge, chaar logon ke liye. Iske liye humein chahiye do aloo, ek gobhi, do pyaaz, thoda sa namak aur chutki bhar haldi.
Sabse pehle kadhai mein do chammach tel garam karo. Phir jeera daalo aur jab jeera chatakne lage tab pyaaz daal do.
Pyaaz ko sunehra hone tak bhuno, lagbhag paanch minute. Uske baad haldi, lal mirch aur namak swaad anusaar daalo.
Ab aloo gobhi daal ke dhak do aur dus minute pakao jab tak aloo naram na ho jaye. Last mein hara dhania daal ke garam garam serve karo.`;

const DRAFT_KEY = "andaaz.draft.v1";

/** Put text into the "Write" editor (used to bring a failed recipe back for editing). */
export function saveDraft(text: string, cook: string): void {
  try {
    localStorage.setItem(DRAFT_KEY, JSON.stringify({ text, cook }));
  } catch {
    // storage unavailable
  }
}

function loadDraft(): { text: string; cook: string } {
  try {
    const d = JSON.parse(localStorage.getItem(DRAFT_KEY) ?? "{}");
    return { text: typeof d.text === "string" ? d.text : "", cook: typeof d.cook === "string" ? d.cook : "" };
  } catch {
    return { text: "", cook: "" };
  }
}

export function WritePanel({ config }: { config: AppConfig }) {
  const [initial] = useState(loadDraft);
  const [text, setText] = useState(initial.text);
  const [cook, setCook] = useState(initial.cook);
  const restored = initial.text.trim().length > 0;
  const submit = useSubmitRecipe();

  // Keep what's typed if the tab is closed or the phone locks.
  useEffect(() => {
    const t = window.setTimeout(() => {
      try {
        if (text.trim() || cook.trim()) localStorage.setItem(DRAFT_KEY, JSON.stringify({ text, cook }));
        else localStorage.removeItem(DRAFT_KEY);
      } catch {
        // storage unavailable
      }
    }, 400);
    return () => window.clearTimeout(t);
  }, [text, cook]);

  const clearDraft = () => {
    try {
      localStorage.removeItem(DRAFT_KEY);
    } catch {
      // ignore
    }
  };
  const length = text.trim().length;
  const tooShort = length < config.min_text_chars;
  const tooLong = length > config.max_text_chars;

  return (
    <form
      className={styles.stack}
      onSubmit={(e) => {
        e.preventDefault();
        if (!tooShort && !tooLong) submit.submitText(text, cook, clearDraft);
      }}
    >
      <div>
        <h2 className={styles.heading}>Write it the way it was told</h2>
        <p className={styles.hint}>
          Type or paste it in any mix of Hindi and English, even in one long breath, like a voice note. We'll separate the
          ingredients from the steps and mark every amount we had to guess.
        </p>
      </div>

      <div className={styles.field}>
        <label htmlFor="cook">From the kitchen of</label>
        <input id="cook" className={styles.input} value={cook} onChange={(e) => setCook(e.target.value)} placeholder="Dadi, Mummy, Sharma aunty…" maxLength={80} autoComplete="off" />
      </div>

      <div className={styles.field}>
        <label htmlFor="recipe-text">The recipe</label>
        <textarea
          id="recipe-text"
          className={styles.textarea}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Pehle tel garam karo, phir jeera daalo…"
          maxLength={config.max_text_chars + 500}
        />
        <div className={`${styles.row} ${styles.spread}`}>
          {text.trim() ? (
            <button type="button" className={styles.linkish} onClick={() => (setText(""), setCook(""))}>
              {restored && text === initial.text ? "Draft restored · clear it" : "Clear"}
            </button>
          ) : (
            <button type="button" className={styles.linkish} onClick={() => setText(EXAMPLE)}>
              Fill in an example to try
            </button>
          )}
          <span className={`${styles.counter} ${tooShort && length > 0 ? styles.counterLow : ""}`} aria-live="polite">
            {tooShort ? `${config.min_text_chars - length} more characters needed` : tooLong ? "Too long for one recipe" : `${length.toLocaleString()} characters`}
          </span>
        </div>
      </div>

      <div className={styles.row} style={{ justifyContent: "flex-end" }}>
        <Button type="submit" variant="accent" iconRight="arrowRight" disabled={tooShort || tooLong} busy={submit.busy}>
          Write my recipe
        </Button>
      </div>
      <SubmitProgress state={submit.state} />
    </form>
  );
}
