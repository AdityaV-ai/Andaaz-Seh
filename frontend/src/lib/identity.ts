/**
 * The person's lightweight community identity: a display name and a secret token kept on this device.
 * Stands in for real accounts until they exist. Clearing site data forgets it.
 */
import { useSyncExternalStore } from "react";

const KEY = "andaaz.identity.v1";

export interface Identity {
  token: string;
  authorId: string;
  name: string;
}

const listeners = new Set<() => void>();
let cache: Identity | null | undefined;

function read(): Identity | null {
  if (cache !== undefined) return cache;
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "null");
    cache = v && typeof v.token === "string" && typeof v.name === "string" ? (v as Identity) : null;
  } catch {
    cache = null;
  }
  return cache;
}

export const identity = {
  get: read,
  token: () => read()?.token ?? null,
  set(next: Identity | null) {
    cache = next;
    try {
      if (next) localStorage.setItem(KEY, JSON.stringify(next));
      else localStorage.removeItem(KEY);
    } catch {
      // storage blocked: identity lasts for this page only
    }
    listeners.forEach((l) => l());
  },
  subscribe(l: () => void) {
    listeners.add(l);
    return () => listeners.delete(l);
  },
};

export function useIdentity(): Identity | null {
  return useSyncExternalStore(identity.subscribe, identity.get, () => null);
}
