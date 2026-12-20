import { motion } from "motion/react";
import { useSearchParams } from "react-router";

import type { AppConfig } from "../../api/types";
import { Icon, type IconName } from "../../components/Icon";
import { Paper } from "../../components/Paper";
import { pageEnter } from "../../design/motion";
import { useConfig } from "../../lib/useConfig";
import styles from "./NewRecipePage.module.css";
import { RecordPanel } from "./RecordPanel";
import { UploadPanel } from "./UploadPanel";
import { VideoPanel } from "./VideoPanel";
import { WritePanel } from "./WritePanel";

type Mode = "record" | "upload" | "write" | "video";
const TABS: { mode: Mode; label: string; icon: IconName }[] = [
  { mode: "record", label: "Record", icon: "mic" },
  { mode: "upload", label: "Upload", icon: "upload" },
  { mode: "write", label: "Write", icon: "pen" },
  { mode: "video", label: "Video link", icon: "play" },
];

export function NewRecipePage() {
  const [params, setParams] = useSearchParams();
  const config = useConfig();
  const requested = (params.get("mode") as Mode | null) ?? "record";
  const voice = config.status === "ready" ? config.config.voice : true;
  const videoOn = config.status === "ready" ? config.config.video : true;
  const available = (m: Mode) => (m === "record" || m === "upload" ? voice : m === "video" ? videoOn : true);
  const wanted: Mode = TABS.some((t) => t.mode === requested) ? requested : "record";
  const mode: Mode = available(wanted) ? wanted : "write";

  return (
    <motion.div className={styles.page} variants={pageEnter} initial="hidden" animate="show">
      <header className={styles.head}>
        <h1>A new recipe</h1>
        <p>Record it as it's cooked, upload a voice note, write it the way it was told to you, or paste a cooking video.</p>
      </header>

      <div className={styles.tabs} role="tablist" aria-label="How to add the recipe">
        {TABS.map((t) => {
          const disabled = !available(t.mode);
          return (
            <button
              key={t.mode}
              type="button"
              role="tab"
              aria-selected={mode === t.mode}
              aria-controls="new-recipe-panel"
              disabled={disabled}
              aria-label={disabled ? `${t.label} (not switched on for this server)` : t.label}
              title={disabled ? (t.mode === "video" ? "Reading videos isn't switched on for this server" : "Voice needs a speech-to-text service on this server") : undefined}
              className={`${styles.tab} ${mode === t.mode ? styles.tabActive : ""}`}
              onClick={() => setParams({ mode: t.mode }, { replace: true })}
            >
              <Icon name={t.icon} size={18} />
              {t.label}
            </button>
          );
        })}
      </div>

      <Paper id="new-recipe-panel" role="tabpanel" className={styles.panel} ruled margin stain="a">
        {config.status === "loading" ? <p className={styles.loading}>Opening the book…</p> : null}
        {config.status === "error" ? <p className={styles.loading} role="alert">{config.message}</p> : null}
        {config.status === "ready" ? <Panel mode={mode} config={config.config} /> : null}
      </Paper>

      {!voice && config.status === "ready" ? (
        <p className={styles.voiceNote}>
          Recording and uploading switch on once this server is connected to Amazon Transcribe.
        </p>
      ) : null}
    </motion.div>
  );
}

function Panel({ mode, config }: { mode: Mode; config: AppConfig }) {
  if (mode === "write") return <WritePanel config={config} />;
  if (mode === "video") return <VideoPanel />;
  if (mode === "upload") return <UploadPanel config={config} />;
  return <RecordPanel config={config} />;
}
