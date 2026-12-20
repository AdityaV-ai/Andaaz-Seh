# Andaaz Se — Round 003: Recipes from cooking videos

- **Date:** 2026-12-20
- **Phase:** A3 (see `docs/PHASES.md`)
- **Status:** Complete, tested locally against real YouTube videos. Additive: nothing existing was removed or changed in behaviour.

## 1. Summary
A fourth way to add a recipe: paste a YouTube link. The app checks the link, shows the video so the person can confirm it's the right one, then reads its captions and description and writes the recipe through the existing pipeline, honesty rules included. The video itself is never downloaded.

The teammate's fork (`Wrathemperor/Andaaz-Seh`) had no new commits; it was identical to `fa890c1`. So this round is built on `fa890c1` and fast-forwards cleanly.

## 2. What was built
**Backend**
- `andaaz/video.py`:
  - link parsing for watch, youtu.be, Shorts, embed, live, mobile and music links, plus bare ids;
  - a title shortener;
  - caption assembly from YouTube json3: creator captions stay one sentence per line; auto-captions are split at pauses in speech, with duplicates and `[Music]` removed;
  - a caption-track chooser: creator captions in Hindi/English first, then auto-captions in the video's own language, then English auto-captions;
  - a description reader: keeps the "Ingredients" (and "Method") block and drops links, hashtags, sponsor and subscribe lines.
- `adapters/youtube_source.py` (yt-dlp):
  - `lookup` returns title, channel, length, thumbnail, which captions will be read, whether the description has an ingredient list, and whether the video can be used (and if not, why);
  - `read` fetches the captions;
  - a 10-minute cache, so the preview and the read share one lookup;
  - refuses live streams, videos over an hour, and videos with neither captions nor a written list;
  - if caption download fails, it falls back to the written list.
- **Pipeline:**
  - new source `video`;
  - `preview_video` / `create_video` (status TRANSCRIBING = "reading the video") and `process_video` (read → STRUCTURING → READY), with idempotent claims and readable failures;
  - retry for transient errors.
  - The title comes from the video and the cook from the channel; both can be edited.
  - Scheduler `video_later`: a thread locally, an async invoke of the structurer Lambda (`action: video`) on AWS.
- **Offline extractor:**
  - reads a written ingredient list exactly as written: `Name (हिंदी) - 1 tsp`, `500gr Cauliflower`, `1 1/2 tsp`, `1½`, `⅕`, `2 nos`, `a dash`, `to taste`, including sub-headings and blank lines inside the list;
  - a stricter step filter for long narrated sources (a step must mention food, a utensil, a cue or a time; options, asides, questions and sponsor lines are dropped);
  - duration ranges ("three to four minutes").
- **API:** `POST /api/videos/lookup`; `POST /api/recipes` with `{source: "video", url}`; `video` on the config and on recipe views.
- **Community:** sharing a video recipe never republishes its captions; the recipe credits the channel and links to the video.
- **Dependencies:** `yt-dlp==2026.12.12` (Unlicense, pure Python), added to `pyproject.toml` and the Lambda `requirements.txt`.

**Frontend**
- A **Video link** tab:
  - paste field with a Paste button;
  - the link is checked as you type (debounced, ignores stale responses);
  - a shimmer while checking;
  - an "Is this the video?" card: thumbnail, length, title, channel, a caption-source badge, and an "Ingredient list in the description" badge;
  - "Yes, write this recipe" / "No, a different video";
  - clear errors for non-YouTube links, private or removed videos, and unusable videos.
- **Status page:** "Reading the video's captions and description…", then "Here's what the video says" with the text typing out before the recipe reveal.
- **Recipe page:** a "Read from the video" card linking to YouTube.
- Home has a "From a cooking video" button. Retry and "start over" route back to the Video tab.

## 3. Decisions
- **Read published text, not the video:** captions plus description. It's faster, needs no media download, and the description often has exact amounts.
- **A written ingredient list wins over spoken mentions,** used verbatim, so the exact amounts aren't second-guessed.
- **Show the video and ask for confirmation before reading it.** The owner asked that the correct video be verified.
- **Credit the creator; don't republish their captions** in the community.

## 4. Verification
- `pytest`: **164 passed** (46 new in `tests/test_video.py`):
  - 12 accepted and 8 rejected link forms;
  - title shortening;
  - caption assembly (creator and auto);
  - track priority;
  - description filtering;
  - written-list extraction, including the real formats listed above;
  - the adapter with fake yt-dlp: usable, live, too long, no captions, unavailable, caption failure with and without a list, auto-captions, caching;
  - pipeline: link → READY, refusals, server without video support, read failure → retry → READY, duplicate processing;
  - API: lookup, create, errors, config;
  - sharing never republishes captions;
  - the Lambda `video` action.
- `vitest` 22 passed. `tsc`, `vite build` and `cfn-lint` clean.
- **Real YouTube:**
  - Kunal Kapur's Aloo Gobhi (creator English captions plus a listed description): 21 ingredients with exact amounts and 30 steps.
  - A Veg Food Talks video (`500gr`, `⅕ tsp` formats): 15 ingredients.
  - CookingShooking Hindi (auto-generated Hindi captions only, `1 1/2 tsp`, sub-heading in the list): 12 ingredients and Devanagari steps.
  - All quotes were verified against the source text.
- **Browser click-through:**
  - non-YouTube link → error;
  - youtu.be share link → preview card (thumbnail loaded) in about 3 s;
  - confirm → "Reading the video…" → typed "Here's what the video says" → recipe with the video card and channel credit.
- **Not verified:**
  - Running on AWS (the teammate's setup).
  - Bedrock extraction on video text (it uses the same extractor path as voice).

## 5. Bugs found and fixed while building
1. The parser stopped early on real descriptions (`500gr`, `⅕`, `1 1/2`, a blank line or sub-heading inside the list). Fixed, with regression tests.
2. Quantity-first list lines ("1 Handful Coriander Leaves") became steps. Now only actual list lines are skipped, so steps starting with a number stay.
3. Chatty narration produced 53 "steps". The stricter filter for long sources brings it to 30 real ones.
4. "three to four minutes" was captured as "four minutes". Fixed.
5. The status heading said "what we heard" for videos. Fixed.
6. The test helper scheduler ran video work immediately. Added `video_calls`.

## 6. Issues and risks
- YouTube can challenge or rate-limit cloud IPs. If links work locally but fail on AWS with `VIDEO_UNAVAILABLE`, that's the cause (`docs/DEPLOY_AWS.md`).
- yt-dlp warns that YouTube extraction without a JavaScript runtime is deprecated. Metadata and captions work today; if that changes, install `deno` or upgrade yt-dlp.
- The offline extractor's steps from narrated captions are readable but wordy; Bedrock condenses them on the AWS setup.
- During testing, port 8000 on this machine was held by another project's server, so the local API was run on 8001. No code change was needed (`ANDAAZ_PORT`, `ANDAAZ_API_PROXY`).

## 7. Next round
The teammate pulls this onto his AWS branch, redeploys (`sam build && sam deploy`), and tries one video link on the public URL. Exit check: a shared link becomes a recipe on AWS, or we confirm the cloud-IP risk and decide whether to read videos from a non-AWS host.
