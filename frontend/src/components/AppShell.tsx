import { NavLink, Outlet, Link, useLocation } from "react-router";
import { useEffect } from "react";

import { AmbientKitchen } from "./AmbientKitchen";
import styles from "./AppShell.module.css";
import { Icon } from "./Icon";

export function AppShell() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo({ top: 0 });
  }, [pathname]);
  const cooking = pathname.endsWith("/cook");

  return (
    <>
      <AmbientKitchen dim={cooking} />
      <a className={styles.skip} href="#main">Skip to content</a>
      {!cooking && (
        <header className={`${styles.header} no-print`}>
          <Link to="/" className={styles.brand} aria-label="Andaaz Se home">
            <span className={styles.word}>Andaaz Se</span>
            <span className={styles.deva} lang="hi">अंदाज़ से</span>
          </Link>
          <nav className={styles.nav} aria-label="Main">
            <NavLink to="/community" aria-label="Community" className={({ isActive }) => `${styles.navLink} ${isActive ? styles.active : ""}`}>
              <Icon name="people" size={18} />
              <span>Community</span>
            </NavLink>
            <NavLink to="/book" aria-label="My recipe book" className={({ isActive }) => `${styles.navLink} ${isActive ? styles.active : ""}`}>
              <Icon name="book" size={18} />
              <span>My recipe book</span>
            </NavLink>
            <NavLink to="/new" className={styles.cta} aria-label="New recipe">
              <Icon name="pen" size={16} />
              <span>New recipe</span>
            </NavLink>
          </nav>
        </header>
      )}
      <main id="main" className={styles.main}>
        <Outlet />
      </main>
      {!cooking && (
        <footer className={`${styles.footer} no-print`}>
          <p>
            Recordings are deleted after a day. Drafts are kept for 7 days. Every line in a recipe shows the words it came from.
          </p>
        </footer>
      )}
    </>
  );
}
