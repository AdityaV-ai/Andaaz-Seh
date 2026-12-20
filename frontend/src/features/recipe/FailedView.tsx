import { useState } from "react";
import { useNavigate } from "react-router";

import { ApiError, api } from "../../api/client";
import type { RecipeView } from "../../api/types";
import { Button } from "../../components/Button";
import { Icon } from "../../components/Icon";
import { Paper } from "../../components/Paper";
import { useToast } from "../../components/Toast";
import { saveDraft } from "../new/WritePanel";
import styles from "./FailedView.module.css";

export function FailedView({ recipe, onChange }: { recipe: RecipeView; onChange: (r: RecipeView) => void }) {
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const navigate = useNavigate();
  const typed = recipe.source === "text";

  async function retry() {
    setBusy(true);
    try {
      onChange(await api.retry(recipe.recipe_id));
    } catch (err) {
      toast(err instanceof ApiError ? err.message : "Couldn't retry. Please try again.", "error");
    } finally {
      setBusy(false);
    }
  }

  function startOver() {
    // For typed recipes, put the text back in the editor so nothing has to be retyped.
    if (typed && recipe.transcript) saveDraft(recipe.transcript, recipe.cook_name ?? "");
    navigate(`/new?mode=${typed ? "write" : recipe.source === "video" ? "video" : "record"}`);
  }

  return (
    <Paper className={styles.page} ruled margin stain="a">
      <p className={styles.margin} aria-hidden>
        <Icon name="alert" size={22} />
      </p>
      <h1 className={styles.title}>This one didn't come out right</h1>
      <p className={styles.reason}>{recipe.error?.message ?? "Something went wrong while writing this recipe."}</p>

      <div className={styles.actions}>
        {recipe.can_retry ? (
          <Button variant="accent" icon="retry" busy={busy} onClick={retry}>
            Try again
          </Button>
        ) : null}
        <Button variant={recipe.can_retry ? "secondary" : "primary"} icon="pen" onClick={startOver}>
          {typed && recipe.transcript ? "Edit the text and try again" : "Start over"}
        </Button>
      </div>

      {recipe.transcript ? (
        <details className={styles.transcript}>
          <summary>{typed ? "What you wrote" : recipe.source === "video" ? "What we read from the video" : "What we heard"}</summary>
          <p>{recipe.transcript}</p>
        </details>
      ) : null}
      <p className={styles.code}>Reference: {recipe.error?.code ?? "UNKNOWN"} · {recipe.recipe_id}</p>
    </Paper>
  );
}
