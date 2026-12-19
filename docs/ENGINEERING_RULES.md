# Andaaz Se — Engineering Rules

> Mandatory rules for Claude and any contributor. If a change would break one of them, stop and explain the conflict instead of quietly ignoring it. Adapted from the Photofy and Aspire rules, then cut down for a serverless hackathon build.

## 1. Operating rules

- Before each round, read `CLAUDE.md`, `docs/PROJECT_OVERVIEW.md`, `docs/PHASES.md`, this file and the newest report in `reports/`.
- Do only the agreed round. Do not redesign or add features along the way. Note any good idea you find under "Next steps" in the report.
- Do not remove or weaken working functionality unless the round explicitly says to.
- Never say a command, test, deploy or manual check ran unless it actually ran. Never invent results.
- Keep changes small and coherent, and keep each one easy to review.
- **The deadline wins over polish:** when time is short, cut scope (per PHASES.md), never correctness or honesty.

## 2. Architecture and boundaries

```
backend/src/andaaz/
  schema.py, records.py      Pydantic models: the single source of truth for the recipe and the stored record
  status.py                  allowed status transitions (nowhere else)
  ports.py                   interfaces: RecipeRepository, BlobStorage, Transcriber, Extractor, Scheduler
  adapters/                  sqlite / dynamodb, local disk / s3, aws transcribe / none, thread / lambda schedulers
  extraction/                offline extractor, Bedrock (Strands) extractor, vague-amount lexicon, quote check, postprocess
  service.py                 the pipeline (create, upload, transcribe, structure, confirm, retry)
  container.py               the ONLY place adapters are chosen (from settings.py / env vars)
  api/                       FastAPI app and HTTP models
  aws_handlers.py            thin Lambda entry points
  local_server.py            local uvicorn entry point
backend/tests/, backend/scripts/preflight.py
infra/template.yaml          SAM: all AWS infrastructure
frontend/src/
  api/                       typed API client (the only place that calls fetch) + types mirroring the backend
  design/                    tokens, global styles, motion presets
  components/                reusable UI (Paper, Button, Icon, Stamp, CueIcon, InkWaveform, Quill, Toast, …)
  lib/                       hooks and pure helpers (polling, recorder, book, formatting)
  features/                  home, new (record/upload/write), recipe, cook, book
docs/  reports/
```

- Lambda handlers and API routes stay thin. Business logic lives in `service.py` and `extraction/`, where it can be tested without AWS.
- Only repository adapters touch the database; only storage adapters build keys and upload URLs. Every AWS adapter has a local twin, and both are covered by the same contract tests.
- The frontend never computes recipe facts. It shows what the API returns, and the confirmations it sends are validated on the server.
- No Step Functions, no microservices, no extra layers unless a real problem needs them (PRD design choice).

## 3. Honest extraction (the core product rule)

- The model may use **only** what is in the transcript.
- Every ingredient and step has a `source_quote`. After extraction, check each quote against the normalised transcript. A quote that is not found is a flagged issue that shows in the UI and counts in the evaluation. It is never silently passed.
- An unknown quantity is `null`. A vague quantity becomes a range, plus a stated assumption, plus `needs_confirmation=true`.
- Model output is a **suggestion**. User confirmations are stored separately (`confirmations`) and are never overwritten by re-running the model.
- The UI must visibly separate *assumed* values (amber, pencil) from *confirmed* ones (ink).
- Output must pass Pydantic validation. Invalid output is retried once; after that the status is FAILED with a reason. No partial recipe is shown as complete.

## 4. Pipeline reliability

- Every status change is written to DynamoDB with a timestamp. No stage can leave a recipe stuck: Transcribe FAILED events, Lambda errors and Bedrock errors all end in `FAILED` with a readable `error`.
- Handlers are idempotent: a retried S3 or EventBridge event must not start a second Transcribe job or call the model twice. Use the `recipe_id` as the job name and check the current status before acting.
- Allowed status transitions are defined in `status.py` and nowhere else.
- One model call per recording, plus at most one retry (cost rule).

## 5. AWS, security and privacy

- Region ap-south-1. AWS Budgets alert is set before the first deploy.
- All infrastructure goes in `template.yaml`. No changes made by clicking in the console without recording them in the round report.
- One IAM role per Lambda, least privilege. No `Resource: "*"` for Bedrock (list the inference profile and the models behind it).
- S3: block public access, SSE-S3, presigned URLs that expire in minutes, CORS limited to the app origin(s), `audio/` deleted after 1 day.
- Voice recordings are personal data. Never log audio, full transcripts or full model responses. Logs carry `recipe_id`, stage, timings and error codes.
- No secrets in git. Configuration (model ID, bucket and table names, allowed origin) comes from environment variables set in SAM parameters or the Amplify environment.
- Gold-set recordings need the speaker's consent and are never committed.
- Ownership is enforced **on the server**: once a recipe has an owner, only that author can edit, retry, publish or unpublish it; comments are deleted by their author or the recipe owner. Hidden means hidden through the API, not just in the UI (e.g. a shared recipe's transcript is omitted for visitors unless the owner opted in).
- Community identity is a display name plus a random token held by the device; only the token's SHA-256 is stored. It is not an account system: never treat it as proof of real-world identity, and replace it with Cognito before wider launch.

## 6. Frontend and design system

- **One design system.** Colours, fonts, spacing, radii, shadows, paper and ink effects and motion timings are tokens in `src/design/`. Features do not use raw hex values or one-off font stacks.
- Reusable primitives (`PaperPage`, `InkReveal`, `QuantityChip`, `CueIcon`, `StampConfirm`) are built once and reused everywhere.
- **Animation rules:** use Motion (formerly Framer Motion) as the one animation library; respect `prefers-reduced-motion` (show content right away); animations never block input or hide content for long; animate transform and opacity rather than layout properties; and a status animation always reflects the real backend status, never a fake one.
- Mobile-first. Body text stays readable on aged paper (check contrast; aim for WCAG AA).
- Hindi (Devanagari) text must render correctly in every font used.
- Every control works. No dead buttons and no fake data in the real flow. Loading, empty, error and FAILED states are designed, not left as defaults.

## 7. Code quality

- Python 3.13 with type hints. TypeScript in strict mode.
- Small, focused files with descriptive names. No `utils.py` / `helpers.ts` dumping grounds.
- No duplicated logic. The recipe schema is defined once (Pydantic), and the TypeScript types mirror it exactly.
- No dead code, placeholder success paths or TODOs dressed up as working features.
- Pin dependency versions (PRD §10 lists them). If a very new major version (Vite 8, TypeScript 7) breaks the build, pin the previous major instead of debugging it.
- Before adding a dependency: explain why it is needed and check its licence, maintenance and bundle or package size. Note this in the report.

## 8. Testing

Testing is staged to fit the deadline, but untestable code is not allowed.

- **Hackathon (Phases 0–3):** unit tests for the schema, status transitions, quote check, confirmation merge and transcript parsing (pytest + moto, no real AWS calls). A deployed smoke test of the whole pipeline on a real clip. Frontend: type check and build, plus a manual pass on mobile and desktop viewports.
- **Evaluation counts as testing too:** the gold-set metrics in `eval/` are the quality test for extraction. Report numbers only from runs that actually happened.
- **Later phases:** add API contract tests, authorisation tests (cross-user access must fail) and e2e tests for the main flows.
- A test is never reported as passed unless it ran. If something was not tested, say so.

## 9. Logging and errors

- JSON logs (`andaaz/logging_setup.py`) with `recipe_id` on every pipeline line.
- Never swallow exceptions. Catch, log with context, set FAILED with a readable reason, then re-raise or return.
- The user sees a clear message ("We couldn't understand the audio — try recording closer to the speaker"), never a stack trace.
- A CloudWatch alarm on Lambda errors.

## 10. Git and repo hygiene

- Private GitHub repo. `main` always deploys (Amplify builds from it).
- `.gitignore` covers `.aws-sam/`, `node_modules/`, `.venv/`, `.env*`, audio files (`*.wav *.mp3 *.webm *.m4a *.mp4`), and `eval/data/`.
- Commits are small, with clear messages. Never force-push `main`.

## 11. Rounds and reports

- One round = one agreed piece of work (usually one phase or part of one).
- Each round ends with **exactly one report**: `reports/ROUND_NNN_<SHORT_TITLE>.md`. Never overwrite an earlier report. No other report, status or notes files unless the user asks for them.
- Keep the report short and factual. Template:

```markdown
# Andaaz Se — Round NNN: <title>

- **Date:** YYYY-MM-DD
- **Phase:** <phase>
- **Status:** Complete / Partial / Blocked

## 1. Summary
What this round set out to do and what is true now (3–6 lines).

## 2. What was built
User-visible behaviour and key technical pieces. Files/modules touched (key ones only).

## 3. Decisions
Decisions made and why. "None" if none.

## 4. Verification
- Commands / tests / deploys run — actual result.
- Manual checks — steps and outcome.
- Not verified — list.

## 5. Issues and risks
Known bugs, unverified items, anything that threatens the deadline.

## 6. Next round
The single recommended next step and its exit check.
```

## 12. Definition of done

A round is done when: the agreed scope works (or any gaps are stated), existing behaviour still works, the relevant checks ran and their results are reported truthfully, no blocking issue is hidden, and the round report exists.

## 13. Stop and ask when

- A change would alter the product direction, the architecture, or a phase's scope.
- A privacy or security setting (who can see a recipe, what is logged, what is kept) is unclear.
- An AWS action costs money beyond normal pay-per-use, or deletes data.
- Two docs (PRD, overview, phases, these rules) contradict each other.
- A requirement is ambiguous enough that two readings would produce different behaviour.

When asking, give the smallest set of options needed to decide.
