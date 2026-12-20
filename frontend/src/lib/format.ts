import type { ApproxRange, Confirmation, Ingredient, Quantity } from "../api/types";

const FRACTIONS: [number, string][] = [
  [0.125, "⅛"], [0.25, "¼"], [1 / 3, "⅓"], [0.5, "½"], [2 / 3, "⅔"], [0.75, "¾"],
];

export function formatNumber(n: number): string {
  if (!Number.isFinite(n)) return "";
  const whole = Math.floor(n + 1e-9);
  const frac = n - whole;
  if (frac < 0.02) return String(whole);
  const match = FRACTIONS.find(([v]) => Math.abs(v - frac) < 0.02);
  if (match) return whole ? `${whole}${match[1]}` : match[1];
  return String(Math.round(n * 100) / 100);
}

const PLURAL: Record<string, string> = {
  cup: "cups", piece: "pieces", clove: "cloves", glass: "glasses", pinch: "pinches",
  handful: "handfuls", sprig: "sprigs", leaf: "leaves", inch: "inches", katori: "katoris",
};

export function formatUnit(unit: string, amount: number): string {
  return amount > 1 && PLURAL[unit] ? PLURAL[unit] : unit;
}

export function formatRange(r: ApproxRange): string {
  const unitFor = formatUnit(r.unit, r.max);
  if (Math.abs(r.max - r.min) < 1e-9) return `${formatNumber(r.min)} ${unitFor}`;
  return `${formatNumber(r.min)}–${formatNumber(r.max)} ${unitFor}`;
}

export type AmountState = "precise" | "assumed" | "missing" | "confirmed";

export interface Amount {
  state: AmountState;
  /** What to print on the chip. */
  label: string;
  /** What the cook actually said, when it differs from the label. */
  spoken: string | null;
}

/** The amount to show for an ingredient: the user's confirmation wins over the model's suggestion. */
export function amountFor(ing: Ingredient, confirmation: Confirmation | undefined): Amount {
  const spoken = ing.quantity.text;
  if (confirmation) {
    const label = confirmation.approx ? formatRange(confirmation.approx) : (confirmation.text ?? "");
    return { state: "confirmed", label, spoken };
  }
  const q: Quantity = ing.quantity;
  if (!q.text && !q.approx) return { state: "missing", label: "amount?", spoken: null };
  const label = q.approx ? formatRange(q.approx) : (q.text ?? "");
  const state = ing.needs_confirmation ? "assumed" : "precise";
  // Show the spoken words only when we interpreted them ("thoda sa" -> ½–1 tsp), not for plain counts.
  return { state, label, spoken: state === "assumed" && spoken && spoken !== label ? spoken : null };
}

const LANGUAGE_NAMES: Record<string, string> = { "hi-IN": "Hindi", "en-IN": "English", "en-US": "English", "en-GB": "English" };

export function languageList(codes: string[]): string {
  const base: Record<string, string> = { hi: "Hindi", en: "English", ur: "Urdu", pa: "Punjabi", mr: "Marathi", ta: "Tamil", te: "Telugu", bn: "Bengali", gu: "Gujarati", kn: "Kannada", ml: "Malayalam", as: "Assamese", ne: "Nepali", or: "Odia" };
  const names = [...new Set(codes.filter(Boolean).map((c) => LANGUAGE_NAMES[c] ?? base[c.split("-")[0] ?? ""] ?? c))];
  return names.join(" · ");
}

export function extractorLabel(name: string): string {
  if (name.startsWith("bedrock:")) return "Written by Claude on Amazon Bedrock";
  if (name === "offline-rules") return "Written by the offline reader";
  return `Written by ${name}`;
}

export function relativeDate(iso: string, now: Date = new Date()): string {
  const then = new Date(iso);
  const days = Math.floor((now.getTime() - then.getTime()) / 86_400_000);
  if (days <= 0) return "Today";
  if (days === 1) return "Yesterday";
  if (days < 7) return `${days} days ago`;
  return then.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

export function formatDuration(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
