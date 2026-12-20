import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";

import type { RecipeView, Status } from "../../api/types";
import { Icon } from "../../components/Icon";
import { Paper } from "../../components/Paper";
import { QuillWriting } from "../../components/Quill";
import { TypedText } from "../../components/Typewriter";
import { formatDuration } from "../../lib/format";
import styles from "./StatusView.module.css";

interface Stage {
  status: Status;
  done: string;
  doing: string;
}

const AUDIO_STAGES: Stage[] = [
  { status: "UPLOADING", done: "Recording received", doing: "Receiving the recording…" },
  { status: "TRANSCRIBING", done: "Listened to every word", doing: "Listening to every word…" },
  { status: "STRUCTURING", done: "Written down", doing: "Writing it down, line by line…" },
];
const VIDEO_STAGES: Stage[] = [
  { status: "TRANSCRIBING", done: "Read the captions and description", doing: "Reading the video's captions and description…" },
  { status: "STRUCTURING", done: "Written down", doing: "Writing it down, line by line…" },
];
const TEXT_STAGES: Stage[] = [{ status: "STRUCTURING", done: "Written down", doing: "Reading it and writing it out properly…" }];

const ORDER: Status[] = ["UPLOADING", "TRANSCRIBING", "STRUCTURING", "READY"];

/** The recipe is being processed: an open book with a quill, and the real pipeline stages. */
export function StatusView({ recipe, onTranscriptDone }: { recipe: RecipeView; onTranscriptDone?: () => void }) {
  const stages = recipe.source === "audio" ? AUDIO_STAGES : recipe.source === "video" ? VIDEO_STAGES : TEXT_STAGES;
  const current = ORDER.indexOf(recipe.status);
  const elapsed = useElapsed(recipe.created_at);

  return (
    <Paper className={styles.page} ruled margin stain="b" aria-busy="true">
      <div className={styles.quill}>
        <QuillWriting size={150} />
      </div>
      <h1 className={styles.title}>{recipe.status === "READY" ? (recipe.source === "video" ? "Here's what the video says" : "Here's what we heard") : "Writing your recipe"}</h1>
      <ol className={styles.stages}>
        {stages.map((stage) => {
          const index = ORDER.indexOf(stage.status);
          const state = index < current ? "done" : index === current ? "doing" : "todo";
          return (
            <li key={stage.status} className={`${styles.stage} ${styles[state]}`}>
              <span className={styles.mark} aria-hidden>
                <AnimatePresence mode="wait" initial={false}>
                  {state === "done" ? (
                    <motion.span key="done" initial={{ scale: 0.4, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}>
                      <Icon name="check" size={20} strokeWidth={2.4} />
                    </motion.span>
                  ) : state === "doing" ? (
                    <motion.span key="doing" className={styles.dot} animate={{ opacity: [0.35, 1, 0.35] }} transition={{ duration: 1.4, repeat: Infinity }} />
                  ) : (
                    <span key="todo" className={styles.empty} />
                  )}
                </AnimatePresence>
              </span>
              <span>{state === "doing" ? stage.doing : stage.done}</span>
            </li>
          );
        })}
      </ol>
      <LiveWords recipe={recipe} onDone={onTranscriptDone} />
      <p className={styles.note} aria-live="polite">
        {formatDuration(elapsed)} so far.{" "}
        {recipe.source === "audio"
          ? "Listening usually takes about as long as the recording itself. You can leave this page; the recipe will be in your book."
          : recipe.source === "video"
            ? "Reading a video usually takes under a minute. You can leave this page; the recipe will be in your book."
            : "This takes a few seconds."}
      </p>
    </Paper>
  );
}

/** The words being heard, typed out as they arrive; then a pen running over them while the recipe is written. */
function LiveWords({ recipe, onDone }: { recipe: RecipeView; onDone?: () => void }) {
  const text = recipe.transcript ?? "";
  const listening = (recipe.status === "TRANSCRIBING" || recipe.status === "UPLOADING") && recipe.source === "audio";
  const reading = recipe.status === "TRANSCRIBING" && recipe.source === "video";
  if (recipe.source === "text" && !text) return null;
  return (
    <section className={styles.live} aria-label={listening ? "What we're hearing" : "What was said"}>
      <h2 className={styles.liveTitle}>
        {listening ? (
          <>
            <span className={styles.liveDot} aria-hidden /> What we're hearing
          </>
        ) : reading ? (
          <>
            <span className={styles.liveDot} aria-hidden /> Reading the video
          </>
        ) : recipe.source === "video" ? (
          "What the video says"
        ) : recipe.source === "audio" ? (
          "What was said"
        ) : (
          "What you wrote"
        )}
      </h2>
      {text ? (
        <TypedText text={text} typing={listening} className={styles.liveText} onDone={onDone} />
      ) : (
        <p className={styles.livePlaceholder}>
          {reading ? "Fetching the captions" : "Waiting for the first words"}<span className={styles.dots} aria-hidden />
        </p>
      )}
      {recipe.status === "STRUCTURING" || recipe.status === "READY" ? (
        <p className={styles.writing}>
          <Icon name="pen" size={16} /> Picking out the ingredients, amounts and the little signs…
        </p>
      ) : null}
    </section>
  );
}

function useElapsed(fromIso: string): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, []);
  return Math.max(0, (now - new Date(fromIso).getTime()) / 1000);
}
