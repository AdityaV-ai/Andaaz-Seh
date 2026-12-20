import { useCallback, useState } from "react";
import { useNavigate } from "react-router";

import { ApiError, api, uploadBlob } from "../../api/client";
import { book } from "../../lib/book";

export type SubmitState =
  | { phase: "idle" }
  | { phase: "creating" }
  | { phase: "uploading"; progress: number }
  | { phase: "error"; message: string };

/** Creates a recipe (text or audio), uploads audio straight to storage, then opens the recipe page. */
export function useSubmitRecipe() {
  const navigate = useNavigate();
  const [state, setState] = useState<SubmitState>({ phase: "idle" });

  const fail = (err: unknown) =>
    setState({ phase: "error", message: err instanceof ApiError ? err.message : "Something went wrong. Please try again." });

  const submitText = useCallback(
    async (text: string, cookName: string, onCreated?: () => void) => {
      setState({ phase: "creating" });
      try {
        const { recipe } = await api.createText(text, cookName.trim() || undefined);
        book.add(recipe.recipe_id);
        onCreated?.();
        navigate(`/r/${recipe.recipe_id}`, { state: { justCreated: true } });
      } catch (err) {
        fail(err);
      }
    },
    [navigate],
  );

  const submitAudio = useCallback(
    async (blob: Blob, contentType: string, language = "auto") => {
      setState({ phase: "creating" });
      try {
        const { recipe, upload } = await api.createAudio(contentType, blob.size, language);
        if (!upload) throw new ApiError(500, "NO_UPLOAD", "The server didn't give us a place to upload. Please try again.");
        book.add(recipe.recipe_id);
        setState({ phase: "uploading", progress: 0 });
        await uploadBlob(upload, blob, (progress) => setState({ phase: "uploading", progress }));
        await api.uploaded(recipe.recipe_id);
        navigate(`/r/${recipe.recipe_id}`, { state: { justCreated: true } });
      } catch (err) {
        fail(err);
      }
    },
    [navigate],
  );

  const submitVideo = useCallback(
    async (url: string, text?: string) => {
      setState({ phase: "creating" });
      try {
        const { recipe } = await api.createVideo(url, text);
        book.add(recipe.recipe_id);
        navigate(`/r/${recipe.recipe_id}`, { state: { justCreated: true } });
      } catch (err) {
        fail(err);
      }
    },
    [navigate],
  );

  const reset = useCallback(() => setState({ phase: "idle" }), []);
  const busy = state.phase === "creating" || state.phase === "uploading";

  return { state, busy, submitText, submitAudio, submitVideo, reset };
}
