import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, api } from "../api/client";
import type { RecipeView } from "../api/types";
import { TERMINAL } from "../api/types";

const POLL_MS = 2500;
const MAX_BACKOFF_MS = 15_000;

export type RecipeState =
  | { status: "loading" }
  | { status: "not-found"; message: string }
  | { status: "error"; message: string }
  | { status: "loaded"; recipe: RecipeView; connectionProblem: boolean };

type FetchOutcome = { kind: "ok"; recipe: RecipeView } | { kind: "not-found" } | { kind: "error" } | { kind: "stale" };

/**
 * Loads a recipe and keeps polling while it is being processed (PRD: every 2-3 s).
 * Polling pauses while the tab is hidden and backs off when the network fails.
 *
 * Two guards keep the screen honest:
 * - every effect run has its own generation number, so a response for a previous recipe id is ignored;
 * - a response older than what we already show (by updated_at) is ignored, so a slow poll can't undo a PATCH/retry.
 */
export function useRecipe(id: string) {
  const [state, setState] = useState<RecipeState>({ status: "loading" });
  const timer = useRef<number | undefined>(undefined);
  const failures = useRef(0);
  const generation = useRef(0);
  const newest = useRef<string>("");

  const accept = useCallback((recipe: RecipeView): boolean => {
    if (recipe.updated_at < newest.current) return false;
    newest.current = recipe.updated_at;
    setState({ status: "loaded", recipe, connectionProblem: false });
    return true;
  }, []);

  const fetchOnce = useCallback(
    async (gen: number): Promise<FetchOutcome> => {
      try {
        const recipe = await api.get(id);
        if (gen !== generation.current) return { kind: "stale" };
        failures.current = 0;
        return accept(recipe) ? { kind: "ok", recipe } : { kind: "stale" };
      } catch (err) {
        if (gen !== generation.current) return { kind: "stale" };
        const e = err instanceof ApiError ? err : new ApiError(0, "UNKNOWN", "Something went wrong.");
        if (e.status === 404) {
          setState({ status: "not-found", message: e.message });
          return { kind: "not-found" };
        }
        failures.current += 1;
        setState((prev) =>
          prev.status === "loaded" ? { ...prev, connectionProblem: true } : { status: "error", message: e.message },
        );
        return { kind: "error" };
      }
    },
    [id, accept],
  );

  const poll = useCallback(
    function schedule(delay: number) {
      const gen = generation.current;
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(async () => {
        if (gen !== generation.current) return;
        if (document.hidden) return schedule(POLL_MS);
        const outcome = await fetchOnce(gen);
        if (gen !== generation.current || outcome.kind === "not-found") return;
        if (outcome.kind === "ok" && TERMINAL.includes(outcome.recipe.status)) return;
        // A late, older response: whatever produced the newer data (replace) already owns the polling chain.
        if (outcome.kind === "stale") return;
        const wait = failures.current ? Math.min(POLL_MS * 2 ** failures.current, MAX_BACKOFF_MS) : POLL_MS;
        schedule(wait);
      }, delay);
    },
    [fetchOnce],
  );

  useEffect(() => {
    generation.current += 1;
    failures.current = 0;
    newest.current = "";
    setState({ status: "loading" });
    poll(0);
    const onVisible = () => {
      if (!document.hidden) poll(0);
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      generation.current += 1;
      window.clearTimeout(timer.current);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [poll]);

  /** Replace the local copy after a mutation (PATCH / retry) and resume polling if it is processing again. */
  const replace = useCallback(
    (recipe: RecipeView) => {
      accept(recipe);
      if (!TERMINAL.includes(recipe.status)) poll(POLL_MS);
    },
    [accept, poll],
  );

  /** Manual retry after a connection error. */
  const reload = useCallback(() => poll(0), [poll]);

  return { state, replace, reload };
}
