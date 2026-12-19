# Andaaz Se

Spoken, unmeasured family recipes → honest, structured recipes shown as an animated page from an old recipe book. Hackathon build on AWS (S3, Transcribe, EventBridge, Lambda, Bedrock via Strands, DynamoDB, Amplify).

Read before any work:

1. `docs/PROJECT_OVERVIEW.md` — what the product is and how it works.
2. `docs/PHASES.md` — build order and the current phase.
3. `docs/ENGINEERING_RULES.md` — mandatory rules, including the report template.
4. The newest file in `reports/` — current state.

Run locally: see `README.md` (no AWS needed). Deploy: `docs/DEPLOY_AWS.md`. Checks: `pytest` in backend/, `npm test && npm run build` in frontend/.

The PRD (`Andaaz Se — Product Requirements Document.pdf`) is the original spec; the docs above refine it and call out where they differ.

One round = one report in `reports/ROUND_NNN_*.md`. Never overwrite an earlier report. No other clutter.
