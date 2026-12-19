import { describe, expect, it } from "vitest";

import type { RecipeView } from "../api/types";
import { recipeAsText } from "./recipeText";
import { parseDurationSeconds } from "./timers";

describe("parseDurationSeconds", () => {
  it.each([
    ["paanch minute", 300],
    ["dus minute", 600],
    ["10-12 min", 600],
    ["2 hours", 7200],
    ["30 seconds", 30],
    ["दस मिनट", 600],
    ["aadha ghanta", 1800],
  ])("%s -> %i s", (hint, seconds) => {
    expect(parseDurationSeconds(hint)).toBe(seconds);
  });

  it.each(["teen seeti", "3 whistles", "", null, "a while"])("ignores %s", (hint) => {
    expect(parseDurationSeconds(hint)).toBeNull();
  });
});

describe("recipeAsText", () => {
  it("lists amounts, marks guesses and includes cues", () => {
    const view = {
      recipe_id: "r1",
      title: "Chai",
      cook_name: "Nani",
      confirmations: {},
      recipe: {
        dish_name: "Chai", servings_stated: null, languages: [], ambiguities: [], extractor: "x",
        ingredients: [
          { id: "i1", name: "Sugar", quantity: { text: "thoda", approx: { min: 1, max: 2, unit: "tsp" }, assumption: "a" }, needs_confirmation: true, source_quote: "q", quote_verified: true },
          { id: "i2", name: "Water", quantity: { text: null, approx: null, assumption: null }, needs_confirmation: true, source_quote: "q", quote_verified: true },
        ],
        steps: [{ id: "s1", order: 1, instruction: "Boil water", cue: { type: "sound", text: "it bubbles" }, duration_hint: "5 min", source_quote: "q", quote_verified: true }],
      },
    } as unknown as RecipeView;
    const text = recipeAsText(view, "https://x/r/r1");
    expect(text).toContain("From the kitchen of Nani");
    expect(text).toContain("• 1–2 tsp Sugar (approx., not confirmed)");
    expect(text).toContain("• (amount not said) Water");
    expect(text).toContain("(Listen for: it bubbles · Time: 5 min)");
    expect(text.endsWith("https://x/r/r1")).toBe(true);
  });
});
