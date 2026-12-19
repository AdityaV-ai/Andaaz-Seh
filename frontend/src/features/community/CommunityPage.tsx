import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { Link } from "react-router";

import { ApiError, api } from "../../api/client";
import type { CommunityCard } from "../../api/types";
import { LinkButton } from "../../components/Button";
import { CueIcon } from "../../components/CueIcon";
import { EditableText } from "../../components/EditableText";
import { Icon } from "../../components/Icon";
import { useToast } from "../../components/Toast";
import { pageEnter } from "../../design/motion";
import { relativeDate, languageList } from "../../lib/format";
import { identity, useIdentity } from "../../lib/identity";
import styles from "./CommunityPage.module.css";

type Sort = "new" | "loved";
const LANGS = [
  { code: "", label: "All" },
  { code: "hi", label: "Hindi" },
  { code: "en", label: "English" },
];

type FeedState = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; items: CommunityCard[] };

export function CommunityPage() {
  const me = useIdentity();
  const toast = useToast();
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  const [lang, setLang] = useState("");
  const [sort, setSort] = useState<Sort>("new");
  const [feed, setFeed] = useState<FeedState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const t = window.setTimeout(() => setDebounced(query.trim()), 300);
    return () => window.clearTimeout(t);
  }, [query]);

  useEffect(() => {
    let alive = true;
    setFeed((prev) => (prev.status === "ready" ? prev : { status: "loading" }));
    api.community({ q: debounced, lang, sort }).then(
      (items) => alive && setFeed({ status: "ready", items }),
      (err: Error) => alive && setFeed({ status: "error", message: err.message }),
    );
    return () => {
      alive = false;
    };
  }, [debounced, lang, sort, attempt]);

  const filtering = Boolean(debounced || lang);

  return (
    <motion.div variants={pageEnter} initial="hidden" animate="show">
      <header className={styles.head}>
        <p className={styles.eyebrow}>The community kitchen</p>
        <h1 className={styles.title}>
          Sabki <em>rasoi</em>
        </h1>
        <p className={styles.lede}>
          Recipes families chose to share: written down from how they were told, with every guessed amount confirmed by the
          people who cook them.
        </p>
        {me ? (
          <div className={styles.me}>
            <Icon name="people" size={16} />
            <span>Sharing as</span>
            <EditableText
              className={styles.meName}
              value={me.name}
              placeholder="your name"
              label="Your name"
              maxLength={40}
              onSave={async (name) => {
                try {
                  const updated = await api.renameMe(name);
                  identity.set({ ...me, name: updated.display_name });
                  toast("Name updated. New posts will use it.", "success");
                } catch (err) {
                  toast(err instanceof ApiError ? err.message : "Couldn't rename.", "error");
                  throw err;
                }
              }}
            />
          </div>
        ) : null}
      </header>

      <div className={styles.controls} role="search">
        <label className={styles.search}>
          <Icon name="search" size={18} />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search dal, paneer, haldi, Nani…"
            aria-label="Search shared recipes"
          />
        </label>
        <div className={styles.chips} role="group" aria-label="Language">
          {LANGS.map((l) => (
            <button key={l.code} type="button" aria-pressed={lang === l.code} className={`${styles.chip} ${lang === l.code ? styles.chipOn : ""}`} onClick={() => setLang(l.code)}>
              {l.label}
            </button>
          ))}
        </div>
        <div className={styles.chips} role="group" aria-label="Sort">
          <button type="button" aria-pressed={sort === "new"} className={`${styles.chip} ${sort === "new" ? styles.chipOn : ""}`} onClick={() => setSort("new")}>
            Newest
          </button>
          <button type="button" aria-pressed={sort === "loved"} className={`${styles.chip} ${sort === "loved" ? styles.chipOn : ""}`} onClick={() => setSort("loved")}>
            <Icon name="heart" size={14} /> Most loved
          </button>
        </div>
      </div>

      {feed.status === "loading" ? (
        <ul className={styles.grid} aria-busy="true">
          {Array.from({ length: 6 }, (_, i) => (
            <li key={i} className={styles.skeleton} />
          ))}
        </ul>
      ) : null}

      {feed.status === "error" ? (
        <div className={styles.empty} role="alert">
          <p>{feed.message}</p>
          <button type="button" className={styles.retry} onClick={() => setAttempt((n) => n + 1)}>Try again</button>
        </div>
      ) : null}

      {feed.status === "ready" && feed.items.length === 0 ? (
        <div className={styles.empty}>
          <Icon name="book" size={34} />
          {filtering ? (
            <p>Nothing matches that yet. Try another dish or ingredient.</p>
          ) : (
            <>
              <p>No one has shared a recipe yet. Yours could be the first page in the community book.</p>
              <LinkButton to="/book" variant="onTable" icon="book">Share one from my recipe book</LinkButton>
            </>
          )}
        </div>
      ) : null}

      {feed.status === "ready" && feed.items.length ? (
        <ul className={styles.grid}>
          {feed.items.map((card, i) => (
            <motion.li
              key={card.recipe_id}
              initial={{ opacity: 0, y: 14, rotate: 0 }}
              animate={{ opacity: 1, y: 0, rotate: ((i * 5) % 3) - 1 }}
              transition={{ delay: Math.min(i, 10) * 0.04 }}
              className={styles.item}
            >
              <Card card={card} />
            </motion.li>
          ))}
        </ul>
      ) : null}
    </motion.div>
  );
}

function Card({ card }: { card: CommunityCard }) {
  return (
    <Link to={`/r/${card.recipe_id}`} className={styles.card}>
      <span className={styles.pin} aria-hidden />
      <span className={styles.cardTitle}>{card.title ?? "Untitled recipe"}</span>
      {card.cook_name ? <span className={styles.kitchen}>from the kitchen of {card.cook_name}</span> : null}
      <span className={styles.highlights}>
        {card.highlights.map((h) => (
          <span key={h} className={styles.highlight}>{h}</span>
        ))}
        {card.ingredient_count > card.highlights.length ? (
          <span className={styles.more}>+{card.ingredient_count - card.highlights.length}</span>
        ) : null}
      </span>
      <span className={styles.cardFoot}>
        <span className={styles.by}>
          shared by <strong>{card.author_name ?? "someone"}</strong> · {card.published_at ? relativeDate(card.published_at) : ""}
        </span>
        <span className={styles.stats}>
          {card.cue_types.map((c) => (
            <span key={c} className={styles.cue} title={`Has ${c} cues`}>
              <CueIcon type={c} size={15} />
            </span>
          ))}
          {card.languages.length ? <span className={styles.lang}>{languageList(card.languages)}</span> : null}
          <span className={styles.stat} aria-label={`${card.love_count} loves`}>
            <Icon name="heart" size={15} /> {card.love_count}
          </span>
          <span className={styles.stat} aria-label={`${card.comment_count} comments`}>
            <Icon name="chat" size={15} /> {card.comment_count}
          </span>
        </span>
      </span>
    </Link>
  );
}
