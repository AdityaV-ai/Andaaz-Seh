# Andaaz Se — Round 001: Full stack, local-first, with bug-fixing pass

- **Date:** 2026-12-19
- **Phase:** A (full product, local-first) + B (bug-fixing round), per `docs/PHASES.md`
- **Status:** Complete for everything that can run without an AWS account. AWS deploy is ready but not run (no account on this side).

## 1. Summary
The plan changed: the owner builds the whole product and the teammate (who has the AWS account) deploys it. Every AWS dependency now sits behind an interface with a local twin, so the full app runs on a laptop with no AWS. Built: the Python backend (FastAPI pipeline, local and AWS adapters, offline and Bedrock extractors), the SAM deploy kit with a preflight script and a deploy guide, and the "Dadi's recipe book" React frontend. Then an independent code review, a click-through of every screen and a round of fixes. 104 backend tests and 22 frontend tests pass. The build is clean.

## 2. What was built
**Backend (`backend/src/andaaz`)**
- Pipeline (`service.py`): create from audio (direct signed upload) or typed text → transcribe → structure → READY, or FAILED with a readable reason. Every stage claims its status first, so duplicate S3, EventBridge or API events never run it twice. A recipe stuck in any stage is failed on read. Retry is allowed only for transient failures.
- Honesty rules enforced in code (`extraction/postprocess.py`): an amount that was never spoken has no range; vague or assumed amounts always need confirmation; every item's `source_quote` is checked against the transcript and flagged if it isn't found. User confirmations are stored apart from model output.
- Extractors: **Bedrock/Strands** (Pydantic structured output, one retry, prompt built from a Hindi/English vague-amount lexicon). **Offline rules** (deterministic; handles Hinglish, Devanagari and English; amounts such as "chutki bhar" and "do chammach"; sensory cues including Hindi "…hone tak"; durations; dish name; servings).
- Adapters: SQLite ↔ DynamoDB (optimistic locking on `version`), local disk + HMAC-signed upload URL ↔ S3 presigned PUT, none ↔ Amazon Transcribe (hi-IN + en-IN identification), thread pool ↔ async Lambda/EventBridge. All chosen in `container.py` from env vars.
- API (FastAPI, also runs on Lambda via Mangum): `GET /api/config`, `POST /api/recipes`, `GET /api/recipes/{id}`, `GET /api/recipes?ids=`, `PATCH /api/recipes/{id}`, `POST /api/recipes/{id}/uploaded`, `POST /api/recipes/{id}/retry`. Errors are always `{code, message}`.

**AWS kit:** `infra/template.yaml` (S3 with lifecycle + TLS-only policy, DynamoDB TTL, HTTP API, 3 Lambdas, EventBridge rule, one least-privilege role per function, log retention, alarms, budget). `backend/scripts/preflight.py` (the PRD's go/no-go spike as one command, with an optional real-clip run). `docs/DEPLOY_AWS.md`, `amplify.yml`, `backend/.env.example`.

**Frontend (`frontend/src`)**: aged-paper and ink design system (tokens, paper grain, ruled pages, Fraunces + Kalam + Tiro Devanagari).
- Home: a hero illustrating "what Dadi said → what we write", a how-it-works strip, and your recipe book.
- New recipe: ribbon tabs for Record (consent gate, live ink waveform, 5-min limit, playback), Upload (drag-and-drop, type/size/duration checks) and Write (example, counter, autosaved draft).
- Status: a quill writing, showing the real pipeline stages.
- Recipe: an open-book spread with amber "?" chips, a confirm editor (accept the guess, a numeric range or words), a "Pakka" stamp animation, cue tags (look/smell/sound/feel/taste), durations, a source-quote toggle, margin notes, the transcript, editable title and cook name, share, print.
- Cook mode: one step per card, keyboard and swipe navigation, screen kept awake, source words.
- Book page; failed view; not-found pages. Reduced motion is respected throughout.

**Quality-of-life additions (this round, at the owner's request)**
- Cook mode: **step timers** read from spoken durations ("paanch minute" → 5:00); several at once, with pause, chime, vibration and a toast. An **ingredient checklist** drawer (tick off as they go in; `I` opens it, `Esc` or the backdrop closes it).
- Recipe page: **Copy as text** for WhatsApp (unconfirmed amounts are marked). **Accept all suggestions** with a confirm step. The banner separates "our guess" from "wasn't said".
- Write tab: **draft autosave/restore**. A failed typed recipe's **"Edit the text and try again"** puts the text back in the editor.
- Leaving the page mid-recording or mid-upload asks first. Copy and share fall back to a second copy method where the Clipboard API is blocked.

## 3. Decisions
- **Ports and adapters, local-first.** Needed because the owner has no AWS account. It also lets the teammate run the local API against real Transcribe and Bedrock before deploying.
- **FastAPI + Mangum** for one API that runs identically on uvicorn and Lambda (the PRD had separate handler Lambdas).
- **Offline rule extractor** kept as a real, labelled mode ("Written by the offline reader") and as an evaluation baseline. It is not presented as the AI.
- **Voice is off locally, and the UI says so plainly.** No fake transcription.
- **AWS Lambda Powertools dropped**: plain JSON logging does the job with one fewer dependency.
- **Retry only for transient failures** (`RETRYABLE` in `service.py`).
- **Raw `.aac` not accepted** (Transcribe needs AAC inside MP4/M4A).
- The PRD's model ID is the default (`in.anthropic.claude-sonnet-5`); preflight lists what the account can actually use.

## 4. Verification
- `pytest` (backend): **104 passed**. Covers: extraction (Hinglish, Devanagari, English, honesty rules, quote check); SQLite and DynamoDB contract tests (moto); the pipeline (duplicates, failures, stale, retry rules, confirmations); the API (validation, CORS, signed uploads, tampering, hidden 500s); AWS adapters (S3 via moto, Transcribe and Lambda via botocore Stubber, Bedrock extractor with a fake agent); Lambda handlers (S3 event → EventBridge event → READY; an HTTP API v2 event through Mangum).
- `vitest`: **22 passed** (formatting, amounts, duration parsing, text export, file-type detection). `tsc -b`: clean. `vite build`: clean. `cfn-lint infra/template.yaml`: clean. Lambda bundle measured at 66 MB unzipped (limit 250 MB).
- **Manual click-through in the browser (desktop and 375 px mobile).** Every button was clicked:
  - Home and nav.
  - Write flow: counter, example, draft restore and clear.
  - Recipe page: title and cook-name edit (Enter saves, Escape cancels, checked against the API); copy as text; share; save to book / remove from book; sources toggle; accept all; confirm guess; custom amount in numbers and in words; empty-save validation; undo confirmation; notes; transcript.
  - Cook mode: keys, timer start/pause/resume, checklist, drawer close by Escape and by backdrop, source words, Done.
  - Book page; failed page; not-found pages; a server-down error state.
  - The **voice path end to end**, using a throwaway scripted-transcriber harness kept outside the repo: real signed upload of a WAV → status "Listening…" → READY with Hindi and English detected. Upload rejected a `.txt` with a clear message.
- **Not verified:**
  - Anything on real AWS: deploy, Transcribe quality on Hindi/English, the Bedrock model, Strands structured output against a live model, the real EventBridge event shape.
  - Live microphone recording. I didn't start the mic on your machine; the consent gate and the no-mic and permission error paths are coded but only the gate was exercised.
  - The Print output (it opens a native dialog).
  - Real phones: only the browser's mobile emulation was used.

## 5. Bug-fixing round: what was found and fixed
From the independent review (8) and the click-through (9). Each backend fix has a regression test.
1. 500 responses had no CORS headers, so a cross-origin browser showed "can't reach server" → the error middleware now sits inside CORS.
2. Structure-Lambda errors were never retried (async retries were 0) → set to 2. Safe because stages are idempotent.
3. "Try again" was offered for an upload that never arrived → new non-retryable `UPLOAD_TIMED_OUT`.
4. Retrying an oversized file crashed with FAILED→FAILED (500) → now a clear 422.
5. Leaving the page during the mic permission prompt left the mic on → the stream is released if unmounted.
6. The recipe book could permanently forget a just-created recipe (eventually consistent DynamoDB read) → consistent reads.
7. `useRecipe` could apply a stale response, or keep polling the wrong recipe → per-run generation and an `updated_at` guard.
8. `.aac` accepted but would fail in Transcribe → removed.
9. "Try again" shown for not-a-recipe (it can only fail again) → retry limited to transient codes.
10. A proxy or gateway 5xx with no body showed a generic message → now the "can't reach the server" message.
11. Disabled tabs were announced by their tooltip instead of "Record" / "Upload" → fixed the accessible name.
12. Clipboard blocked in some browsers → fallback copy.
13. The banner called unspoken amounts "our guess" → wording split by case.
14. The failure text said "recording" for typed text, and "What we heard" → wording depends on the source.
15. Cook mode scrolled by itself → height fixed. Escape from a focused checkbox didn't close the drawer → fixed. The drawer had no backdrop → added.
16. Book cards: the red rule cut through titles, and failed recipes were titled "in progress" → fixed.
17. The offline cue for Hindi "…sunehra hone tak" took the whole sentence → bounded to the clause.

## 6. Issues and risks
- **The deadline is midnight IST on 20 Dec.** The teammate's AWS steps (preflight → deploy → Amplify) take about 45 minutes, plus time to fix whatever the first real recording exposes.
- Transcribe's handling of the hi-IN + en-IN pair, and the extraction quality on real speech, are the main unknowns (PRD kill criterion). Preflight's `--audio` run answers both before deploying.
- The offline extractor only knows ingredients in its lexicon. That's fine for local development, but it is not the demo path.
- Margin notes such as "No amount was said for X" stay after the user fills X in. That is accurate, but could read as stale.
- No git repository yet. Nothing is committed.

## 7. Next round
**Round 002 (teammate): AWS go-live (Phase C)**, following `docs/DEPLOY_AWS.md`:
1. Run `preflight.py`, including `--audio` on a real consented clip, and decide go / no-go.
2. `sam deploy`, then Amplify with `VITE_API_BASE_URL`.
3. Record on a phone and get a confirmed recipe at the public URL.

Exit check: the public URL works end to end on a real recording, and the "transcribe event" log line is captured in the report.
