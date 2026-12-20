import { describe, expect, it } from "vitest";

import type { Ingredient } from "../api/types";
import { contentTypeFor } from "../features/new/UploadPanel";
import { amountFor, formatDuration, formatNumber, formatRange, languageList } from "./format";

const base: Ingredient = {
  id: "i1",
  name: "Salt",
  quantity: { text: "thoda sa", approx: { min: 0.5, max: 1, unit: "tsp" }, assumption: "a little" },
  needs_confirmation: true,
  source_quote: "thoda sa namak",
  quote_verified: true,
};

describe("formatNumber", () => {
  it("prints kitchen fractions", () => {
    expect(formatNumber(0.5)).toBe("½");
    expect(formatNumber(1.5)).toBe("1½");
    expect(formatNumber(0.125)).toBe("⅛");
    expect(formatNumber(2)).toBe("2");
    expect(formatNumber(0.3)).toBe("0.3");
  });
});

describe("formatRange", () => {
  it("collapses equal bounds and pluralises", () => {
    expect(formatRange({ min: 2, max: 2, unit: "cup" })).toBe("2 cups");
    expect(formatRange({ min: 0.5, max: 1, unit: "tsp" })).toBe("½–1 tsp");
    expect(formatRange({ min: 1, max: 1, unit: "piece" })).toBe("1 piece");
  });
});

describe("amountFor", () => {
  it("marks a guessed amount and keeps what was said", () => {
    expect(amountFor(base, undefined)).toEqual({ state: "assumed", label: "½–1 tsp", spoken: "thoda sa" });
  });
  it("prefers the user's confirmation over the model", () => {
    const a = amountFor(base, { text: "1 tsp", approx: { min: 1, max: 1, unit: "tsp" } });
    expect(a.state).toBe("confirmed");
    expect(a.label).toBe("1 tsp");
  });
  it("shows words-only confirmations", () => {
    expect(amountFor(base, { text: "to taste", approx: null }).label).toBe("to taste");
  });
  it("flags a missing amount", () => {
    const missing = { ...base, quantity: { text: null, approx: null, assumption: null } };
    expect(amountFor(missing, undefined).state).toBe("missing");
  });
  it("does not echo plain counts", () => {
    const precise = { ...base, needs_confirmation: false, quantity: { text: "do", approx: { min: 2, max: 2, unit: "piece" }, assumption: null } };
    expect(amountFor(precise, undefined)).toEqual({ state: "precise", label: "2 pieces", spoken: null });
  });
});

describe("misc", () => {
  it("formats durations and languages", () => {
    expect(formatDuration(65.7)).toBe("1:05");
    expect(languageList(["hi-IN", "en-IN", "en-US"])).toBe("Hindi · English");
    expect(languageList(["hi-orig", "en"])).toBe("Hindi · English");
  });
  it("guesses audio types from the extension when the browser doesn't say", () => {
    const accepted = ["audio/mp4", "audio/mpeg", "audio/wav"];
    expect(contentTypeFor(new File(["x"], "voice.m4a", { type: "" }), accepted)).toBe("audio/mp4");
    expect(contentTypeFor(new File(["x"], "a.mp3", { type: "audio/mpeg" }), accepted)).toBe("audio/mpeg");
    expect(contentTypeFor(new File(["x"], "a.txt", { type: "text/plain" }), accepted)).toBeNull();
  });
});
