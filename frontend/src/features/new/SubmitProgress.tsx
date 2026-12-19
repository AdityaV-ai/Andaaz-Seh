import { Icon } from "../../components/Icon";
import styles from "./Panels.module.css";
import type { SubmitState } from "./useSubmitRecipe";

export function SubmitProgress({ state }: { state: SubmitState }) {
  if (state.phase === "uploading") {
    const pct = Math.round(state.progress * 100);
    return (
      <div aria-live="polite">
        <div className={styles.progress} role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="Uploading">
          <span style={{ width: `${pct}%` }} />
        </div>
        <p className={styles.status}>{pct < 100 ? `Sending the recording… ${pct}%` : "Sent. Opening your recipe…"}</p>
      </div>
    );
  }
  if (state.phase === "error") {
    return (
      <p className={styles.error} role="alert">
        <Icon name="alert" size={18} /> {state.message}
      </p>
    );
  }
  return null;
}
