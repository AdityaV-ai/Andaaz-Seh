/** Helpers for showing a transcript: splitting off the English translation and finding the quoted words. */

/** Headings the backend puts in front of an added English translation (Whisper for recordings, YouTube for captions). */
const TRANSLATION_HEADERS = ["English translation (by Whisper):", "English translation (by YouTube):"];

export interface TranscriptParts {
  /** The words as spoken (or written), in their own language. */
  original: string;
  /** An English translation that was added for reading, if any. */
  translation: string | null;
  /** Offset of the translation inside the full transcript. */
  translationAt: number;
}

export function splitTranscript(text: string): TranscriptParts {
  for (const header of TRANSLATION_HEADERS) {
    const at = text.indexOf(header);
    if (at >= 0) {
      const start = at + header.length;
      return { original: text.slice(0, at).trimEnd(), translation: text.slice(start).trim(), translationAt: start };
    }
  }
  return { original: text, translation: null, translationAt: -1 };
}

export interface QuoteSpan {
  key: string;
  start: number;
  end: number;
}

/**
 * Where each quote sits in `text` (case-insensitive, whitespace-tolerant). Quotes that can't be found, or
 * that overlap one found earlier, are left out. Result is sorted by position.
 */
export function findQuotes(text: string, quotes: [string, string][]): QuoteSpan[] {
  const lower = text.toLowerCase();
  const taken: QuoteSpan[] = [];
  for (const [key, quote] of quotes) {
    const q = quote.trim().toLowerCase();
    if (q.length < 2) continue;
    let from = 0;
    while (from <= lower.length) {
      const idx = indexLoose(lower, q, from);
      if (!idx) break;
      const [start, end] = idx;
      if (!taken.some((s) => start < s.end && end > s.start)) {
        taken.push({ key, start, end });
        break;
      }
      from = start + 1;
    }
  }
  return taken.sort((a, b) => a.start - b.start);
}

/** indexOf that lets any run of whitespace in the quote match any run of whitespace in the text. */
function indexLoose(text: string, quote: string, from: number): [number, number] | null {
  const exact = text.indexOf(quote, from);
  if (exact >= 0) return [exact, exact + quote.length];
  const pattern = quote
    .split(/\s+/)
    .filter(Boolean)
    .map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
    .join("\\s+");
  if (!pattern) return null;
  const re = new RegExp(pattern, "g");
  re.lastIndex = from;
  const m = re.exec(text);
  return m ? [m.index, m.index + m[0].length] : null;
}
