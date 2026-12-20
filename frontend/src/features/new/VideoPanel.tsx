import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";

import { ApiError, api } from "../../api/client";
import type { VideoInfo } from "../../api/types";
import { Button } from "../../components/Button";
import { Icon } from "../../components/Icon";
import { formatDuration, languageList } from "../../lib/format";
import styles from "./Panels.module.css";
import { SubmitProgress } from "./SubmitProgress";
import { useSubmitRecipe } from "./useSubmitRecipe";
import video from "./VideoPanel.module.css";

/** Quick client-side check before asking the server (which does the real parsing). */
const LOOKS_LIKE_YOUTUBE = /(?:youtube\.com\/|youtu\.be\/|youtube-nocookie\.com\/)|^[A-Za-z0-9_-]{11}$/i;

type Lookup =
  | { phase: "idle" }
  | { phase: "checking" }
  | { phase: "found"; info: VideoInfo }
  | { phase: "error"; message: string };

export function VideoPanel() {
  const [url, setUrl] = useState("");
  const [lookup, setLookup] = useState<Lookup>({ phase: "idle" });
  const submit = useSubmitRecipe();
  const latest = useRef(0);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const value = url.trim();
    submit.reset();
    if (!value) return setLookup({ phase: "idle" });
    if (!LOOKS_LIKE_YOUTUBE.test(value)) {
      return setLookup({ phase: "error", message: "That doesn't look like a YouTube link. Copy the video's address from YouTube and paste it here." });
    }
    const ticket = ++latest.current;
    setLookup({ phase: "checking" });
    const t = window.setTimeout(async () => {
      try {
        const info = await api.lookupVideo(value);
        if (ticket === latest.current) setLookup({ phase: "found", info });
      } catch (err) {
        if (ticket === latest.current) {
          setLookup({ phase: "error", message: err instanceof ApiError ? err.message : "We couldn't check that link." });
        }
      }
    }, 450);
    return () => window.clearTimeout(t);
    // submit.reset is stable
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url]);

  async function pasteFromClipboard() {
    try {
      const text = await navigator.clipboard.readText();
      if (text) setUrl(text.trim());
    } catch {
      input.current?.focus();
    }
  }

  const info = lookup.phase === "found" ? lookup.info : null;
  const pasting = Boolean(info && !info.usable && info.can_paste);

  return (
    <div className={styles.stack}>
      <div>
        <h2 className={styles.heading}>Turn a cooking video into a recipe</h2>
        <p className={styles.hint}>
          Paste a YouTube link. We'll check it's the right video, then read its captions and description (never the video itself)
          and write the recipe down, marking any amount we had to guess.
        </p>
      </div>

      <div className={video.field}>
        <Icon name="link" size={20} />
        <input
          ref={input}
          className={video.input}
          type="url"
          inputMode="url"
          autoComplete="off"
          spellCheck={false}
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="https://www.youtube.com/watch?v=…"
          aria-label="YouTube link"
        />
        {url ? (
          <button type="button" className={video.clear} onClick={() => (setUrl(""), input.current?.focus())} aria-label="Clear the link">
            <Icon name="close" size={16} />
          </button>
        ) : (
          <button type="button" className={video.paste} onClick={pasteFromClipboard}>
            Paste
          </button>
        )}
      </div>

      <AnimatePresence mode="wait">
        {lookup.phase === "checking" ? (
          <motion.div key="checking" className={video.skeleton} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} aria-live="polite">
            <span className={video.skelThumb} />
            <span className={video.skelLines}>
              <span />
              <span />
            </span>
            <span className="visually-hidden">Checking the video…</span>
          </motion.div>
        ) : null}

        {lookup.phase === "error" ? (
          <motion.p key="error" className={styles.error} role="alert" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <Icon name="alert" size={18} /> {lookup.message}
          </motion.p>
        ) : null}

        {info ? (
          <motion.div key={info.video_id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
            <p className={video.question}>Is this the video?</p>
            <VideoCard info={info} />
            {!info.usable ? (
              <p className={styles.error} role="alert">
                <Icon name="alert" size={18} /> {info.problem}
              </p>
            ) : null}
            {pasting ? (
              <PasteFromVideo info={info} busy={submit.busy} onSubmit={(text) => submit.submitVideo(info.url, text)} />
            ) : null}
            <div className={`${styles.row} ${styles.spread}`} style={{ marginTop: "var(--space-4)" }}>
              <Button variant="ghost" onClick={() => (setUrl(""), input.current?.focus())} disabled={submit.busy}>
                No, a different video
              </Button>
              {!pasting ? (
                <Button variant="accent" iconRight="arrowRight" disabled={!info.usable} busy={submit.busy} onClick={() => submit.submitVideo(info.url)}>
                  Yes, write this recipe
                </Button>
              ) : null}
            </div>
            <SubmitProgress state={submit.state} />
          </motion.div>
        ) : null}
      </AnimatePresence>
    </div>
  );
}

const MIN_PASTE = 40;

/** When we can't read the video ourselves: the cook copies the recipe from under the video and pastes it here. */
function PasteFromVideo({ info, busy, onSubmit }: { info: VideoInfo; busy: boolean; onSubmit: (text: string) => void }) {
  const [text, setText] = useState("");
  const short = text.trim().length < MIN_PASTE;
  return (
    <div className={video.pasteBox}>
      <p className={styles.hint}>
        You can still make it: open the video, tap <strong>…more</strong> under it, copy the ingredients and method, and paste them
        here. We'll write the recipe from that and credit {info.channel ?? "the channel"}.
      </p>
      <div className={styles.field}>
        <label htmlFor="video-paste">Recipe from the video</label>
        <textarea
          id="video-paste"
          className={styles.textarea}
          style={{ minHeight: "calc(var(--line) * 6)" }}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={"Ingredients\n2 cups rice\n1 tsp jeera…"}
          maxLength={20000}
        />
      </div>
      <div className={styles.row}>
        <a className={styles.linkish} href={info.url} target="_blank" rel="noopener noreferrer">
          Open the video on YouTube
        </a>
        <span style={{ flex: 1 }} />
        <Button variant="accent" iconRight="arrowRight" disabled={short} busy={busy} onClick={() => onSubmit(text.trim())}>
          Write the recipe from this
        </Button>
      </div>
    </div>
  );
}

export function VideoCard({ info, compact = false }: { info: VideoInfo; compact?: boolean }) {
  const captions =
    info.caption_kind === "creator"
      ? `Captions by the creator (${languageList([info.caption_language ?? ""])})`
      : info.caption_kind === "auto"
        ? `YouTube's auto-captions (${languageList([(info.caption_language ?? "").replace("-orig", "")])})`
        : null;
  return (
    <a className={`${video.card} ${compact ? video.compact : ""}`} href={info.url} target="_blank" rel="noopener noreferrer">
      <span className={video.thumb}>
        {info.thumbnail_url ? <img src={info.thumbnail_url} alt="" loading="lazy" referrerPolicy="no-referrer" /> : null}
        {info.duration_seconds ? <span className={video.duration}>{formatDuration(info.duration_seconds)}</span> : null}
        <span className={video.playBadge} aria-hidden>
          <Icon name="play" size={22} />
        </span>
      </span>
      <span className={video.meta}>
        <span className={video.title}>{info.title}</span>
        {info.channel ? <span className={video.channel}>{info.channel}</span> : null}
        {!compact ? (
          <span className={video.badges}>
            {captions ? <span className={video.badge}><Icon name="chat" size={14} /> {captions}</span> : null}
            {info.has_ingredient_list ? (
              <span className={`${video.badge} ${video.good}`}><Icon name="list" size={14} /> Ingredient list in the description</span>
            ) : null}
          </span>
        ) : (
          <span className={video.watch}>
            Watch on YouTube <Icon name="external" size={13} />
          </span>
        )}
      </span>
    </a>
  );
}
