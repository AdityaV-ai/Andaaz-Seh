import type { RecipeView } from "../api/types";
import { amountFor } from "./format";

const CUE_WORD = { look: "Look for", smell: "Smell for", sound: "Listen for", feel: "Feel for", taste: "Taste" } as const;

/** The recipe as plain text, for pasting into WhatsApp or notes. Unconfirmed amounts are marked. */
export function recipeAsText(view: RecipeView, url: string): string {
  const r = view.recipe;
  if (!r) return "";
  const lines: string[] = [view.title ?? "Recipe"];
  if (view.cook_name) lines.push(`From the kitchen of ${view.cook_name}`);
  if (r.servings_stated) lines.push(`Serves: ${r.servings_stated}`);
  lines.push("", "INGREDIENTS");
  for (const ing of r.ingredients) {
    const a = amountFor(ing, view.confirmations[ing.id]);
    const amount = a.state === "missing" ? "(amount not said)" : a.label;
    const flag = a.state === "assumed" ? " (approx., not confirmed)" : "";
    lines.push(`• ${amount} ${ing.name}${flag}`);
  }
  lines.push("", "METHOD");
  for (const s of r.steps) {
    lines.push(`${s.order}. ${s.instruction}`);
    const extras = [s.cue ? `${CUE_WORD[s.cue.type]}: ${s.cue.text}` : null, s.duration_hint ? `Time: ${s.duration_hint}` : null].filter(Boolean);
    if (extras.length) lines.push(`   (${extras.join(" · ")})`);
  }
  lines.push("", `Written down with Andaaz Se: ${url}`);
  return lines.join("\n");
}
