# Andaaz Se — Round 004: Indian languages and the writing desk

- **Date:** 2026-12-20
- **Phase:** A2 follow-up plus UI polish (see `docs/PHASES.md`)
- **Status:** Complete and tested locally. Pushed to `AdityaV-ai/Andaaz-Seh` `main`, together with round 003 (YouTube recipes).

## 1. Summary
Recordings can now be in 13 Indian languages, not just Hindi and English. The person can pick the language or let the app work it out. For languages the offline reader can't read directly, Whisper also writes an English translation. It is kept next to the cook's own words, never in place of them, so the recipe can be read and every quote still checks out.

The "being processed" screen is replaced by a writing desk. The cook's words are on the left and a recipe card on the right. When the recipe is ready, each line is written onto the card while the words it came from are marked in the transcript. The page then turns to the finished recipe.

## 2. What was built
**Backend**
- `andaaz/languages.py`: one table of languages with their Whisper and Amazon Transcribe codes:
  - Hindi, English, Bengali, Tamil, Telugu, Marathi, Gujarati, Kannada, Malayalam, Punjabi, Urdu, Assamese, Nepali.
  - Odia is left out because Whisper doesn't support it.
- Recording requests take `language` (default `auto`). It is stored on the recipe as `spoken_language`. A language the server can't transcribe is refused with `LANGUAGE_UNSUPPORTED`.
- **Whisper:**
  - A chosen language is used directly.
  - On `auto`, detection is limited to the supported languages (Whisper otherwise sometimes picks a neighbour such as Sindhi).
  - Non-Hindi and non-English recordings get a second `translate` pass, streamed live like the first.
- **Amazon Transcribe:** a chosen language is sent as `LanguageOptions` [xx-IN, en-IN] with language identification on, because cooks mix in English words. `auto` keeps the configured options.
- **YouTube:** videos whose captions are in another Indian language also get YouTube's English auto-translation alongside them.
- **Bedrock prompt:** updated for all Indian languages and the translation section.
- `/api/config` lists the languages this server can transcribe.

**Frontend**
- **Language picker:** "Spoken in" on Record and Upload, remembered on the device, with native script names. Fonts fall back to Nirmala UI / Noto for scripts that Kalam and Tiro don't cover.
- **Writing desk** (`features/recipe/WritingDesk.tsx`), replacing `StatusView` and `Quill`:
  - A thin progress line in three named stages.
  - Live typing of what is heard, and a light sweep over the words while they are read.
  - Pencil placeholder lines on the card.
  - When ready, lines are written in order with highlighter marks on their source words, using the real `source_quote` values matched by `lib/transcript.ts`.
  - "Skip to the recipe" and "Open the recipe" buttons; the page turns to the recipe.
  - Reduced motion goes straight to the result.
  - Typed recipes now get the desk too.
- **Home page:**
  - The uppercase eyebrow and the accent italic are gone.
  - The hero card animates: Dadi's words get marked, the lines write in, then the stamp lands.
  - The three numbered cards became one quiet "How it works" strip.
- **Labels:** uppercase letter-spaced labels removed everywhere except the rubber stamp.

## 3. Testing
- **Automated:**
  - Backend: 171 tests pass, including 9 new in `test_languages.py` (hint → transcriber, refusal, translation kept beside the original, Transcribe params, Whisper transcribe+translate with a stand-in model).
  - Frontend: 29 tests pass, including the new `lib/transcript.test.ts`.
  - The type check, production build and `cfn-lint` are clean.
- **Real speech:** 8 synthetic recipe clips (edge-tts voices, kept outside the repo) went through Whisper "small" and the offline reader on auto-detect. All 8 (hi, bn, ta, te, mr, gu, kn, ml) came out as READY recipes with the right language tags and every quote verified.
- **Quality was uneven:**
  - Hindi, Marathi, Malayalam and Tamil were good.
  - Bengali, Gujarati and Kannada were often written in Devanagari script instead of their own.
  - The Telugu native text was garbled, though its English translation was right.
  - Some amounts were misheard (for example "½ cup" heard as "1.5 cups").
  - So: Hindi and English are solid. The other languages work end to end but need the larger Whisper model, or Amazon Transcribe, for trustworthy amounts.
- **Browser:**
  - A Hindi recording uploaded with "Spoken in: Hindi" became the recipe "चाय" through the live desk.
  - A typed Hinglish recipe went through the desk with marks and lines.
  - The home page and the record and upload pickers were checked.

## 4. Not done / known gaps
- I didn't test real human speech in any language other than English and Hindi (TTS only).
- The script mix-ups above aren't fixed. Picking the language by hand may help; that comparison was stopped early to save time.
- The desk was checked at desktop width only.
- AWS Transcribe language codes for each language haven't been run in a real account.

## 5. Next
- Try `ANDAAZ_WHISPER_MODEL=medium`, or Transcribe, for non-Hindi languages.
- Do a phone-width pass on the desk.
