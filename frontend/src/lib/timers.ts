import { useCallback, useEffect, useRef, useState } from "react";

const WORDS: Record<string, number> = {
  one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, fifteen: 15, twenty: 20,
  thirty: 30, half: 0.5, ek: 1, do: 2, teen: 3, char: 4, chaar: 4, paanch: 5, panch: 5, chhe: 6, saat: 7, aath: 8,
  nau: 9, das: 10, dus: 10, pandrah: 15, bees: 20, tees: 30, aadha: 0.5, dedh: 1.5, dhai: 2.5,
  "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "दस": 10, "आधा": 0.5,
};

/**
 * Seconds in a spoken duration ("paanch minute", "10-12 min", "2 hours").
 * Returns null for things that aren't clock time (pressure-cooker whistles) or can't be read.
 * For a range, the lower bound is used: it's better to check early than to burn the food.
 */
export function parseDurationSeconds(hint: string | null | undefined): number | null {
  if (!hint) return null;
  const text = hint.toLowerCase();
  const unit = /(sec|second|सेकंड)/.test(text) ? 1 : /(hour|ghant|घंट)/.test(text) ? 3600 : /(min|मिनट)/.test(text) ? 60 : null;
  if (!unit) return null;
  const digits = text.match(/\d+(?:\.\d+)?/);
  let value: number | undefined = digits ? Number(digits[0]) : undefined;
  if (value === undefined) {
    const word = text.split(/[\s-]+/).find((w) => w in WORDS);
    value = word ? WORDS[word] : undefined;
  }
  if (value === undefined || !Number.isFinite(value) || value <= 0) return null;
  const seconds = Math.round(value * unit);
  return seconds <= 6 * 3600 ? seconds : null;
}

export interface Timer {
  id: string;
  label: string;
  total: number;
  /** epoch ms when it rings, while running */
  endsAt: number | null;
  /** seconds left, while paused */
  pausedLeft: number | null;
  done: boolean;
}

function chime() {
  try {
    const ctx = new AudioContext();
    [0, 0.35, 0.7].forEach((t) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.frequency.value = 880;
      gain.gain.setValueAtTime(0.0001, ctx.currentTime + t);
      gain.gain.exponentialRampToValueAtTime(0.3, ctx.currentTime + t + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + t + 0.3);
      osc.connect(gain).connect(ctx.destination);
      osc.start(ctx.currentTime + t);
      osc.stop(ctx.currentTime + t + 0.32);
    });
    window.setTimeout(() => ctx.close(), 1500);
  } catch {
    // no audio available; the visual alert still shows
  }
  navigator.vibrate?.([200, 100, 200]);
}

/** Several kitchen timers at once; keeps time with wall-clock deadlines so it stays right in background tabs. */
export function useTimers(onDone: (t: Timer) => void) {
  const [timers, setTimers] = useState<Timer[]>([]);
  const [, setTick] = useState(0);
  const doneRef = useRef(onDone);
  const timersRef = useRef(timers);
  useEffect(() => {
    doneRef.current = onDone;
    timersRef.current = timers;
  });

  const running = timers.some((t) => t.endsAt && !t.done);
  useEffect(() => {
    if (!running) return;
    const id = window.setInterval(() => {
      setTick((n) => n + 1);
      const now = Date.now();
      const due = timersRef.current.filter((t) => t.endsAt && !t.done && now >= t.endsAt);
      if (!due.length) return;
      const ids = new Set(due.map((t) => t.id));
      setTimers((all) => all.map((t) => (ids.has(t.id) ? { ...t, done: true, endsAt: null, pausedLeft: 0 } : t)));
      chime();
      due.forEach((t) => doneRef.current(t));
    }, 500);
    return () => window.clearInterval(id);
  }, [running]);

  const start = useCallback((id: string, label: string, seconds: number) => {
    setTimers((all) => [
      ...all.filter((t) => t.id !== id),
      { id, label, total: seconds, endsAt: Date.now() + seconds * 1000, pausedLeft: null, done: false },
    ]);
  }, []);

  const toggle = useCallback((id: string) => {
    setTimers((all) =>
      all.map((t) => {
        if (t.id !== id || t.done) return t;
        if (t.endsAt) return { ...t, endsAt: null, pausedLeft: Math.max(0, (t.endsAt - Date.now()) / 1000) };
        return { ...t, endsAt: Date.now() + (t.pausedLeft ?? t.total) * 1000, pausedLeft: null };
      }),
    );
  }, []);

  const remove = useCallback((id: string) => setTimers((all) => all.filter((t) => t.id !== id)), []);

  const left = (t: Timer) => (t.done ? 0 : t.endsAt ? Math.max(0, (t.endsAt - Date.now()) / 1000) : (t.pausedLeft ?? t.total));

  return { timers, start, toggle, remove, left };
}
