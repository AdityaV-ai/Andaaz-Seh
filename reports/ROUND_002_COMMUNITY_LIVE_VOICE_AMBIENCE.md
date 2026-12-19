# Andaaz Se — Round 002: Community, live typed transcription, local voice, ambient kitchen

- **Date:** 2026-12-19
- **Phase:** A2 + F (see `docs/PHASES.md`)
- **Status:** Complete locally. Not deployed (no AWS account on this side). Committed locally; pushing is waiting on the owner's go-ahead.

## 1. Summary
The round-001 prototype was pushed to GitHub as `initial prototype` (e96735e). This round adds what the owner asked for:
- **Voice works with no AWS.** Open-source Whisper runs locally, and the words appear typed out live as they're heard.
- **Finished recipes write themselves out.** Line by line, with a caret.
- **The empty margins are filled** with a quiet animated "kitchen".
- **A community layer:** share a recipe, a searchable feed, loves, comments, reporting and owner-only edits.

118 backend tests and 22 frontend tests pass; the type check, build and cfn-lint are clean.

## 2. What was built
**Local speech-to-text (Whisper).**
- `adapters/whisper_transcriber.py` uses faster-whisper (MIT licence), model `small` (owner approved the ~480 MB download). It runs on the CPU in a background worker.
- Segments are reported as they decode, into a new `live_transcript` field.
- `ANDAAZ_TRANSCRIBER=auto` (the new default) uses Whisper when it's installed, and otherwise "none".
- Lambda keeps using Amazon Transcribe; Whisper is the local/offline fallback.
- Optional extra: `pip install -e ".[local-voice]"` (PyAV pinned to 16.1, because faster-whisper 1.2.1 breaks with PyAV 17+).

**Live typing.**
- The status page shows "What we're hearing": the words type themselves out (with a caret and auto-scroll) as Whisper produces them.
- When processing finishes, the page stays on "Here's what we heard" until the typing completes, then turns to the recipe.
- The recipe is then written out in reading order: ingredient names, then each step, with cue and time tags popping in after their line. There's a "Skip the writing" button.
- Typed recipes get the same reveal. Everything respects reduced motion.

**Ambient kitchen** (`components/AmbientKitchen.tsx`).
- 15 hand-drawn line sketches (curry leaves, chilli, star anise, cardamom, cinnamon, kadhai, tea cup, garlic, coriander, tomato, onion, ladle, seeds) drift and sway in the side margins, with light scroll and mouse parallax.
- Steam curls rise from the bottom corners, and specks of turmeric, chilli and flour float up.
- It's faint, masked toward the centre, ignores the pointer, is dimmed in cook mode, and hidden when printing.
- It is static for reduced-motion users, and reduced on phones.

**Community ("Sabki rasoi").**
- *Identity:* a display name plus a random token on the device; only its SHA-256 is stored. A "What should we call you?" dialog appears the first time someone shares, loves, comments or reports. Name rename is on the community page.
- *Ownership:* recipes made by someone with a name are owned by them. Owned recipes can only be edited, retried, published or unpublished by the owner (403 otherwise). Visitors get a read-only page: no pencils, amber amounts shown as "not confirmed by the family yet", and no transcript unless the owner opted in.
- *Sharing:* a "Before you share" sheet says exactly what becomes public (recipe, amounts, source quotes, cook and author names; never audio) and offers an opt-in for the full transcript. Shared recipes no longer expire, and the owner can take one down.
- *Feed:* `/community` has search (matches dish, cook, author, ingredient names and the cook's own words, so "haldi" finds turmeric), Hindi/English filters, Newest and Most loved sorting, and taped-on index cards with highlights, cue icons, loves and comment counts.
- *Loves:* a toggle with a heart animation.
- *Comments:* post (Ctrl+Enter), delete (author or recipe owner), report (hidden at 3 reports), and a rate limit of 5 per minute.
- *Backend:* `community.py`, `community_models.py`, author and comment repositories for SQLite and DynamoDB, and 11 new endpoints. The SAM template adds an Authors table, a Comments table and a sparse `public-feed` GSI.

## 3. Decisions
- **Whisper via faster-whisper** over browser speech APIs: it's offline and private (Chrome's Web Speech sends audio to Google), and it handles Hindi.
- **Lightweight device identity** rather than accounts, to ship community features with no Cognito. It's documented as a stopgap in ENGINEERING_RULES §5.
- **Visitors can't see the transcript by default.** It's personal speech, so sharing it is opt-in.
- **A shared recipe is kept** (`expires_at = None`). DynamoDB then omits the TTL attribute.
- **Hold the status page until the heard words finish typing,** so a fast pipeline doesn't hide the live transcript.

## 4. Verification
- `pytest`: **118 passed**. New coverage:
  - identity hashing and renaming;
  - publish, unpublish and ownership (403 and 401);
  - feed search, filter and sort;
  - loves;
  - comments: delete rights, reports, rate limit;
  - transcript privacy;
  - CORS for the author header and DELETE;
  - DynamoDB feed GSI and the community tables (moto);
  - Whisper adapter streaming, failure and duplicate start;
  - the `live_transcript` lifecycle;
  - migration of an old SQLite database;
  - "half a cup" and dish-name regressions.
- `vitest` 22 passed. `tsc` clean. `vite build` clean. `cfn-lint` clean.
- **Whisper on real audio:** a 20 s and a ~70 s spoken recipe (Windows text-to-speech) were transcribed correctly on this CPU (about 17 s for the short one, including model load). The live transcript appeared on the status page while it was still "Listening".
- **Manual click-through** (desktop and 375 px):
  - upload → live words → "here's what we heard" → typed reveal;
  - share sheet → name dialog → share;
  - love and unlove, comment and delete;
  - community search ("paneer" → empty state, "nani" → match), language and sort filters;
  - the visitor view (identity temporarily removed): read-only, transcript hidden, report only, love asks for a name, Escape closes the dialog;
  - the ambient background on every page; the mobile header.
- **Not verified:**
  - Live mic recording. I didn't record your room; the upload path uses the same pipeline.
  - Real Hindi speech through Whisper. Windows has no Hindi text-to-speech voice, so only English was tested.
  - AWS deployment of the new tables.

## 5. Bugs found and fixed this round
1. An existing local database (round-001 schema, `expires_at NOT NULL`) made publishing crash with a 500. Fixed with a one-time table-rebuild migration and a regression test.
2. The status hold replayed on every reload, because the "just created" flag lives in browser history. The flag is now consumed, and the hold only happens after watching real processing.
3. "half a cup" was read as 1 cup. Fixed: multi-word amounts are now recognised.
4. "making X for four people" put the servings in the dish name. Fixed.
5. Whisper misheard dish words from the TTS voice ("a Lugabhai", "cod high"). Dish and utensil names were added to the vocabulary prompt.
6. PyAV 19 broke faster-whisper. Pinned to 16.1.
7. The live transcript box didn't follow new words. It now auto-scrolls unless the reader scrolled up.
8. The mobile header wrapped with the new nav item. The icons now get accessible labels instead of text.
9. The cook-mode drawer had no backdrop and Escape didn't work from a checkbox (carried over from the round-001 fix list; verified again).

## 6. Issues and risks
- **Identity is device-bound.** Clearing browser data loses ownership of shared recipes, and there's no recovery. Replace it with Cognito (Phase E) before a public launch.
- Search scans the newest 200 shared recipes. That's fine for a hackathon, not at scale.
- Whisper `small` on CPU takes roughly as long as the audio, and short clips arrive in one chunk (Whisper decodes 30 s windows). Typing makes it feel live either way.
- The JS bundle is over 500 kB; the routes could be code-split later.
- Nothing has been pushed since round 001.

## 7. Next round
Push this round. Then the teammate runs the AWS go-live (`docs/DEPLOY_AWS.md`; the template now includes the community tables). Exit check: share a recipe from a phone on the public URL, and comment on it from a second device.
