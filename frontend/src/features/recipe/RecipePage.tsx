import { useEffect, useRef } from "react";
import { useParams } from "react-router";

import { Button, LinkButton } from "../../components/Button";
import { Paper } from "../../components/Paper";
import { useRecipe } from "../../lib/useRecipe";
import { FailedView } from "./FailedView";
import { ReadyView } from "./ReadyView";
import styles from "./RecipePage.module.css";
import { StatusView } from "./StatusView";

export function RecipePage() {
  const { id = "" } = useParams();
  const { state, replace, reload } = useRecipe(id);
  // Remember whether we watched this recipe being written, to play the full "writing" reveal.
  const sawProcessing = useRef(false);

  const status = state.status === "loaded" ? state.recipe.status : null;
  useEffect(() => {
    if (status && status !== "READY" && status !== "FAILED") sawProcessing.current = true;
  }, [status]);

  useEffect(() => {
    const title = state.status === "loaded" ? state.recipe.title : null;
    document.title = title ? `${title} · Andaaz Se` : "Andaaz Se";
    return () => {
      document.title = "Andaaz Se · Recipes the way they were told";
    };
  }, [state]);

  if (state.status === "loading") {
    return (
      <Paper className={styles.message} ruled>
        <p className={styles.hand}>Opening the recipe…</p>
      </Paper>
    );
  }
  if (state.status === "not-found") {
    return (
      <Paper className={styles.message} ruled stain="a">
        <h1 className={styles.messageTitle}>This page is missing from the book</h1>
        <p className={styles.messageBody}>{state.message}</p>
        <LinkButton to="/new" variant="primary" icon="pen">Start a new recipe</LinkButton>
      </Paper>
    );
  }
  if (state.status === "error") {
    return (
      <Paper className={styles.message} ruled>
        <h1 className={styles.messageTitle}>We couldn't open this recipe</h1>
        <p className={styles.messageBody}>{state.message}</p>
        <Button variant="primary" icon="retry" onClick={reload}>Try again</Button>
      </Paper>
    );
  }

  const recipe = state.recipe;
  return (
    <>
      {state.connectionProblem ? (
        <p className={styles.connection} role="status">Connection lost. We'll keep trying…</p>
      ) : null}
      {recipe.status === "READY" ? (
        <ReadyView recipe={recipe} onChange={replace} reveal={sawProcessing.current} />
      ) : recipe.status === "FAILED" ? (
        <FailedView recipe={recipe} onChange={replace} />
      ) : (
        <StatusView recipe={recipe} />
      )}
    </>
  );
}
