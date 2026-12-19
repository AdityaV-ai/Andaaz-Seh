# Andaaz Se — Project Overview

> A cook talks through a recipe. Andaaz Se turns what they said into a written recipe that is easy to follow and looks like a page from an old family recipe book.

- **Event:** Winter Hacks (WeMakeDevs × AWS). Solo build. Deadline: midnight IST, Sun 20 Dec 2026 (confirm this on the event page).
- **Source documents:** the PRD (`Andaaz Se — Product Requirements Document.pdf`, Draft v0.1, 18 Dec 2026) and this file. Where they disagree, this file says so and gives the reason.
- **Related docs:** [PHASES.md](PHASES.md) (build order) and [ENGINEERING_RULES.md](ENGINEERING_RULES.md) (how we build).

---

## 1. The problem

Many family recipes exist only in someone's head. Ask a grandparent how much salt and the answer is *"thoda sa, bas andaaz se"* (a little, just by feel). When that cook is gone, the recipe goes with them.

Writing a recipe down while you cook is slow. Talking is easy. Andaaz Se lets someone record the cook as they talk (in Hindi, English or a mix of both) and returns a structured recipe.

**Primary user:** a family member recording a parent's or grandparent's recipe.
**Secondary user:** anyone who talks through what they are doing while they cook.

## 2. What the product does

1. **Record or upload.** Record 1–5 minutes of audio in the browser, or upload a file.
2. **Transcribe.** Amazon Transcribe turns the speech into text. It handles Hindi, Indian English and mixed speech.
3. **Structure.** An LLM (Claude on Amazon Bedrock, called through Strands Agents) reads the transcript and pulls out:
   - **Ingredients**, with the quantity as it was spoken ("ek mutthi", "a little").
   - **Steps**, in order.
   - **Sensory cues**: what it should *look*, *smell* or *sound* like ("fry until the onions turn golden brown", "until the oil separates", "when the mustard seeds crackle").
   - **Ambiguities**: things the model could not work out.
4. **Turn vague quantities into honest ones.** "Thoda sa namak" becomes a range (for example ½–1 tsp), plus the assumption behind it and a flag asking the user to confirm. The model never makes up a number and hides that it did.
5. **Review and confirm.** The recipe appears with amber chips on every assumed quantity. The user confirms or edits each one.
6. **Keep and share.** The confirmed recipe is saved and opens at its own link. Later phases add private and public recipes, a community feed and comments.

### The core promise: nothing is made up

Every ingredient and step carries a `source_quote`: the exact words in the transcript it came from. If the cook never gave a quantity, the quantity is `null`, not a guess. An automated check flags any ingredient whose quote is not in the transcript. This honesty is what makes the product different from a generic "AI recipe generator", and it is part of what we show the judges.

## 3. How it works (architecture)

```
 Browser (React on Amplify Hosting)
   │  1. POST /recipes  ─────────────►  API Gateway (HTTP API) ─► Lambda create_upload
   │                                        writes DynamoDB item (UPLOADING), returns presigned PUT URL
   │  2. PUT audio directly to S3 ───►  S3  audio/<recipe_id>
   │                                        │ 3. ObjectCreated event
   │                                        ▼
   │                                    Lambda start_transcription
   │                                        starts Transcribe job (hi-IN + en-IN), status TRANSCRIBING
   │                                        │
   │                                        ▼
   │                                    Amazon Transcribe ─► S3 transcripts/<recipe_id>.json
   │                                        │ 4. "Transcribe Job State Change" (COMPLETED / FAILED)
   │                                        ▼
   │                                    EventBridge rule ─► Lambda structure_recipe
   │                                        status STRUCTURING; Strands agent on Bedrock (Claude)
   │                                        validates with Pydantic, retries once, writes recipe
   │                                        status READY or FAILED (with a readable reason)
   │  5. GET /recipes/{id} (poll every 2–3 s) ◄── Lambda recipes_api ◄── DynamoDB
   │  6. PATCH /recipes/{id} (confirmed quantities)
```

| Piece | Service | Why |
|---|---|---|
| Frontend | React + Vite + TypeScript on **AWS Amplify Hosting** | Deploys from GitHub on every push and gives a public URL |
| API | **API Gateway HTTP API** + one Python **Lambda** running FastAPI (via Mangum) | Serverless; the same app runs locally on uvicorn |
| Audio + transcripts | **S3** (private, encrypted, audio deleted after 1 day) | Audio goes straight from the browser to S3 and never passes through the API |
| Speech-to-text | **Amazon Transcribe** batch job, multi-language ID (`hi-IN`, `en-IN`) | Handles Hindi/English mixing |
| Orchestration | **S3 events + EventBridge** | Transcribe jobs are asynchronous, so we react to events instead of having a Lambda wait |
| Structuring | **Strands Agents** + **Amazon Bedrock** (Claude, India inference profile) + **Pydantic** | Typed output that is checked against the schema |
| State | **DynamoDB** (on-demand) | One item per recipe; every status change is written |
| Infrastructure as code | **AWS SAM** (`template.yaml`) | The PRD chose Python Lambdas, which SAM supports directly |
| Observability | **CloudWatch** + JSON logs with `recipe_id` on every line | |
| Local development | The same code with local adapters (SQLite, disk, offline extractor); see PHASES.md | Builds and tests without an AWS account |
| Cost guardrail | **AWS Budgets** alert, set before the first deploy | |
| Accounts (Phase 4+) | **Amazon Cognito** | Sign-in for private and public recipes |

Home Region: **ap-south-1 (Mumbai)**.

**Model note.** The PRD names `in.anthropic.claude-sonnet-5` as the main model and Haiku 4.5 as a faster fallback. Newer Claude models now exist (Sonnet 5.5 costs the same as Sonnet 5; Haiku 5.5 is much cheaper than Haiku 4.5). Check in the Bedrock console which of them the India inference profile offers, and pick from those. The model ID always comes from an environment variable and is never hard-coded. Current Claude models reject assistant prefill and some sampling parameters, so output is constrained through the schema (Strands structured output) and the prompt.

## 4. Data model

**DynamoDB `recipes` item** (from the PRD, plus fields added now so that later phases need no migration):

| Field | Notes |
|---|---|
| `recipe_id` (PK) | ULID |
| `status` | `UPLOADING` → `TRANSCRIBING` → `STRUCTURING` → `READY`, or `FAILED` |
| `created_at`, `updated_at` | ISO-8601 UTC |
| `audio_key`, `transcript_key` | S3 keys |
| `languages` | Languages Transcribe detected |
| `recipe` | Map (schema below) |
| `confirmations` | The user's confirmed or edited quantities, **stored apart from the model output** so that re-running the model never overwrites them |
| `error` | A readable reason when `FAILED` |
| `expires_at` | TTL. Anonymous drafts expire after 7 days. Cleared once a signed-in user saves the recipe (Phase 4) |
| `owner_id` | `null` in the MVP; Cognito `sub` from Phase 4 |
| `visibility` | `private` (default) · `unlisted` (anyone with the link) · `public` (in the feed). The MVP uses only `unlisted` |
| `timings` | Timestamp for each stage, used to measure latency |

**Recipe schema** (Pydantic, the single source of truth; the frontend types are generated from it or kept identical to it):

```text
Recipe
  dish_name: str | null
  languages: list[str]
  servings_stated: str | null
  ingredients: list[Ingredient]
    name: str
    quantity:
      text: str | null            # as spoken: "thoda sa", "2 cups"
      approx: {min, max, unit} | null
      assumption: str | null      # "a pinch-to-a-teaspoon is typical for 2 servings of dal"
    needs_confirmation: bool
    source_quote: str             # exact transcript text
  steps: list[Step]
    order: int
    instruction: str
    cue: {type: look|smell|sound|feel|taste, text: str} | null
    duration_hint: str | null
    source_quote: str
  ambiguities: list[str]
```

The PRD lists only `look`, `smell` and `sound` for cues. This file adds `feel` and `taste` because cooks often say "until the dough is soft" or "taste and adjust". Drop them if they make evaluation harder.

## 5. The recipe experience (UI and animation)

This is the part the user asked to push further. The aim: the finished recipe should feel like a **handwritten page from an old family recipe book** that is writing itself in front of you, and it must still be easy to follow at the stove.

### Visual language: "Dadi's Recipe Book"

- **Paper:** warm aged-paper colours (cream, tea-stain brown) with a subtle grain from an SVG noise filter instead of a heavy image, soft darker edges, and one or two faint turmeric or tea stains placed at random.
- **Ink:** deep brown-black ink, with red ink for notes in the margin.
- **Type:** a handwriting font for the recipe body, with Devanagari support (for example *Kalam*), and a classic serif for titles (for example *Fraunces* or *Tiro Devanagari Hindi*). Final fonts are chosen in Phase 2 after checking their licences (Google Fonts, OFL) and how well they handle Hindi script.
- **Details:** ruled lines, a margin rule, a ribbon bookmark, and a handwritten "From the kitchen of ___" line.

### Animations

| Moment | Animation |
|---|---|
| Recording | An ink-pot or waveform drawn in ink that reacts to the voice |
| Processing (Uploaded → Transcribing → Structuring → Ready) | The book opens and a quill writes each status line in turn. Every stage the backend reports is shown truthfully; nothing is faked |
| Recipe reveal | Title, ingredients, then steps appear as if written by hand (a clip-path or stroke reveal, staggered line by line) |
| Assumed quantity | An amber pencilled chip with a small "?" that wobbles gently |
| Confirming a quantity | The pencil turns to ink with a small stamp: "Confirmed ✓" |
| Moving between steps | Page-turn on mobile, a soft scroll highlight on desktop |
| Sensory cues | A small hand-drawn icon in the margin for each cue type (👁 look, 👃 smell, 👂 sound, ✋ feel, 👅 taste), drawn as ink sketches, not emoji |

The **Cook mode** view shows one step at a time in large type, with its cue in the margin and a "where it came from" toggle that shows the `source_quote`. Read-aloud comes later.

**Rules:** all animation respects `prefers-reduced-motion`, nothing blocks interaction, and the animation library (Motion, formerly Framer Motion) is the only dependency added for it. Design tokens live in one place (see ENGINEERING_RULES §6).

### "Visual cues": scope note

The pasted overview mentions "look like this" cues. In the MVP these are **text cues taken from the transcript**, each with an icon. Generating pictures of the dish (for example with an image model) would show the user something the cook never described, which breaks the "nothing is made up" promise, so it is **not planned**. A later phase can let users **attach their own photo** to a step instead.

## 6. Community (after the MVP)

The user wants recipes to be shareable within a community. The PRD lists social features as a hackathon **non-goal**. This plan respects both: community features are Phases 4–5, built only after the hackathon submission is safe. The data model above already has `owner_id` and `visibility`, so adding them later needs no migration.

- **Accounts:** Cognito sign-in. Anonymous users can still try the app; their drafts expire after 7 days.
- **Private recipes:** visible only to the owner. This is the default for every new recipe.
- **Unlisted:** anyone with the link can view the recipe. It does not appear in the feed.
- **Public:** appears in the community feed. Publishing shows exactly what becomes public (recipe text and source quotes; **never audio**, which is deleted after a day anyway) and asks the user to confirm.
- **Community feed:** public recipes, newest first, with simple filters (dish, language).
- **Comments** on public recipes: signed-in users only, rate-limited. The owner can delete comments on their recipe, and any user can report a comment.
- **Save / "cooked this"** reactions: a later stretch.
- **Possible tables:** `recipes` plus a GSI on `owner_id` and a GSI on (`visibility`, `published_at`) for the feed, and a `comments` table (PK `recipe_id`, SK `created_at#comment_id`).

## 7. Goals and success metrics (from the PRD)

| Metric | Target |
|---|---|
| Ingredient recall on the gold set | ≥ 85% |
| Hallucinated ingredients (not in the transcript) | 0 on the gold set |
| Vague quantities flagged for confirmation | 100% of those present |
| Time from upload to ready recipe | Measure in Phase 0, then set a target |
| Demo | Full flow in a video under 3 minutes |

## 8. Non-goals (for the hackathon build)

Video understanding, live streaming transcription, nutrition data, a native mobile app, languages other than Hindi and English, AI-generated dish images. Community features are **deferred** (Phases 4–5), not dropped.

## 9. Open items to verify

These come from the PRD and stay open until a round checks them:

- The `hi-IN` + `en-IN` pair under multi-language identification in ap-south-1.
- Transcribe quotas in ap-south-1.
- EventBridge field names for Transcribe events (capture a real sample event).
- Which Claude models the India inference profile offers, and whether the account must accept a model agreement first.
- The structured-output API in Strands 1.70 (read its docs before coding).
- Whether Transcribe accepts browser recordings (WebM/Opus, MP4/AAC).
- Event rules and eligibility.
