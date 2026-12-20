import { useState } from "react";

import type { LanguageOption } from "../../api/types";
import styles from "./Panels.module.css";

const KEY = "andaaz.spokenLanguage";

/** The language last chosen on this device (shared by Record and Upload). */
export function useSpokenLanguage(options: LanguageOption[]): [string, (code: string) => void] {
  const [code, setCode] = useState(() => {
    const saved = localStorage.getItem(KEY) ?? "auto";
    return saved === "auto" || options.some((o) => o.code === saved) ? saved : "auto";
  });
  const choose = (next: string) => {
    setCode(next);
    try {
      localStorage.setItem(KEY, next);
    } catch {
      /* private mode: just don't remember */
    }
  };
  return [code, choose];
}

/** "Which language will they speak?" Auto-detect is the default; choosing helps with short or mixed recordings. */
export function LanguagePicker({ options, value, onChange, disabled }: {
  options: LanguageOption[]; value: string; onChange: (code: string) => void; disabled?: boolean;
}) {
  if (!options.length) return null;
  return (
    <label className={styles.language}>
      <span>Spoken in</span>
      <select value={value} onChange={(e) => onChange(e.target.value)} disabled={disabled}>
        <option value="auto">Work it out from the recording</option>
        {options.map((o) => (
          <option key={o.code} value={o.code} lang={o.code}>
            {o.native === o.name ? o.name : `${o.native} · ${o.name}`}
          </option>
        ))}
      </select>
      <small>Mixed with English is fine. Picking the language helps with short recordings.</small>
    </label>
  );
}
