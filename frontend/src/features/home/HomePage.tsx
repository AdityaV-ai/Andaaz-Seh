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
  { icon: "mic" as const, title: "Let them talk", body: "Record your mother, nani or the cook next door as they make the dish, in Hindi, English, Tamil, Bengali or any mix." },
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
          <h1 className={styles.title}>Recipes, the way they told them.</h1>
          <p className={styles.lede}>
            Record a family cook talking through a dish, in their own language. Andaaz Se writes it out as a recipe you can follow,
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
            <p className={styles.said}>
              “…phir <mark className={styles.hl} style={{ animationDelay: "0.8s" }}>thoda sa namak</mark>,{" "}
              <mark className={styles.hl} style={{ animationDelay: "1.4s" }}>chutki bhar haldi</mark>, aur{" "}
              <mark className={styles.hl} style={{ animationDelay: "2s" }}>jab jeera chatakne lage</mark> tab pyaaz daal do…”
            </p>
          </Paper>
          <Paper className={styles.writtenCard} ruled margin stain="a">
            <span className={styles.writtenLabel}>What we write</span>
            <ul className={styles.writtenList}>
              <li style={{ animationDelay: "1s" }}>
                <span className={`${styles.chip} ${styles.assumed}`}>½–1 tsp ?</span> Salt (namak)
              </li>
              <li style={{ animationDelay: "1.6s" }}>
                <span className={`${styles.chip} ${styles.assumed}`}>⅛–¼ tsp ?</span> Turmeric (haldi)
              </li>
              <li className={styles.cueLine} style={{ animationDelay: "2.2s" }}>
                <Icon name="ear" size={18} /> Add onions when the cumin crackles
              </li>
            </ul>
            <Stamp className={styles.heroStamp} rotate={-10}>Pakka?</Stamp>
          </Paper>
        </div>
      </section>

      <section className={styles.steps} aria-labelledby="how">
        <h2 id="how" className={styles.stepsTitle}>How it works</h2>
        <div className={styles.stepRow}>
          {STEPS.map((s) => (
            <article key={s.title} className={styles.step}>
              <Icon name={s.icon} size={24} className={styles.stepIcon} />
              <h3 className={styles.stepTitle}>{s.title}</h3>
              <p className={styles.stepBody}>{s.body}</p>
            </article>
          ))}
        </div>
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
