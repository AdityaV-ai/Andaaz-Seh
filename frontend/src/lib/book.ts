/**
 * "My recipe book" on this device: the ids of recipes created here, newest first.
 * Until accounts exist (Phase E), this is how a person finds their recipes again.
 */
import { useSyncExternalStore } from "react";

const KEY = "andaaz.book.v1";
const LIMIT = 100;
const listeners = new Set<() => void>();
let cache: string[] | null = null;

function read(): string[] {
  if (cache) return cache;
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    cache = Array.isArray(parsed) ? parsed.filter((x): x is string => typeof x === "string") : [];
  } catch {
    cache = [];
  }
  return cache;
}

function write(ids: string[]): void {
  cache = ids.slice(0, LIMIT);
  try {
    localStorage.setItem(KEY, JSON.stringify(cache));
  } catch {
    // Storage full or blocked (private mode): the book just won't persist across visits.
  }
  listeners.forEach((l) => l());
}

export const book = {
  ids: read,
  add(id: string) {
    write([id, ...read().filter((x) => x !== id)]);
  },
  remove(id: string) {
    write(read().filter((x) => x !== id));
  },
  has(id: string) {
    return read().includes(id);
  },
  /** Drop ids the server no longer knows (expired drafts). */
  keepOnly(known: Set<string>) {
    const next = read().filter((x) => known.has(x));
    if (next.length !== read().length) write(next);
  },
  subscribe(listener: () => void) {
    listeners.add(listener);
    const onStorage = (e: StorageEvent) => {
      if (e.key === KEY) {
        cache = null;
        listener();
      }
    };
    window.addEventListener("storage", onStorage);
    return () => {
      listeners.delete(listener);
      window.removeEventListener("storage", onStorage);
    };
  },
};

export function useBookIds(): string[] {
  return useSyncExternalStore(book.subscribe, book.ids, () => []);
}
