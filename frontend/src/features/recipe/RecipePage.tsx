import { AnimatePresence, motion } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router";

import { Button, LinkButton } from "../../components/Button";
import { Paper } from "../../components/Paper";
import { useRecipe } from "../../lib/useRecipe";
import { FailedView } from "./FailedView";
import { ReadyView } from "./ReadyView";
import styles from "./RecipePage.module.css";
import { WritingDesk } from "./WritingDesk";

export function RecipePage() {
  const { id = "" } = useParams();
  const location = useLocation();
  const { state, replace, reload } = useRecipe(id);
  // Play the "being written" reveal if we watched this recipe being processed or the user just made it.
  const sawProcessing = useRef(Boolean((location.state as { justCreated?: boolean } | null)?.justCreated));

  // Recipes we watched being made stay on the writing desk until it has played out, then turn the page.
  const [released, setReleased] = useState(false);
  const status = state.status === "loaded" ? state.recipe.status : null;
  useEffect(() => {
    if (status && status !== "READY" && status !== "FAILED") {
      sawProcessing.current = true;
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
    sawProcessing.current = Boolean((location.state as { justCreated?: boolean } | null)?.justCreated);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);
  const release = useCallback(() => setReleased(true), []);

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
  // A recipe we watched being made stays on the writing desk until its lines have been written out.
  const holding = recipe.status === "READY" && sawProcessing.current && !released && Boolean(recipe.transcript);
  const view = holding || (recipe.status !== "READY" && recipe.status !== "FAILED") ? "desk" : recipe.status === "READY" ? "ready" : "failed";
  return (
    <>
      {state.connectionProblem ? (
        <p className={styles.connection} role="status">Connection lost. We'll keep trying…</p>
      ) : null}
      <AnimatePresence mode="wait" initial={false}>
        {view === "desk" ? (
          <WritingDesk key="desk" recipe={recipe} holding={holding} onDone={release} />
        ) : view === "ready" ? (
          <motion.div
            key="ready"
            initial={{ opacity: 0, y: 28, rotateX: 7 }}
            animate={{ opacity: 1, y: 0, rotateX: 0 }}
            transition={{ duration: 0.6, ease: [0.22, 0.8, 0.24, 1] }}
            style={{ transformPerspective: 1400, transformOrigin: "50% 0%" }}
          >
            <ReadyView recipe={recipe} onChange={replace} reveal={sawProcessing.current && !released && !recipe.transcript} />
          </motion.div>
        ) : (
          <FailedView key="failed" recipe={recipe} onChange={replace} />
        )}
      </AnimatePresence>
    </>
  );
}
