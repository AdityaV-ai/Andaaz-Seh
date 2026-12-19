# Andaaz Se — Round 000: Planning and docs

- **Date:** 2026-12-19
- **Phase:** Pre-Phase 0 (planning)
- **Status:** Complete

## 1. Summary
Turned the PRD and the pasted pipeline overview into the project's working docs. Added the two things the user asked for beyond the PRD: an animated "old family recipe book" UI, and a community layer (private/unlisted/public recipes, a feed, comments). Both are placed into phases. No code was written and no AWS resources were created.

## 2. What was built
- `CLAUDE.md`: short entry point.
- `docs/PROJECT_OVERVIEW.md`: problem, flow, architecture, data model, recipe-book UI and animation design, community design, metrics, open items.
- `docs/PHASES.md`: Phases 0–6 with exit checks; Phases 0–3 are the hackathon build.
- `docs/ENGINEERING_RULES.md`: rules adapted from Photofy and Aspire (boundaries, honest extraction, reliability, AWS security and privacy, design system, testing, the one-report-per-round template).
- `reports/ROUND_000_PLANNING_AND_DOCS.md`: this report.

## 3. Decisions
- **Community features are deferred to Phases 4–5.** The PRD lists social features as a hackathon non-goal. `owner_id` and `visibility` are in the data model from day one, so adding community later needs no migration.
- **TTL conflict resolved:** the PRD expires records after 7 days, but saved recipes must persist. TTL now applies only to anonymous drafts; saving a recipe (Phase 4) clears `expires_at`.
- **"Look like this" cues are text cues from the transcript, not generated images.** Generated images would break the "nothing is made up" rule. Users can attach their own photo later (Phase 6).
- **User confirmations are stored apart from model output,** so a model re-run never overwrites them.
- **Cue types extended** from look/smell/sound to also include feel and taste (easy to drop again).
- **Model:** the PRD chose Sonnet 5 (primary) and Haiku 4.5 (fallback). Newer models (Sonnet 5.5, Haiku 5.5) exist; Phase 0 checks which ones the India inference profile offers. The model ID always comes from an environment variable.
- **Motion** (formerly Framer Motion) is the single animation library. Final fonts are picked in Phase 2 after checking how they render Hindi.

## 4. Verification
- Read the PRD (11 pages) and the engineering and workflow docs of Photofy and Aspire.
- Nothing to run: no code, no AWS calls.
- Not verified: everything in PROJECT_OVERVIEW §9 (Transcribe language pair, EventBridge event shape, India-profile models, the Strands structured-output API, browser audio formats).

## 5. Issues and risks
- **The schedule has slipped by a day.** The PRD planned Phase 0 for Fri 18 Dec; it has not started, and the deadline is midnight Sun 20 Dec. The kill-criteria checkpoint has moved to Sat 19 Dec, 18:00 IST.
- The folder is not a git repo yet (the user is setting up a private GitHub repo).
- The animated UI is the biggest risk to the schedule. PHASES.md orders it so that the functional flow, then the static design, then the animations land in that order.

## 6. Next round
**Round 001: Phase 0 spike, then the Phase 1 skeleton.** This needs from the user: AWS credentials configured locally for ap-south-1, a Budgets alert, Bedrock model access, and one consented 1–2 minute recipe recording placed **outside** the repo.
Exit check: a real clip becomes schema-valid recipe JSON, followed by a written go / no-go decision.
