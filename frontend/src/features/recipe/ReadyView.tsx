import { AnimatePresence, motion } from "motion/react";
import { useMemo, useState } from "react";

import { ApiError, api } from "../../api/client";
import type { Confirmation, RecipeView, UpdateRecipe } from "../../api/types";
import { Button, LinkButton } from "../../components/Button";
import { EditableText } from "../../components/EditableText";
import { Icon } from "../../components/Icon";
import { Paper } from "../../components/Paper";
import { Stamp } from "../../components/Stamp";
import { useToast } from "../../components/Toast";
import { RevealProvider } from "../../components/Typewriter";
import { Comments, LoveButton, SharePanel } from "../community/RecipeCommunity";
import { VideoCard } from "../new/VideoPanel";
import { book, useBookIds } from "../../lib/book";
import { extractorLabel, languageList } from "../../lib/format";
import { copyText as copyToClipboard } from "../../lib/clipboard";
import { recipeAsText } from "../../lib/recipeText";
import { IngredientList } from "./IngredientList";
import styles from "./ReadyView.module.css";
import { StepList } from "./StepList";

function plural(n: number, one: string, many: string) {
  return `${n} ${n === 1 ? one : many}`;
}

/** "2 amounts are our guess and 1 wasn't said." */
function pendingSummary(guessed: number, missing: number): string {
  const parts = [
    guessed ? `${plural(guessed, "amount is", "amounts are")} our guess` : null,
    missing ? `${plural(missing, "amount wasn't", "amounts weren't")} said` : null,
  ].filter(Boolean);
  return parts.join(" and ") + ".";
}

interface Props {
  recipe: RecipeView;
  onChange: (r: RecipeView) => void;
  /** Play the slow "being written" reveal (we just watched it get processed). */
  reveal: boolean;
}

export function ReadyView({ recipe, onChange, reveal }: Props) {
  const r = recipe.recipe!;
  const toast = useToast();
  const [showSources, setShowSources] = useState(false);
  const [savingId, setSavingId] = useState<string | null>(null);
  const [justConfirmed, setJustConfirmed] = useState<string | null>(null);
  const inBook = useBookIds().includes(recipe.recipe_id);
  const editable = recipe.can_edit;
  const needsConfirm = r.ingredients.filter((i) => i.needs_confirmation);
  const allConfirmed = needsConfirm.length > 0 && recipe.pending_confirmations === 0;

  async function patch(change: UpdateRecipe, id: string | null = null): Promise<boolean> {
    setSavingId(id);
    try {
      onChange(await api.update(recipe.recipe_id, change));
      return true;
    } catch (err) {
      toast(err instanceof ApiError ? err.message : "Couldn't save that. Please try again.", "error");
      return false;
    } finally {
      setSavingId(null);
    }
  }

  async function confirm(id: string, c: Confirmation) {
    const ok = await patch({ confirmations: { [id]: { text: c.text, approx: c.approx } } }, id);
    if (ok) setJustConfirmed(id);
    return ok;
  }

  const acceptable = r.ingredients.filter(
    (i) => i.needs_confirmation && !recipe.confirmations[i.id] && (i.quantity.approx || i.quantity.text),
  );
  const [confirmingAll, setConfirmingAll] = useState(false);

  async function acceptAll() {
    const confirmations = Object.fromEntries(acceptable.map((i) => [i.id, { text: i.quantity.text, approx: i.quantity.approx }]));
    if (await patch({ confirmations }, "__all")) {
      setConfirmingAll(false);
      toast(`Accepted ${acceptable.length} suggested ${acceptable.length === 1 ? "amount" : "amounts"}. Tap any of them to change it.`, "success");
    }
  }

  async function copyText() {
    if (await copyToClipboard(recipeAsText(recipe, `${window.location.origin}/r/${recipe.recipe_id}`))) {
      toast("Recipe copied as text, ready to paste into WhatsApp or notes.", "success");
    } else {
      toast("Couldn't copy here. Try Print instead, or open the page in your main browser.", "error");
    }
  }

  async function share() {
    const url = `${window.location.origin}/r/${recipe.recipe_id}`;
    const title = recipe.title ?? "A recipe";
    try {
      if (navigator.share && window.matchMedia("(pointer: coarse)").matches) {
        await navigator.share({ title, text: `${title} — written down with Andaaz Se`, url });
      } else if (await copyToClipboard(url)) {
        toast("Link copied. Anyone with it can open this recipe.", "success");
      } else {
        toast(`Couldn't copy here. The link is ${url}`, "error");
      }
    } catch (err) {
      if ((err as DOMException)?.name !== "AbortError") toast("Couldn't share. Copy the address bar instead.", "error");
    }
  }

  const container = {
    hidden: {},
    show: { transition: { staggerChildren: reveal ? 0 : 0.025 } },
  };

  // When we just watched this recipe being processed, write it out line by line in reading order.
  const revealLines = useMemo<[string, string][]>(
    () => [
      ...r.ingredients.map((i): [string, string] => [`ing-${i.id}`, i.name]),
      ...r.steps.map((s): [string, string] => [`step-${s.id}`, s.instruction]),
    ],
    // Only the first render's lines matter; later edits shouldn't restart the reveal.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  );

  return (
    <RevealProvider lines={revealLines} enabled={reveal}>
    <motion.article className={styles.book} initial="hidden" animate="show" variants={container}>
      {/* ---------- Title page ---------- */}
      <Paper className={styles.titlePage} stain="b">
        <div className={styles.titleRow}>
          <div className={styles.titleBlock}>
            {editable ? (
              <EditableText
                as="h1"
                className={styles.dishTitle}
                value={recipe.title}
                placeholder="Name this recipe"
                label="Recipe name"
                maxLength={160}
                onSave={async (title) => {
                  if (!(await patch({ title }))) throw new Error("save failed");
                }}
              />
            ) : (
              <h1 className={styles.dishTitle}>{recipe.title ?? "A family recipe"}</h1>
            )}
            {editable || recipe.cook_name ? (
              <div className={styles.kitchen}>
                <span>From the kitchen of</span>
                {editable ? (
                  <EditableText
                    className={styles.cookName}
                    value={recipe.cook_name}
                    placeholder="add a name"
                    label="Cook's name"
                    maxLength={80}
                    onSave={async (cook_name) => {
                      if (!(await patch({ cook_name }))) throw new Error("save failed");
                    }}
                  />
                ) : (
                  <span className={styles.cookName}>{recipe.cook_name}</span>
                )}
              </div>
            ) : null}
          </div>
          {allConfirmed ? (
            <Stamp tone="red" pressed rotate={-12} className={styles.bigStamp}>
              Sab pakka
            </Stamp>
          ) : null}
        </div>

        {recipe.video ? (
          <div className={`${styles.fromVideo} no-print`}>
            <span className={styles.fromVideoLabel}>Read from the video</span>
            <VideoCard info={recipe.video} compact />
          </div>
        ) : null}

        <div className={styles.meta}>
          {recipe.languages.length ? <span className={styles.tag}>{languageList(recipe.languages)}</span> : null}
          {r.servings_stated ? <span className={styles.tag}>Serves: {r.servings_stated}</span> : null}
          <span className={styles.tag}>{r.ingredients.length} ingredients · {r.steps.length} steps</span>
          <span className={styles.by}>{extractorLabel(r.extractor)}</span>
        </div>

        <div className={`${styles.toolbar} no-print`}>
          <LinkButton to={`/r/${recipe.recipe_id}/cook`} variant="primary" icon="pot">
            Cook mode
          </LinkButton>
          <LoveButton recipe={recipe} onChange={onChange} />
          <Button variant="secondary" icon="share" onClick={share}>
            Share
          </Button>
          <Button variant="ghost" icon="list" onClick={copyText}>
            Copy as text
          </Button>
          <Button variant="ghost" icon="printer" onClick={() => window.print()}>
            Print
          </Button>
          {!inBook ? (
            <Button variant="ghost" icon="book" onClick={() => (book.add(recipe.recipe_id), toast("Saved to your recipe book on this device.", "success"))}>
              Save to my book
            </Button>
          ) : null}
          <label className={styles.sourceToggle}>
            <input type="checkbox" checked={showSources} onChange={(e) => setShowSources(e.target.checked)} />
            <span>Show where each line came from</span>
          </label>
        </div>

        <AnimatePresence initial={false}>
          {recipe.pending_confirmations > 0 ? (
            <motion.div
              key="pending"
              className={`${styles.banner} no-print`}
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
            >
              <span className={styles.bannerChip}>?</span>
              <p>
                <strong>{pendingSummary(acceptable.length, recipe.pending_confirmations - acceptable.length)}</strong>{" "}
                {editable
                  ? "Tap each amber amount to confirm it or write what's really used. Nothing is assumed silently."
                  : "The amber amounts haven't been confirmed by the family yet, so treat them as a starting point."}
              </p>
              <span className={styles.progress} aria-label={`${needsConfirm.length - recipe.pending_confirmations} of ${needsConfirm.length} confirmed`}>
                {needsConfirm.length - recipe.pending_confirmations}/{needsConfirm.length}
              </span>
              {editable && acceptable.length > 1 ? (
                <div className={styles.bannerAction}>
                  {confirmingAll ? (
                    <>
                      <span>Use all {acceptable.length} of our suggestions as they are?</span>
                      <Button size="small" variant="primary" busy={savingId === "__all"} onClick={acceptAll}>
                        Yes, accept them
                      </Button>
                      <Button size="small" variant="ghost" onClick={() => setConfirmingAll(false)}>
                        Cancel
                      </Button>
                    </>
                  ) : (
                    <Button size="small" variant="secondary" icon="check" onClick={() => setConfirmingAll(true)}>
                      Accept all suggestions
                    </Button>
                  )}
                </div>
              ) : null}
            </motion.div>
          ) : null}
        </AnimatePresence>
        <SharePanel recipe={recipe} onChange={onChange} />
      </Paper>

      {/* ---------- The open book: ingredients | method ---------- */}
      <div className={styles.spread}>
        <Paper as="section" className={`${styles.leaf} ${styles.leftLeaf}`} ruled margin aria-labelledby="ingredients-h">
          <h2 id="ingredients-h" className={styles.leafTitle}>
            Saamagri <small>Ingredients</small>
          </h2>
          <IngredientList
            ingredients={r.ingredients}
            confirmations={recipe.confirmations}
            showSources={showSources}
            savingId={savingId}
            justConfirmed={justConfirmed}
            readOnly={!editable}
            onConfirm={confirm}
            onClear={(id) => patch({ clear_confirmations: [id] }, id)}
          />
        </Paper>
        <Paper as="section" className={`${styles.leaf} ${styles.rightLeaf}`} ruled margin stain="a" aria-labelledby="method-h">
          <h2 id="method-h" className={styles.leafTitle}>
            Vidhi <small>Method</small>
          </h2>
          <StepList steps={r.steps} showSources={showSources} offset={r.ingredients.length} />
        </Paper>
      </div>

      {/* ---------- Margin notes and the transcript ---------- */}
      {r.ambiguities.length ? (
        <Paper as="aside" className={styles.notes} aria-labelledby="notes-h">
          <h2 id="notes-h" className={styles.notesTitle}>
            <Icon name="pen" size={18} /> Notes in the margin
          </h2>
          <ul>
            {r.ambiguities.map((a) => (
              <li key={a}>{a}</li>
            ))}
          </ul>
        </Paper>
      ) : null}

      {recipe.transcript ? (
        <Paper as="section" className={`${styles.transcript} no-print`}>
          <details>
            <summary>
              <Icon name="quote" size={18} />{" "}
              {recipe.source === "audio"
                ? "Everything that was said"
                : recipe.source === "video"
                  ? "The video's captions and description"
                  : "The original text"}
            </summary>
            <p lang={recipe.languages[0]?.startsWith("hi") ? "hi" : undefined}>{recipe.transcript}</p>
          </details>
        </Paper>
      ) : null}

      <Comments recipe={recipe} onCountChange={(n) => onChange({ ...recipe, comment_count: n })} />
    </motion.article>
    </RevealProvider>
  );
}
