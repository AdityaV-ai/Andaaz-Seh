import { useEffect, useRef, useState } from "react";

import { Icon } from "./Icon";
import styles from "./EditableText.module.css";

interface Props {
  value: string | null;
  placeholder: string;
  label: string;
  maxLength: number;
  onSave: (value: string) => Promise<void>;
  className?: string;
  as?: "h1" | "p";
}

/** Text that turns into an input when you click the pencil. Enter saves, Escape cancels. */
export function EditableText({ value, placeholder, label, maxLength, onSave, className = "", as: Tag = "p" }: Props) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(value ?? "");
  const [saving, setSaving] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (editing) input.current?.select();
  }, [editing]);

  async function commit() {
    const next = draft.trim();
    if (next === (value ?? "")) return setEditing(false);
    setSaving(true);
    try {
      await onSave(next);
      setEditing(false);
    } catch {
      // the caller shows the error; stay in edit mode so nothing typed is lost
    } finally {
      setSaving(false);
    }
  }

  if (editing) {
    return (
      <form
        className={`${styles.form} ${className}`}
        onSubmit={(e) => {
          e.preventDefault();
          commit();
        }}
      >
        <input
          ref={input}
          className={styles.input}
          value={draft}
          maxLength={maxLength}
          aria-label={label}
          disabled={saving}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Escape") {
              setDraft(value ?? "");
              setEditing(false);
            }
          }}
          onBlur={commit}
        />
      </form>
    );
  }

  return (
    <Tag className={`${styles.text} ${className}`}>
      <span className={value ? undefined : styles.placeholder}>{value || placeholder}</span>
      <button
        type="button"
        className={`${styles.edit} no-print`}
        onClick={() => {
          setDraft(value ?? "");
          setEditing(true);
        }}
        aria-label={`Edit ${label.toLowerCase()}`}
      >
        <Icon name="pen" size={16} />
      </button>
    </Tag>
  );
}
