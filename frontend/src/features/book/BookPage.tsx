import { motion } from "motion/react";

import { LinkButton } from "../../components/Button";
import { Paper } from "../../components/Paper";
import { useToast } from "../../components/Toast";
import { pageEnter } from "../../design/motion";
import { book, useBookIds } from "../../lib/book";
import styles from "./BookPage.module.css";
import { RecipeShelf, useShelf } from "./RecipeShelf";

export function BookPage() {
  const ids = useBookIds();
  const shelf = useShelf(ids);
  const toast = useToast();

  return (
    <motion.div variants={pageEnter} initial="hidden" animate="show">
      <header className={styles.head}>
        <div>
          <h1>My recipe book</h1>
          <p>Recipes you've written on this device. Drafts are kept for 7 days; accounts that keep them for good are coming.</p>
        </div>
        <LinkButton to="/new" variant="onTable" icon="pen">New recipe</LinkButton>
      </header>

      {shelf.status === "loading" && ids.length ? <p className={styles.loading}>Turning the pages…</p> : null}
      {shelf.status === "error" ? <p className={styles.error} role="alert">{shelf.message}</p> : null}
      {shelf.status === "ready" && shelf.items.length ? (
        <RecipeShelf
          items={shelf.items}
          onRemove={(id) => {
            book.remove(id);
            toast("Removed from this device's book. Anyone with the link can still open it until it expires.");
          }}
        />
      ) : null}
      {shelf.status === "ready" && !shelf.items.length ? (
        <Paper className={styles.empty} ruled margin stain="a">
          <h2>The book is still empty</h2>
          <p>Record someone you love talking through a dish, and it will be written in here.</p>
          <LinkButton to="/new" variant="accent" icon="mic">Write the first recipe</LinkButton>
        </Paper>
      ) : null}
    </motion.div>
  );
}
