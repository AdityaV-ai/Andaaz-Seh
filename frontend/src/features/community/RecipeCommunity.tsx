import { AnimatePresence, motion } from "motion/react";
import { useCallback, useEffect, useState } from "react";

import { ApiError, api } from "../../api/client";
import type { CommentView, RecipeView } from "../../api/types";
import { Button } from "../../components/Button";
import { Icon } from "../../components/Icon";
import { useAskName } from "../../components/NameDialog";
import { Paper } from "../../components/Paper";
import { useToast } from "../../components/Toast";
import { relativeDate } from "../../lib/format";
import { useIdentity } from "../../lib/identity";
import styles from "./RecipeCommunity.module.css";

const errorText = (err: unknown, fallback: string) => (err instanceof ApiError ? err.message : fallback);

/* ---------------------------------------------------------------- share with the community */

export function SharePanel({ recipe, onChange }: { recipe: RecipeView; onChange: (r: RecipeView) => void }) {
  const [open, setOpen] = useState(false);
  const [withTranscript, setWithTranscript] = useState(false);
  const [busy, setBusy] = useState(false);
  const [confirmTakeDown, setConfirmTakeDown] = useState(false);
  const askName = useAskName();
  const toast = useToast();
  const isPublic = recipe.visibility === "public";

  if (!recipe.can_edit) {
    return isPublic ? (
      <p className={styles.sharedBy}>
        <Icon name="globe" size={16} /> Shared with the community by <strong>{recipe.author_name ?? "someone"}</strong>
        {recipe.published_at ? ` · ${relativeDate(recipe.published_at)}` : ""}
      </p>
    ) : null;
  }

  async function publish() {
    if (!(await askName("to share this recipe"))) return;
    setBusy(true);
    try {
      onChange(await api.publish(recipe.recipe_id, withTranscript));
      setOpen(false);
      toast("Shared with the community. Thank you for keeping it alive.", "success");
    } catch (err) {
      toast(errorText(err, "Couldn't share it. Please try again."), "error");
    } finally {
      setBusy(false);
    }
  }

  async function takeDown() {
    setBusy(true);
    try {
      onChange(await api.unpublish(recipe.recipe_id));
      setConfirmTakeDown(false);
      toast("Taken down. It's no longer in the community, but your link still works.", "success");
    } catch (err) {
      toast(errorText(err, "Couldn't take it down. Please try again."), "error");
    } finally {
      setBusy(false);
    }
  }

  if (isPublic) {
    return (
      <div className={`${styles.shareBar} no-print`}>
        <span className={styles.liveTag}>
          <Icon name="globe" size={16} /> In the community
          {recipe.published_at ? <small> since {relativeDate(recipe.published_at).toLowerCase()}</small> : null}
        </span>
        {confirmTakeDown ? (
          <span className={styles.inlineConfirm}>
            Take it out of the community?
            <Button size="small" variant="primary" busy={busy} onClick={takeDown}>Yes, take it down</Button>
            <Button size="small" variant="ghost" onClick={() => setConfirmTakeDown(false)}>Keep it</Button>
          </span>
        ) : (
          <Button size="small" variant="ghost" onClick={() => setConfirmTakeDown(true)}>Take it down</Button>
        )}
      </div>
    );
  }

  return (
    <div className="no-print">
      {!open ? (
        <button type="button" className={styles.shareInvite} onClick={() => setOpen(true)}>
          <Icon name="people" size={22} />
          <span>
            <strong>Share it with the community</strong>
            <small>Let other families find, cook and talk about this recipe.</small>
          </span>
          <Icon name="arrowRight" size={18} />
        </button>
      ) : null}
      <AnimatePresence>
        {open ? (
          <motion.div
            className={styles.shareSheet}
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
          >
            <div className={styles.shareInner}>
              <p className={styles.shareTitle}>Before you share</p>
              <ul className={styles.shareList}>
                <li><Icon name="check" size={16} /> Everyone can see the recipe, its amounts and the short quotes each line came from.</li>
                <li><Icon name="check" size={16} /> The cook's name and your name appear on it.</li>
                <li><Icon name="check" size={16} /> The recording itself is never shared, and it's deleted a day after processing.</li>
                <li><Icon name="check" size={16} /> Shared recipes are kept, and you can take it down any time.</li>
              </ul>
              {recipe.source === "video" ? (
                <p className={styles.warn} style={{ color: "var(--ink-700)" }}>
                  <Icon name="play" size={16} /> It will credit {recipe.video?.channel ?? "the creator"} and link to the original video.
                  The video's captions aren't shared.
                </p>
              ) : (
                <label className={styles.check}>
                  <input type="checkbox" checked={withTranscript} onChange={(e) => setWithTranscript(e.target.checked)} />
                  Also show everything that was said (the full transcript)
                </label>
              )}
              {recipe.pending_confirmations > 0 ? (
                <p className={styles.warn}>
                  <Icon name="alert" size={16} /> {recipe.pending_confirmations} amount{recipe.pending_confirmations === 1 ? " is" : "s are"} still unconfirmed. They'll show as guesses.
                </p>
              ) : null}
              <div className={styles.shareActions}>
                <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
                <Button variant="accent" icon="globe" busy={busy} onClick={publish}>Share with the community</Button>
              </div>
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </div>
  );
}

/* ---------------------------------------------------------------- love */

export function LoveButton({ recipe, onChange }: { recipe: RecipeView; onChange: (r: RecipeView) => void }) {
  const askName = useAskName();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [burst, setBurst] = useState(0);
  if (recipe.visibility !== "public") return null;

  async function toggle() {
    if (!(await askName("to love this recipe"))) return;
    setBusy(true);
    try {
      const love = await api.love(recipe.recipe_id);
      onChange({ ...recipe, love_count: love.love_count, loved_by_me: love.loved_by_me });
      if (love.loved_by_me) setBurst((n) => n + 1);
    } catch (err) {
      toast(errorText(err, "Couldn't save that."), "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <button
      type="button"
      className={`${styles.love} ${recipe.loved_by_me ? styles.loved : ""}`}
      onClick={toggle}
      disabled={busy}
      aria-pressed={recipe.loved_by_me}
      aria-label={`${recipe.loved_by_me ? "Unlove" : "Love"} this recipe (${recipe.love_count})`}
    >
      <motion.span key={burst} initial={burst ? { scale: 1.6 } : false} animate={{ scale: 1 }} transition={{ type: "spring", stiffness: 500, damping: 12 }} className={styles.heart}>
        <Icon name="heart" size={18} fill={recipe.loved_by_me ? "currentColor" : "none"} />
      </motion.span>
      {recipe.love_count}
    </button>
  );
}

/* ---------------------------------------------------------------- comments */

export function Comments({ recipe, onCountChange }: { recipe: RecipeView; onCountChange: (n: number) => void }) {
  const me = useIdentity();
  const askName = useAskName();
  const toast = useToast();
  const [items, setItems] = useState<CommentView[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);

  const load = useCallback(async () => {
    try {
      setItems(await api.comments(recipe.recipe_id));
      setError(null);
    } catch (err) {
      setError(errorText(err, "Couldn't load the conversation."));
    }
  }, [recipe.recipe_id]);

  useEffect(() => {
    if (recipe.visibility === "public") load();
  }, [load, recipe.visibility, me?.token]);

  if (recipe.visibility !== "public") return null;

  async function send() {
    const body = text.trim();
    if (!body) return;
    if (!(await askName("to join the conversation"))) return;
    setSending(true);
    try {
      const c = await api.addComment(recipe.recipe_id, body);
      setItems((all) => [...(all ?? []), c]);
      onCountChange((items?.length ?? 0) + 1);
      setText("");
    } catch (err) {
      toast(errorText(err, "Couldn't post that."), "error");
    } finally {
      setSending(false);
    }
  }

  async function remove(c: CommentView) {
    try {
      await api.deleteComment(recipe.recipe_id, c.comment_id);
      setItems((all) => (all ?? []).filter((x) => x.comment_id !== c.comment_id));
      onCountChange(Math.max(0, (items?.length ?? 1) - 1));
    } catch (err) {
      toast(errorText(err, "Couldn't delete that."), "error");
    }
  }

  async function report(c: CommentView) {
    if (!(await askName("to report a comment"))) return;
    try {
      await api.reportComment(recipe.recipe_id, c.comment_id);
      toast("Thanks. Comments reported by several people are hidden.", "success");
    } catch (err) {
      toast(errorText(err, "Couldn't report that."), "error");
    }
  }

  return (
    <Paper as="section" className={`${styles.comments} no-print`} ruled aria-labelledby="comments-h">
      <h2 id="comments-h" className={styles.commentsTitle}>
        <Icon name="chat" size={20} /> Around the table <small>{items?.length ?? recipe.comment_count}</small>
      </h2>

      {error ? (
        <p className={styles.commentError} role="alert">
          {error} <button type="button" className={styles.link} onClick={load}>Try again</button>
        </p>
      ) : null}

      {items && items.length === 0 ? (
        <p className={styles.noComments}>No one has said anything yet. Cooked it? Tell the family how it went.</p>
      ) : null}

      <ul className={styles.commentList}>
        <AnimatePresence initial={false}>
          {(items ?? []).map((c) => (
            <motion.li
              key={c.comment_id}
              className={styles.comment}
              initial={{ opacity: 0, x: -10 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, height: 0, marginBottom: 0 }}
            >
              <div className={styles.commentHead}>
                <span className={styles.avatar} aria-hidden>{c.author_name.slice(0, 1).toUpperCase()}</span>
                <strong>{c.author_name}</strong>
                {c.mine ? <span className={styles.you}>you</span> : null}
                <span className={styles.when}>{relativeDate(c.created_at)}</span>
                <span className={styles.commentActions}>
                  {c.can_delete ? (
                    <button type="button" className={styles.iconBtn} onClick={() => remove(c)} aria-label="Delete comment">
                      <Icon name="trash" size={15} />
                    </button>
                  ) : null}
                  {!c.mine ? (
                    <button type="button" className={styles.iconBtn} onClick={() => report(c)} aria-label="Report comment">
                      <Icon name="flag" size={15} />
                    </button>
                  ) : null}
                </span>
              </div>
              <p className={styles.commentText}>{c.text}</p>
            </motion.li>
          ))}
        </AnimatePresence>
      </ul>

      <form
        className={styles.composer}
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
      >
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={me ? `Say something as ${me.name}…` : "Made it? Have a tip? Write it here…"}
          maxLength={1000}
          rows={2}
          aria-label="Write a comment"
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) send();
          }}
        />
        <div className={styles.composerFoot}>
          <span className={styles.counter}>{text.length > 800 ? `${1000 - text.length} left` : "Ctrl + Enter to post"}</span>
          <Button type="submit" size="small" variant="primary" busy={sending} disabled={!text.trim()}>
            Post
          </Button>
        </div>
      </form>
    </Paper>
  );
}
