import { AnimatePresence, motion } from "motion/react";
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";

import { ApiError, ensureIdentity } from "../api/client";
import { identity } from "../lib/identity";
import { Button } from "./Button";
import styles from "./NameDialog.module.css";
import { Paper } from "./Paper";

type Ask = (reason: string) => Promise<boolean>;

const NameContext = createContext<Ask>(async () => false);

/**
 * `const askName = useAskName(); if (await askName("to share this recipe")) …`
 * Resolves true immediately if this device already has a name; otherwise asks for one.
 */
export function useAskName(): Ask {
  return useContext(NameContext);
}

export function NameDialogProvider({ children }: { children: ReactNode }) {
  const [reason, setReason] = useState<string | null>(null);
  const resolver = useRef<((ok: boolean) => void) | null>(null);

  const ask = useCallback<Ask>((why) => {
    if (identity.get()) return Promise.resolve(true);
    setReason(why);
    return new Promise<boolean>((resolve) => {
      resolver.current = resolve;
    });
  }, []);

  const close = (ok: boolean) => {
    resolver.current?.(ok);
    resolver.current = null;
    setReason(null);
  };

  return (
    <NameContext.Provider value={ask}>
      {children}
      <AnimatePresence>{reason ? <Dialog reason={reason} onClose={close} /> : null}</AnimatePresence>
    </NameContext.Provider>
  );
}

function Dialog({ reason, onClose }: { reason: string; onClose: (ok: boolean) => void }) {
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    input.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function save() {
    if (!name.trim()) return setError("Please write a name.");
    setBusy(true);
    try {
      await ensureIdentity(name);
      onClose(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't save that. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <motion.div className={styles.backdrop} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => onClose(false)}>
      <motion.div
        role="dialog"
        aria-modal="true"
        aria-labelledby="name-title"
        initial={{ y: 24, opacity: 0, rotate: -1 }}
        animate={{ y: 0, opacity: 1, rotate: 0 }}
        exit={{ y: 12, opacity: 0 }}
        onClick={(e) => e.stopPropagation()}
        className={styles.wrap}
      >
        <Paper className={styles.card} ruled stain="b">
          <h2 id="name-title" className={styles.title}>What should we call you?</h2>
          <p className={styles.body}>
            You'll need a name {reason}. It appears next to what you share, and it's remembered on this device. No email, no password.
          </p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              save();
            }}
          >
            <input
              ref={input}
              className={styles.input}
              value={name}
              maxLength={40}
              placeholder="e.g. Aditi from Lucknow"
              aria-label="Your name"
              onChange={(e) => setName(e.target.value)}
            />
            {error ? <p className={styles.error} role="alert">{error}</p> : null}
            <div className={styles.actions}>
              <Button variant="ghost" onClick={() => onClose(false)}>Not now</Button>
              <Button type="submit" variant="accent" busy={busy}>Continue</Button>
            </div>
          </form>
        </Paper>
      </motion.div>
    </motion.div>
  );
}
