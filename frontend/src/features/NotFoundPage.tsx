import { LinkButton } from "../components/Button";
import { Paper } from "../components/Paper";

export function NotFoundPage() {
  return (
    <Paper ruled margin stain="a" style={{ maxWidth: 560, margin: "4rem auto", padding: "2.5rem 2rem 2.5rem 4.5rem", display: "grid", gap: "1rem", justifyItems: "start" }}>
      <h1 style={{ fontFamily: "var(--font-hand)", fontSize: "1.9rem" }}>This page was never written</h1>
      <p style={{ color: "var(--ink-700)" }}>The link may be mistyped, or the page may have been torn out.</p>
      <LinkButton to="/" variant="primary" icon="arrowLeft">Back to the start</LinkButton>
    </Paper>
  );
}
