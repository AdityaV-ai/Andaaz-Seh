import { motion } from "motion/react";

import { Button, LinkButton } from "../../components/Button";
import { Icon } from "../../components/Icon";
import { Paper } from "../../components/Paper";
import { Stamp } from "../../components/Stamp";
import { pageEnter } from "../../design/motion";
import { useBookIds } from "../../lib/book";
import { useConfig } from "../../lib/useConfig";
import { RecipeShelf, useShelf } from "../book/RecipeShelf";
import styles from "./HomePage.module.css";

const STEPS = [
  { icon: "mic" as const, title: "Let them talk", body: "Record your mother, nani or the cook next door as they make the dish, in Hindi, English or both." },
  { icon: "pen" as const, title: "We write it down", body: "Ingredients, steps, and the little signs: the crackle of jeera, onions turning golden, oil leaving the masala." },
  { icon: "check" as const, title: "You settle the andaaz", body: "“Thoda sa” becomes a range we mark in amber. Nothing is guessed silently; you confirm each one." },
];

export function HomePage() {
  const config = useConfig();
  const voice = config.status === "ready" ? config.config.voice : true;
  const videoOn = config.status === "ready" && config.config.video;
  const ids = useBookIds();
  const shelf = useShelf(ids.slice(0, 8));

  return (
    <motion.div variants={pageEnter} initial="hidden" animate="show">
      <section className={styles.hero}>
        <div className={styles.copy}>
          <p className={styles.eyebrow}>For recipes that were never written down</p>
          <h1 className={styles.title}>
            Recipes, the way <em>they</em> told them.
          </h1>
          <p className={styles.lede}>
            Record a family cook talking through a dish. Andaaz Se writes it out as a recipe you can follow,
            turns <span className={styles.hand}>“bas andaaz se”</span> into honest amounts, and shows you exactly which words each line came from.
          </p>

          <div className={styles.actions}>
            {voice ? (
              <LinkButton to="/new?mode=record" variant="accent" size="large" icon="mic">
                Record a recipe
              </LinkButton>
            ) : (
              <Button variant="accent" size="large" icon="mic" disabled aria-describedby="voice-note">
                Record a recipe
              </Button>
            )}
            <div className={styles.secondary}>
              {voice ? (
                <LinkButton to="/new?mode=upload" variant="onTableGhost" icon="upload">
                  Upload a recording
                </LinkButton>
              ) : null}
              <LinkButton to="/new?mode=write" variant={voice ? "onTableGhost" : "onTable"} icon="pen">
                Write it out instead
              </LinkButton>
              {videoOn ? (
                <LinkButton to="/new?mode=video" variant="onTableGhost" icon="play">
                  From a cooking video
                </LinkButton>
              ) : null}
            </div>
          </div>
          {!voice ? (
            <p id="voice-note" className={styles.note}>
              Voice recipes switch on once this server is connected to Amazon Transcribe. Until then, you can type or paste a recipe.
            </p>
          ) : null}
          {config.status === "error" ? (
            <p className={styles.note} role="alert">{config.message}</p>
          ) : null}
        </div>

        <div className={styles.illustration} aria-hidden>
          <Paper className={styles.saidCard} stain="b">
            <span className={styles.saidLabel}>What Dadi said</span>
            <p className={styles.said}>“…phir thoda sa namak, chutki bhar haldi, aur jab jeera chatakne lage tab pyaaz daal do…”</p>
          </Paper>
          <Paper className={styles.writtenCard} ruled margin stain="a">
            <span className={styles.writtenLabel}>What we write</span>
            <ul className={styles.writtenList}>
              <li>
                <span className={`${styles.chip} ${styles.assumed}`}>½–1 tsp ?</span> Salt (namak)
              </li>
              <li>
                <span className={`${styles.chip} ${styles.assumed}`}>⅛–¼ tsp ?</span> Turmeric (haldi)
              </li>
              <li className={styles.cueLine}>
                <Icon name="ear" size={18} /> Add onions when the cumin crackles
              </li>
            </ul>
            <Stamp className={styles.heroStamp} rotate={-10}>Pakka?</Stamp>
          </Paper>
        </div>
      </section>

      <section className={styles.steps} aria-labelledby="how">
        <h2 id="how" className="visually-hidden">How it works</h2>
        {STEPS.map((s, i) => (
          <Paper key={s.title} className={styles.step} as="article">
            <span className={styles.stepNum}>{i + 1}</span>
            <Icon name={s.icon} size={26} className={styles.stepIcon} />
            <h3 className={styles.stepTitle}>{s.title}</h3>
            <p className={styles.stepBody}>{s.body}</p>
          </Paper>
        ))}
      </section>

      {ids.length > 0 ? (
        <section className={styles.recent} aria-labelledby="recent">
          <div className={styles.recentHead}>
            <h2 id="recent">From your recipe book</h2>
            <LinkButton to="/book" variant="onTableGhost" size="small" iconRight="arrowRight">
              See all
            </LinkButton>
          </div>
          {shelf.status === "ready" ? <RecipeShelf items={shelf.items.slice(0, 4)} /> : null}
          {shelf.status === "error" ? <p className={styles.note}>{shelf.message}</p> : null}
        </section>
      ) : null}
    </motion.div>
  );
}
