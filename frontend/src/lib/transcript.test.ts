import { describe, expect, it } from "vitest";

import { findQuotes, splitTranscript } from "./transcript";

describe("splitTranscript", () => {
  it("keeps a plain transcript whole", () => {
    expect(splitTranscript("ek kap paani")).toEqual({ original: "ek kap paani", translation: null, translationAt: -1 });
  });

  it("splits off an added English translation", () => {
    const text = "ஒரு கப் தண்ணீர்\n\nEnglish translation (by Whisper):\nOne cup of water";
    const parts = splitTranscript(text);
    expect(parts.original).toBe("ஒரு கப் தண்ணீர்");
    expect(parts.translation).toBe("One cup of water");
    expect(text.slice(parts.translationAt).trim()).toBe("One cup of water");
  });

  it("recognises YouTube's translation heading too", () => {
    expect(splitTranscript("x\n\nEnglish translation (by YouTube):\ny").translation).toBe("y");
  });
});

describe("findQuotes", () => {
  const text = "Phir thoda sa namak, chutki bhar haldi. Namak  dobara daalo.";

  it("finds quotes case-insensitively and sorts them by position", () => {
    const spans = findQuotes(text, [["b", "chutki bhar haldi"], ["a", "thoda sa namak"]]);
    expect(spans.map((s) => s.key)).toEqual(["a", "b"]);
    expect(text.slice(spans[1]!.start, spans[1]!.end)).toBe("chutki bhar haldi");
  });

  it("matches across different whitespace", () => {
    const [span] = findQuotes(text, [["n", "namak dobara"]]);
    expect(text.slice(span!.start, span!.end)).toBe("Namak  dobara");
  });

  it("uses the next occurrence when the first overlaps an earlier quote", () => {
    const spans = findQuotes(text, [["a", "thoda sa namak"], ["b", "namak"]]);
    expect(text.slice(spans[1]!.start, spans[1]!.end)).toBe("Namak");
    expect(spans[1]!.start).toBeGreaterThan(spans[0]!.end);
  });

  it("skips quotes that aren't there, and regex characters are literal", () => {
    expect(findQuotes(text, [["x", "ghee (desi)"], ["y", "a"]])).toEqual([]);
  });
});
