import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { Link } from "react-router";

import { api } from "../../api/client";
import type { RecipeSummary, Status } from "../../api/types";
import { Icon } from "../../components/Icon";
import { book } from "../../lib/book";
import { relativeDate } from "../../lib/format";
import styles from "./RecipeShelf.module.css";

const STATUS_TEXT: Record<Status, string> = {
  UPLOADING: "Uploading…",
  TRANSCRIBING: "Listening…",
  STRUCTURING: "Writing…",
  READY: "",
  FAILED: "Couldn't finish",
};

type ShelfState = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; items: RecipeSummary[] };

export function useShelf(ids: string[]): ShelfState {
  const [state, setState] = useState<ShelfState>({ status: "loading" });
  const key = ids.join(",");
  useEffect(() => {
    let alive = true;
    const wanted = key ? key.split(",") : [];
    if (!wanted.length) {
      setState({ status: "ready", items: [] });
      return;
    }
    api.book(wanted).then(
      (items) => {
        if (!alive) return;
        book.keepOnly(new Set(items.map((i) => i.recipe_id)));
        setState({ status: "ready", items });
      },
      (err: Error) => alive && setState({ status: "error", message: err.message }),
    );
    return () => {
      alive = false;
    };
  }, [key]);
  return state;
}

interface ShelfProps {
  items: RecipeSummary[];
  onRemove?: (id: string) => void;
}

/** Recipe index cards, slightly askew, like cards tucked into a book. */
export function RecipeShelf({ items, onRemove }: ShelfProps) {
  return (
    <ul className={styles.shelf}>
      {items.map((r, i) => (
        <motion.li
          key={r.recipe_id}
          className={styles.item}
          style={{ ["--tilt" as string]: `${((i * 7) % 5) - 2}deg` }}
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: Math.min(i, 8) * 0.04 }}
        >
          <Link to={`/r/${r.recipe_id}`} className={styles.card}>
            <span className={styles.title}>
              {r.title ?? (r.status === "READY" ? "Untitled recipe" : r.status === "FAILED" ? "An unfinished recipe" : "A recipe in progress")}
            </span>
            <span className={styles.meta}>
              {r.status === "READY" ? (
                <>
                  {r.ingredient_count} ingredients · {r.step_count} steps
                </>
              ) : (
                <span className={r.status === "FAILED" ? styles.failed : styles.working}>{STATUS_TEXT[r.status]}</span>
              )}
            </span>
            <span className={styles.foot}>
              <span>{relativeDate(r.created_at)}</span>
              {r.status === "READY" && r.pending_confirmations > 0 ? (
                <span className={styles.pending}>{r.pending_confirmations} to confirm</span>
              ) : null}
            </span>
          </Link>
          {onRemove ? (
            <button type="button" className={styles.remove} onClick={() => onRemove(r.recipe_id)} aria-label={`Remove ${r.title ?? "recipe"} from this device's book`}>
              <Icon name="close" size={14} />
            </button>
          ) : null}
        </motion.li>
      ))}
    </ul>
  );
}
