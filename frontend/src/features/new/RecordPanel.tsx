import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";

import type { AppConfig } from "../../api/types";
import { Button } from "../../components/Button";
import { Icon } from "../../components/Icon";
import { InkWaveform } from "../../components/InkWaveform";
import { formatBytes, formatDuration } from "../../lib/format";
import { useLeaveWarning } from "../../lib/useLeaveWarning";
import { recordingSupported, useRecorder } from "../../lib/useRecorder";
import styles from "./Panels.module.css";
import { LanguagePicker, useSpokenLanguage } from "./LanguagePicker";
import { SubmitProgress } from "./SubmitProgress";
import { useSubmitRecipe } from "./useSubmitRecipe";

const MIN_SECONDS = 5;

export function RecordPanel({ config }: { config: AppConfig }) {
  const [consent, setConsent] = useState(false);
  const rec = useRecorder(config.max_audio_seconds);
  const submit = useSubmitRecipe();
  const [language, setLanguage] = useSpokenLanguage(config.languages ?? []);
  const supported = recordingSupported();
  const recording = rec.status === "recording";
  const tooShort = !!rec.recording && rec.recording.seconds < MIN_SECONDS;
  useLeaveWarning(recording || !!rec.recording || submit.busy);

  return (
    <div className={styles.stack}>
      <div>
        <h2 className={styles.heading}>Record it while it's cooked</h2>
        <p className={styles.hint}>
          Put the phone near the stove and ask the cook to talk you through it: what goes in, how much, and how they know it's done.
          Up to {Math.round(config.max_audio_seconds / 60)} minutes.
        </p>
      </div>

      <LanguagePicker options={config.languages ?? []} value={language} onChange={setLanguage} disabled={recording || submit.busy} />

      <label className={styles.consent}>
        <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} disabled={recording} />
        <span>
          The person speaking knows they're being recorded and is happy for their recipe to be written down.
          The recording is deleted a day after it's processed.
        </span>
      </label>

      {!supported ? (
        <p className={styles.error} role="alert">
          <Icon name="alert" size={18} /> This browser can't record audio. Try Chrome, Edge or Safari, or use the Upload tab.
        </p>
      ) : null}

      {!rec.recording ? (
        <div className={styles.recorder}>
          <button
            type="button"
            className={styles.recordButton}
            onClick={recording ? rec.stop : rec.start}
            disabled={!supported || (!consent && !recording) || rec.status === "requesting"}
            aria-label={recording ? "Stop recording" : "Start recording"}
          >
            <AnimatePresence>
              {recording ? (
                <motion.span
                  className={styles.pulse}
                  initial={{ scale: 1, opacity: 0.8 }}
                  animate={{ scale: 1.35, opacity: 0 }}
                  transition={{ duration: 1.4, repeat: Infinity, ease: "easeOut" }}
                />
              ) : null}
            </AnimatePresence>
            <Icon name={recording ? "stop" : "mic"} size={40} strokeWidth={2} />
          </button>
          <div className={styles.timer} aria-live="off">
            {formatDuration(rec.seconds)} <small>/ {formatDuration(config.max_audio_seconds)}</small>
          </div>
          <InkWaveform analyser={rec.analyser} className={styles.wave} height={72} />
          <p className={styles.status} aria-live="polite">
            {rec.status === "requesting"
              ? "Asking for the microphone…"
              : recording
                ? "Listening… tap the button when the cooking talk is done."
                : consent
                  ? "Tap the red button to start."
                  : "Tick the consent box to start."}
          </p>
        </div>
      ) : (
        <div className={styles.preview}>
          <p className={styles.heading}>
            Recorded {formatDuration(rec.recording.seconds)} <small className={styles.counter}>({formatBytes(rec.recording.blob.size)})</small>
          </p>
          <audio controls src={rec.recording.url} preload="metadata" />
          {tooShort ? (
            <p className={styles.error} role="alert">
              <Icon name="alert" size={18} /> That's very short. A recipe usually needs at least a few sentences.
            </p>
          ) : null}
          <div className={`${styles.row} ${styles.spread}`}>
            <Button variant="secondary" icon="retry" onClick={rec.reset} disabled={submit.busy}>
              Record again
            </Button>
            <Button
              variant="accent"
              iconRight="arrowRight"
              busy={submit.busy}
              disabled={tooShort}
              onClick={() => rec.recording && submit.submitAudio(rec.recording.blob, rec.recording.mimeType, language)}
            >
              Write my recipe
            </Button>
          </div>
          <SubmitProgress state={submit.state} />
        </div>
      )}

      {rec.error ? (
        <p className={styles.error} role="alert">
          <Icon name="alert" size={18} /> {rec.error}
        </p>
      ) : null}
    </div>
  );
}
