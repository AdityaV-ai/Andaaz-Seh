# Andaaz Se

**Recipes, the way they were told.** Record a family cook talking through a dish, in Hindi, English or both. Andaaz Se writes it out as a recipe you can follow: ingredients, steps, and the sensory cues ("when the jeera crackles", "until the onions turn golden"). It turns *"thoda sa namak, bas andaaz se"* into an honest range that you confirm, and every line shows the exact words it came from.

Built for Winter Hacks (WeMakeDevs × AWS).

```
Browser ──► API Gateway ──► Lambda (FastAPI) ──► DynamoDB
   │ presigned PUT                                  ▲
   ▼                                                │
  S3 audio/ ──► Lambda ──► Amazon Transcribe ──► EventBridge ──► Lambda (Strands + Bedrock Claude)
```

Full design: [docs/PROJECT_OVERVIEW.md](docs/PROJECT_OVERVIEW.md) · Build plan: [docs/PHASES.md](docs/PHASES.md) · Rules: [docs/ENGINEERING_RULES.md](docs/ENGINEERING_RULES.md) · AWS deploy: [docs/DEPLOY_AWS.md](docs/DEPLOY_AWS.md)

## Run it locally (no AWS needed)

You need Python 3.13, [uv](https://docs.astral.sh/uv/) and Node.js 24.

**Backend** (terminal 1):

```powershell
cd backend
uv venv .venv --python 3.13
uv pip install --python .venv\Scripts\python.exe -e . uvicorn pytest "moto[s3,dynamodb]" httpx
.venv\Scripts\python.exe -m andaaz.local_server
```

The API runs at http://127.0.0.1:8000 (docs at `/api/docs`). Data goes to `backend/.data/`.

**Frontend** (terminal 2):

```powershell
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173.

### What works locally

With no AWS configured, the backend uses local adapters: SQLite, files on disk, and a deterministic **offline extractor** that knows common Indian ingredients, Hindi and English amounts ("chutki bhar", "do chammach"), and cues. **Write it out** works end to end. **Record** and **Upload** are switched off and explained in the UI, because speech-to-text needs Amazon Transcribe. Each adapter can be switched to AWS separately (see `backend/.env.example` and [docs/DEPLOY_AWS.md §5](docs/DEPLOY_AWS.md)).

| Port | Local (default) | AWS |
|---|---|---|
| Recipe store | SQLite | DynamoDB |
| Audio storage | disk + signed local upload URL | S3 + presigned PUT |
| Speech-to-text | none | Amazon Transcribe (hi-IN + en-IN) |
| Structuring | offline rules | Strands Agents + Claude on Bedrock |
| Background work | thread pool | S3 events, EventBridge, async Lambda |

## Tests

```powershell
cd backend;  .venv\Scripts\python.exe -m pytest      # pipeline, API, extraction, AWS adapters (moto/stubs)
cd frontend; npm test; npm run typecheck; npm run build
```

## Repository

```
backend/      Python package `andaaz` (FastAPI app, pipeline, adapters, extractors), tests, scripts/preflight.py
frontend/     React + Vite + TypeScript app ("Dadi's recipe book" design)
infra/        AWS SAM template + samconfig
docs/         overview, phases, engineering rules, AWS deploy guide
reports/      one report per development round
amplify.yml   Amplify Hosting build (monorepo, appRoot: frontend)
```

## Privacy

Recordings go straight from the browser to a private bucket and are deleted after one day. Drafts expire after 7 days. Logs carry ids, stages and counts, never audio or transcripts. Recordings used for evaluation need the speaker's consent and are never committed.
