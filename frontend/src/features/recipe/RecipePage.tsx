import { AnimatePresence, motion } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router";

import { Button, LinkButton } from "../../components/Button";
import { Paper } from "../../components/Paper";
import { useRecipe } from "../../lib/useRecipe";
import { FailedView } from "./FailedView";
import { ReadyView } from "./ReadyView";
import styles from "./RecipePage.module.css";
import { StatusView } from "./StatusView";

export function RecipePage() {
  const { id = "" } = useParams();
  const location = useLocation();
  const { state, replace, reload } = useRecipe(id);
  // Play the "being written" reveal if we watched this recipe being processed or the user just made it.
  const sawProcessing = useRef(Boolean((location.state as { justCreated?: boolean } | null)?.justCreated));

  // For voice recipes we watched being processed, keep the status page up until the words we heard
  // have finished typing out, then turn the page to the recipe.
  const [released, setReleased] = useState(false);
  const watchedProcessing = useRef(false);
  const status = state.status === "loaded" ? state.recipe.status : null;
  useEffect(() => {
    if (status && status !== "READY" && status !== "FAILED") {
      sawProcessing.current = true;
      watchedProcessing.current = true;
    }
  }, [status]);
  // The "just created" flag lives in browser history; consume it so a reload doesn't replay the reveal.
  const navigate = useNavigate();
  useEffect(() => {
    if ((location.state as { justCreated?: boolean } | null)?.justCreated) {
      navigate(location.pathname, { replace: true, state: null });
    }
  }, [location.pathname, location.state, navigate]);
  const lastId = useRef(id);
  useEffect(() => {
    if (lastId.current === id) return; // only when moving to a different recipe
    lastId.current = id;
    setReleased(false);
    watchedProcessing.current = false;
  }, [id]);
  const release = useCallback(() => {
    window.setTimeout(() => setReleased(true), 900);
  }, []);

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
  const holding =
    recipe.status === "READY" && recipe.source === "audio" && watchedProcessing.current && !released && Boolean(recipe.transcript);
  if (holding) {
    return (
      <AnimatePresence mode="wait">
        <motion.div key="status" exit={{ opacity: 0, y: -12 }}>
          <StatusView recipe={recipe} onTranscriptDone={release} />
        </motion.div>
      </AnimatePresence>
    );
  }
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
