import { motion } from "motion/react";
import { useState } from "react";

import type { ApproxRange, Confirmation, Ingredient } from "../../api/types";
import { Button } from "../../components/Button";
import { formatRange } from "../../lib/format";
import styles from "./ConfirmEditor.module.css";

const UNITS = ["tsp", "tbsp", "cup", "katori", "glass", "pinch", "handful", "g", "kg", "ml", "l", "piece", "clove", "inch", "sprig", "leaf"];

interface Props {
  ingredient: Ingredient;
  confirmation: Confirmation | undefined;
  busy: boolean;
  onConfirm: (c: Confirmation) => void;
  onClear: () => void;
  onClose: () => void;
}

/** Inline panel to accept the suggested amount or write the real one. */
export function ConfirmEditor({ ingredient, confirmation, busy, onConfirm, onClear, onClose }: Props) {
  const q = ingredient.quantity;
  const start: ApproxRange | null = confirmation?.approx ?? q.approx;
  const [min, setMin] = useState(start ? String(start.min) : "");
  const [max, setMax] = useState(start ? String(start.max) : "");
  const [unit, setUnit] = useState(start?.unit ?? "tsp");
  const [note, setNote] = useState(confirmation?.approx ? "" : (confirmation?.text ?? ""));
  const [error, setError] = useState<string | null>(null);
  const units = UNITS.includes(unit) ? UNITS : [unit, ...UNITS];

  function saveOwn() {
    if (min.trim() === "") {
      if (!note.trim()) return setError("Write an amount, in numbers or in words.");
      return onConfirm({ text: note.trim(), approx: null });
    }
    const lo = Number(min);
    const hi = max.trim() === "" ? lo : Number(max);
    if (!Number.isFinite(lo) || !Number.isFinite(hi) || lo < 0 || hi < 0) return setError("Amounts must be numbers, like 1 or 0.5.");
    if (hi < lo) return setError("The second amount should be the larger one.");
    setError(null);
    const approx = { min: lo, max: hi, unit };
    onConfirm({ text: note.trim() || formatRange(approx), approx });
  }

  return (
    <motion.div
      className={styles.editor}
      initial={{ height: 0, opacity: 0 }}
      animate={{ height: "auto", opacity: 1 }}
      exit={{ height: 0, opacity: 0 }}
      transition={{ duration: 0.22 }}
    >
      <div className={styles.inner}>
        {q.text ? (
          <p className={styles.said}>
            They said <q>{q.text}</q>
          </p>
        ) : (
          <p className={styles.said}>No amount was said for this.</p>
        )}
        {q.approx && !confirmation ? (
          <div className={styles.guess}>
            <span>
              Our guess: <strong>{formatRange(q.approx)}</strong>
            </span>
            {q.assumption ? <small>{q.assumption}</small> : null}
            <Button size="small" variant="primary" icon="check" busy={busy} onClick={() => onConfirm({ text: q.text, approx: q.approx })}>
              Yes, that's right
            </Button>
          </div>
        ) : null}
        {q.text && !q.approx && !confirmation ? (
          <div className={styles.guess}>
            {q.assumption ? <small>{q.assumption}</small> : null}
            <Button size="small" variant="primary" icon="check" busy={busy} onClick={() => onConfirm({ text: q.text, approx: null })}>
              Keep it as “{q.text}”
            </Button>
          </div>
        ) : null}

        <fieldset className={styles.own} disabled={busy}>
          <legend>{q.approx && !confirmation ? "Or write the real amount" : "Write the amount"}</legend>
          <div className={styles.fields}>
            <input inputMode="decimal" aria-label="From" value={min} onChange={(e) => setMin(e.target.value)} className={styles.num} />
            <span aria-hidden>to</span>
            <input inputMode="decimal" aria-label="To (optional)" value={max} onChange={(e) => setMax(e.target.value)} className={styles.num} />
            <select aria-label="Unit" value={unit} onChange={(e) => setUnit(e.target.value)} className={styles.unit}>
              {units.map((u) => (
                <option key={u} value={u}>{u}</option>
              ))}
            </select>
          </div>
          <input
            className={styles.note}
            placeholder="Or in words: 'one heaped katori', 'till it covers the dal'…"
            value={note}
            maxLength={80}
            onChange={(e) => setNote(e.target.value)}
            aria-label="Amount in words"
          />
          {error ? <p className={styles.error} role="alert">{error}</p> : null}
          <div className={styles.buttons}>
            {confirmation ? (
              <Button size="small" variant="ghost" onClick={onClear}>
                Undo confirmation
              </Button>
            ) : null}
            <Button size="small" variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button size="small" variant="secondary" busy={busy} onClick={saveOwn}>
              Save this amount
            </Button>
          </div>
        </fieldset>
      </div>
    </motion.div>
  );
}
