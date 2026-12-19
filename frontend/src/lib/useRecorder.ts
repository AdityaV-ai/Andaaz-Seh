import { useCallback, useEffect, useRef, useState } from "react";

/** Recording formats in order of preference. Transcribe accepts WebM/Opus, Ogg and MP4/AAC. */
const PREFERRED_TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"];

export type RecorderStatus = "idle" | "requesting" | "recording" | "stopped" | "error";

export interface Recording {
  blob: Blob;
  url: string;
  mimeType: string;
  seconds: number;
}

function pickMimeType(): string | undefined {
  if (typeof MediaRecorder === "undefined") return undefined;
  return PREFERRED_TYPES.find((t) => MediaRecorder.isTypeSupported(t));
}

export function recordingSupported(): boolean {
  return typeof navigator !== "undefined" && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== "undefined";
}

/**
 * Microphone recording with a live analyser for the waveform and a hard time limit.
 */
export function useRecorder(maxSeconds: number) {
  const [status, setStatus] = useState<RecorderStatus>("idle");
  const [error, setError] = useState<string | null>(null);
  const [seconds, setSeconds] = useState(0);
  const [recording, setRecording] = useState<Recording | null>(null);
  const [analyser, setAnalyser] = useState<AnalyserNode | null>(null);

  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const audioCtx = useRef<AudioContext | null>(null);
  const chunks = useRef<Blob[]>([]);
  const startedAt = useRef(0);
  const tick = useRef<number | undefined>(undefined);
  const mounted = useRef(true);

  const cleanupStream = useCallback(() => {
    window.clearInterval(tick.current);
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    audioCtx.current?.close().catch(() => undefined);
    audioCtx.current = null;
    setAnalyser(null);
  }, []);

  const stop = useCallback(() => {
    if (recorder.current?.state === "recording") recorder.current.stop();
  }, []);

  const start = useCallback(async () => {
    setError(null);
    if (!recordingSupported()) {
      setStatus("error");
      setError("This browser can't record audio. Try Chrome, Edge or Safari, or upload a recording instead.");
      return;
    }
    setStatus("requesting");
    try {
      const media = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      if (!mounted.current) {
        // The user left while the permission prompt was open: release the mic straight away.
        media.getTracks().forEach((t) => t.stop());
        return;
      }
      stream.current = media;
      const mimeType = pickMimeType();
      const rec = new MediaRecorder(media, mimeType ? { mimeType, audioBitsPerSecond: 64_000 } : undefined);
      recorder.current = rec;
      chunks.current = [];

      const ctx = new AudioContext();
      const node = ctx.createAnalyser();
      node.fftSize = 1024;
      ctx.createMediaStreamSource(media).connect(node);
      audioCtx.current = ctx;
      setAnalyser(node);

      rec.ondataavailable = (e) => {
        if (e.data.size) chunks.current.push(e.data);
      };
      rec.onstop = () => {
        const type = rec.mimeType || mimeType || "audio/webm";
        const blob = new Blob(chunks.current, { type });
        const elapsed = (performance.now() - startedAt.current) / 1000;
        setRecording((old) => {
          if (old) URL.revokeObjectURL(old.url);
          return { blob, url: URL.createObjectURL(blob), mimeType: type, seconds: elapsed };
        });
        setStatus("stopped");
        cleanupStream();
      };

      rec.start(1000);
      startedAt.current = performance.now();
      setSeconds(0);
      setStatus("recording");
      tick.current = window.setInterval(() => {
        const s = (performance.now() - startedAt.current) / 1000;
        setSeconds(s);
        if (s >= maxSeconds) stop();
      }, 250);
    } catch (err) {
      cleanupStream();
      setStatus("error");
      const name = (err as DOMException)?.name;
      setError(
        name === "NotAllowedError"
          ? "Microphone access was blocked. Allow it in the browser's address bar, then try again."
          : name === "NotFoundError"
            ? "No microphone was found. Plug one in, or upload a recording instead."
            : "We couldn't start the microphone. Please try again.",
      );
    }
  }, [cleanupStream, maxSeconds, stop]);

  const reset = useCallback(() => {
    setRecording((old) => {
      if (old) URL.revokeObjectURL(old.url);
      return null;
    });
    setSeconds(0);
    setError(null);
    setStatus("idle");
  }, []);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (recorder.current?.state === "recording") {
        recorder.current.onstop = null;
        recorder.current.stop();
      }
      cleanupStream();
    };
  }, [cleanupStream]);

  return { status, error, seconds, recording, analyser, start, stop, reset };
}
