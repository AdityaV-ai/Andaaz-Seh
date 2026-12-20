# Andaaz Se — Phases

> The build order. Each phase ends in something that works and has an exit check that can be verified. Work happens in **rounds**: one round builds one phase (or part of one) and produces **one report** in `reports/` (see ENGINEERING_RULES §11).

## How the work is split

- **Owner (this repo, no AWS account):** builds the full product (backend, frontend, tests) so that it **runs completely on a laptop with no AWS**, plus a ready-to-use AWS deploy kit.
- **Teammate (has the AWS account):** pulls the repo, runs the preflight script, deploys with SAM, connects Amplify, and runs the evaluation on real recordings.

The way to make that work is **ports and adapters**. Every AWS dependency sits behind an interface with a local version:

| Port | Local adapter (default) | AWS adapter |
|---|---|---|
| Recipe store | SQLite file | DynamoDB |
| Blob storage + upload URLs | Folder on disk + signed local upload URL | S3 + presigned PUT |
| Transcriber | `none` (voice disabled; "write it out" still works) | Amazon Transcribe (hi-IN + en-IN) |
| Extractor | Offline rule-based extractor (deterministic, Hindi/English lexicon) | Strands Agents + Bedrock (Claude) |
| Pipeline trigger | In-process background worker | S3 event → Lambda, EventBridge → Lambda |

Adapters can be mixed. For example, the teammate can run the local API against real Transcribe + Bedrock from a laptop before deploying anything.

The API is **FastAPI**. Locally it runs on uvicorn; on AWS the same app runs in Lambda through Mangum behind API Gateway, so the two never drift apart.

## Phase overview

| Phase | Name | Who | Round(s) |
|---|---|---|---|
| A | Full product, local-first: backend, adapters, API, recipe-book UI, tests | Owner | Round 001 |
| B | Bug-fixing and hardening pass on Phase A | Owner | Round 002 |
| C | AWS go-live: preflight (the old "Phase 0 spike"), deploy, Amplify, smoke test | Teammate | Round 003 |
| D | Evaluation on a gold set, README results, demo video, submit | Both | Round 004 |
| A2 | Live typed transcription, local Whisper voice, ambient kitchen UI | Owner | Round 002 (done) |
| A3 | Recipes from cooking videos (YouTube link → verify → captions + description → recipe) | Owner | Round 003 (done) |
| E | Accounts (Cognito) replacing the lightweight device identity | After the hackathon | Later |
| F | Community: feed, loves, comments, reports, owner-only edits (lightweight identity) | Owner | Round 002 (done) |
| G | Polish: scaler, export, read-aloud, step photos | After the hackathon | Later |

Hackathon deadline: midnight IST, Sun 20 Dec 2026. Feature freeze is ~14:00 IST Sunday.

---

## Phase A — Full product, local-first

**Backend (`backend/`)**
- Shared package `andaaz`: Pydantic schema (the single source of truth), status machine, ports, adapters, pipeline service, quote check, vague-quantity lexicon.
- FastAPI app: `GET /api/config`, `POST /api/recipes` (audio or text), `GET /api/recipes/{id}`, `GET /api/recipes?ids=` (the user's recipe book on this device), `PATCH /api/recipes/{id}` (confirmations, title, cook name), `POST /api/recipes/{id}/retry`, and the local upload endpoint.
- Pipeline: audio upload → transcription → structuring → READY or FAILED (with a readable reason). Idempotent transitions. Text recipes skip transcription.
- Unit and API tests. AWS adapters are tested with moto or botocore stubs, with no real AWS.

**AWS deploy kit (`infra/`)**
- `template.yaml` (SAM): S3, DynamoDB, HTTP API, three Lambdas (API, transcription starter, structurer), EventBridge rule, least-privilege roles, log retention, error alarm, and a Budgets alert.
- `scripts/preflight.py`: checks credentials, the region, the Transcribe language pair, and a Bedrock call to the configured model.
- `docs/DEPLOY_AWS.md`: step-by-step guide for the teammate.

**Frontend (`frontend/`)**: the "Dadi's Recipe Book" design from PROJECT_OVERVIEW §5:
- Home (record / upload / write it out, plus "your recipe book" on this device).
- Recorder with a live ink waveform, a 5-minute limit, a consent line and playback before sending.
- Status page that shows the real pipeline stages as a book being written.
- Recipe page: two-page spread, amber assumed-quantity chips, a confirm/edit popover with a stamp animation, source quotes, the transcript, title and cook name editing, share link.
- Cook mode: one step per screen, with keyboard and swipe navigation.
- Respects `prefers-reduced-motion`; mobile-first.

**Exit check:** on a laptop with no AWS, a typed or pasted recipe goes all the way to a confirmed recipe, and the audio path works up to a clearly explained "voice needs AWS" state. All tests pass. The frontend type check and build pass.

## Phase B — Bug-fixing round

- A full manual pass of every screen on mobile and desktop viewports, including error states (bad upload, failed extraction, unknown ID, network loss while polling).
- Review the code against ENGINEERING_RULES and fix what doesn't comply.
- Fix all bugs found, and add a regression test for each backend bug.

**Exit check:** no known blocking bugs. The report lists what was found and fixed.

## Phase C — AWS go-live (teammate)

1. Run `scripts/preflight.py`: credentials, the hi-IN + en-IN pair, the Bedrock model. **Go / no-go** (this was the PRD's kill criterion).
2. Record one consented Hindi/English clip and run it through the local API with `TRANSCRIBER=aws`, `EXTRACTOR=bedrock` to check quality before deploying.
3. `sam build && sam deploy --guided`.
4. Connect Amplify Hosting to the repo and set `VITE_API_BASE_URL` to the API output.
5. Smoke test: record on a phone → confirmed recipe at the public URL. Capture one real EventBridge event in the round report.

**Exit check:** the public URL works end to end on a real recording.

## Phase D — Evaluate, demo, submit

- Gold set: 5–8 consented recordings with hand labels, **kept out of git**. `eval/` scripts compute ingredient precision and recall, quantity capture, hallucinations, flagged-vague rate and latency.
- README results table and one honest failure case.
- Demo video under 3 minutes (the PRD's script). Submit well before midnight.

## Phase E — Accounts, privacy and sharing (after the hackathon)

Cognito sign-in, a JWT authoriser, `owner_id`, private / unlisted / public with a publish confirmation, and a "My Recipe Book" page backed by the account. The owner check is enforced on the server. Saving a recipe clears its draft TTL.

## Phase F — Community (after the hackathon)

Public feed (GSI on visibility + published_at), comments (signed-in, rate-limited, owner delete, report), "cooked this" reactions, author pages, and an optional moderation check.

## Phase G — Polish (after the hackathon)

Servings scaler on confirmed quantities, printable recipe card (PDF/Markdown), read-aloud in cook mode, attaching your own photo to a step, re-recording or appending audio.
