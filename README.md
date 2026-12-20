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

**Local voice (optional, recommended):** install the open-source Whisper speech-to-text and voice recipes work offline too. The model (~480 MB, "small") downloads once on first use:

```powershell
cd backend
uv pip install --python .venv\Scripts\python.exe -e ".[local-voice]"
```

### What works locally

With no AWS configured, the backend uses local adapters: SQLite, files on disk, **Whisper** (if installed) for speech-to-text with the words streamed live to the page, and a deterministic **offline extractor** that knows common Indian ingredients, Hindi and English amounts ("chutki bhar", "do chammach") and cues. Record, Upload, Write, the community feed, loves and comments all work end to end. Without Whisper, Record and Upload are switched off and the UI says why. Each adapter can be switched to AWS separately (see `backend/.env.example` and [docs/DEPLOY_AWS.md §5](docs/DEPLOY_AWS.md)).

| Port | Local (default) | AWS |
|---|---|---|
| Recipe, author, comment stores | SQLite | DynamoDB (3 tables, sparse feed index) |
| Audio storage | disk + signed local upload URL | S3 + presigned PUT |
| Speech-to-text | Whisper via faster-whisper (if installed), else none | Amazon Transcribe (hi-IN + en-IN) |
| Structuring | offline rules | Strands Agents + Claude on Bedrock |
| Background work | thread pool | S3 events, EventBridge, async Lambda |
| Cooking videos | yt-dlp (captions + description) | same, in the structurer Lambda |

### Recipes from cooking videos

Paste a YouTube link (watch, youtu.be, Shorts, mobile and share links all work) on **New recipe → Video link**. The app checks the link and shows the video (thumbnail, title, channel, length, which captions it will read, and whether the description has an ingredient list) so you can confirm it's the right one. It then reads the **captions** and the **description**, never the video itself, and writes the recipe with the same honesty rules as a recording: a written ingredient list is used exactly as written, and every line still points to the words it came from. The recipe credits the channel and links back to the video. When it's shared to the community, the video's captions are never republished.

This uses [yt-dlp](https://github.com/yt-dlp/yt-dlp) (installed with the backend) to read public metadata and captions. Videos with no captions and no written recipe, live streams, and videos over an hour are refused with a reason.

### Community

Recipes can be shared to **Sabki rasoi**, the community kitchen: a searchable feed with loves and comments. Identity is deliberately light until real accounts exist: a display name plus a secret token stored on the device (only its hash is kept on the server). Whoever shares a recipe owns it; only they can edit or take it down, and the full transcript stays private unless they choose to show it.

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
