import { useRef, useState, type DragEvent } from "react";

import type { AppConfig } from "../../api/types";
import { Button } from "../../components/Button";
import { Icon } from "../../components/Icon";
import { formatBytes, formatDuration } from "../../lib/format";
import { useLeaveWarning } from "../../lib/useLeaveWarning";
import styles from "./Panels.module.css";
import { LanguagePicker, useSpokenLanguage } from "./LanguagePicker";
import { SubmitProgress } from "./SubmitProgress";
import { useSubmitRecipe } from "./useSubmitRecipe";

/** Browsers often leave File.type empty or vague for audio; fall back to the extension. */
const BY_EXTENSION: Record<string, string> = {
  // Raw .aac (ADTS) is deliberately absent: Amazon Transcribe needs AAC inside an MP4/M4A container.
  mp3: "audio/mpeg", m4a: "audio/mp4", mp4: "audio/mp4", wav: "audio/wav",
  webm: "audio/webm", ogg: "audio/ogg", oga: "audio/ogg", opus: "audio/ogg", flac: "audio/flac",
};

export function contentTypeFor(file: File, accepted: string[]): string | null {
  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  const declared = file.type.split(";")[0]?.trim().toLowerCase() ?? "";
  if (declared && accepted.includes(declared)) return declared;
  const guess = BY_EXTENSION[ext];
  return guess && accepted.includes(guess) ? guess : null;
}

function readDuration(file: File): Promise<number | null> {
  return new Promise((resolve) => {
    const url = URL.createObjectURL(file);
    const audio = new Audio();
    const done = (value: number | null) => {
      URL.revokeObjectURL(url);
      resolve(value);
    };
    audio.preload = "metadata";
    audio.onloadedmetadata = () => done(Number.isFinite(audio.duration) ? audio.duration : null);
    audio.onerror = () => done(null);
    audio.src = url;
  });
}

interface Picked {
  file: File;
  contentType: string;
  seconds: number | null;
}

export function UploadPanel({ config }: { config: AppConfig }) {
  const input = useRef<HTMLInputElement>(null);
  const [picked, setPicked] = useState<Picked | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [consent, setConsent] = useState(false);
  const submit = useSubmitRecipe();
  const [language, setLanguage] = useSpokenLanguage(config.languages ?? []);
  useLeaveWarning(submit.busy);

  async function choose(file: File | undefined) {
    submit.reset();
    setProblem(null);
    setPicked(null);
    if (!file) return;
    const contentType = contentTypeFor(file, config.accepted_audio_types);
    if (!contentType) return setProblem("That file type isn't supported. Use MP3, M4A, WAV, WebM, Ogg or FLAC.");
    if (file.size > config.max_upload_bytes) return setProblem(`That file is ${formatBytes(file.size)}. The limit is ${formatBytes(config.max_upload_bytes)}.`);
    if (file.size === 0) return setProblem("That file is empty.");
    const seconds = await readDuration(file);
    if (seconds !== null && seconds > config.max_audio_seconds + 1) {
      return setProblem(`That recording is ${formatDuration(seconds)} long. Please trim it to ${formatDuration(config.max_audio_seconds)} or less.`);
    }
    setPicked({ file, contentType, seconds });
  }

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    choose(e.dataTransfer.files[0]);
  };

  return (
    <div className={styles.stack}>
      <div>
        <h2 className={styles.heading}>Upload a voice note</h2>
        <p className={styles.hint}>
          A WhatsApp voice note from Mummy, a recording on your phone, anything up to {Math.round(config.max_audio_seconds / 60)} minutes and{" "}
          {formatBytes(config.max_upload_bytes)}.
        </p>
      </div>

      {!picked ? (
        <div
          className={`${styles.drop} ${dragging ? styles.dragging : ""}`}
          role="button"
          tabIndex={0}
          onClick={() => input.current?.click()}
          onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), input.current?.click())}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
        >
          <Icon name="upload" size={34} />
          <strong>Drop the recording here</strong>
          <small>or click to choose a file · MP3, M4A, WAV, WebM, Ogg</small>
        </div>
      ) : (
        <div className={styles.file}>
          <Icon name="mic" size={22} />
          <div>
            <strong>{picked.file.name}</strong>
            <small>
              {formatBytes(picked.file.size)}
              {picked.seconds !== null ? ` · ${formatDuration(picked.seconds)}` : ""}
            </small>
          </div>
          <Button variant="ghost" size="small" onClick={() => choose(undefined)} disabled={submit.busy} aria-label="Choose a different file">
            Change
          </Button>
        </div>
      )}
      <input
        ref={input}
        type="file"
        accept={[...config.accepted_audio_types, ".m4a", ".mp3", ".wav", ".webm", ".ogg", ".opus", ".flac"].join(",")}
        hidden
        onChange={(e) => {
          choose(e.target.files?.[0]);
          e.target.value = "";
        }}
      />

      {problem ? (
        <p className={styles.error} role="alert">
          <Icon name="alert" size={18} /> {problem}
        </p>
      ) : null}

      {picked ? (
        <>
          <LanguagePicker options={config.languages ?? []} value={language} onChange={setLanguage} disabled={submit.busy} />
          <label className={styles.consent}>
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            <span>The person speaking is happy for their recipe to be written down. The recording is deleted a day after it's processed.</span>
          </label>
          <div className={styles.row} style={{ justifyContent: "flex-end" }}>
            <Button
              variant="accent"
              iconRight="arrowRight"
              disabled={!consent}
              busy={submit.busy}
              onClick={() => submit.submitAudio(picked.file, picked.contentType, language)}
            >
              Write my recipe
            </Button>
          </div>
          <SubmitProgress state={submit.state} />
        </>
      ) : null}
    </div>
  );
}
