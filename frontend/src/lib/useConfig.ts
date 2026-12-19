import { useEffect, useState } from "react";

import { api } from "../api/client";
import type { AppConfig } from "../api/types";

let cached: Promise<AppConfig> | null = null;

function load(): Promise<AppConfig> {
  cached ??= api.config().catch((err) => {
    cached = null; // allow a later retry
    throw err;
  });
  return cached;
}

export type ConfigState = { status: "loading" } | { status: "ready"; config: AppConfig } | { status: "error"; message: string };

export function useConfig(): ConfigState {
  const [state, setState] = useState<ConfigState>({ status: "loading" });
  useEffect(() => {
    let alive = true;
    load().then(
      (config) => alive && setState({ status: "ready", config }),
      (err: Error) => alive && setState({ status: "error", message: err.message }),
    );
    return () => {
      alive = false;
    };
  }, []);
  return state;
}
