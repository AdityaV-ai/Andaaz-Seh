# Andaaz Se

### Recipes, the way they were told.

```{=html}
<p align="center">
```
`<img
    src="docs/assets/andaaz-se-homepage.webp"
    alt="Andaaz Se homepage showing its voice-to-recipe experience"
    width="100%"
  />`{=html}
```{=html}
</p>
```
**Andaaz Se** turns the way families actually talk about cooking into
recipes that anyone can follow.

Record a family cook explaining a dish in Hindi, English, or a mix of
both. Andaaz Se transforms that conversation into a structured recipe
with ingredients, quantities, step-by-step instructions, and sensory
cues.

It preserves the details that traditional recipe formats often lose:
*when the jeera crackles, until the onions turn golden, or when the
aroma changes.*

Even an instruction like *"thoda sa namak, bas andaaz se"* is handled
carefully. The system proposes an honest quantity range for the cook to
review and confirm, rather than pretending an exact measurement was
spoken.

**Every generated recipe line traces back to the original words that
inspired it.**

Built for **Winter Hacks (WeMakeDevs × AWS)**.

------------------------------------------------------------------------

## Table of Contents

-   [Why Andaaz Se?](#why-andaaz-se)
-   [Features](#features)
-   [How It Works](#how-it-works)
-   [Technology Stack](#technology-stack)
-   [Getting Started](#getting-started)
-   [Usage](#usage)
-   [Local Development](#local-development)
-   [Privacy and Data Handling](#privacy-and-data-handling)
-   [Testing](#testing)
-   [Project Structure](#project-structure)
-   [Documentation](#documentation)
-   [Contributing](#contributing)
-   [License](#license)

------------------------------------------------------------------------

## Why Andaaz Se?

Family recipes are rarely written down.

They are passed between generations through conversations,
demonstrations, and instinct. A family cook rarely measures ingredients
precisely. Instead, they describe textures, smells, sounds, and visual
changes.

Traditional recipe applications expect structured inputs:

-   Exact ingredient quantities.
-   Standardized cooking instructions.
-   Consistent terminology.
-   Written recipes.

But real cooking does not always work that way.

**Andaaz Se bridges this gap.**

It makes family cooking knowledge easier to preserve and share without
stripping away the language, intuition, and sensory details that make
those recipes special.

## Features

### 1. Voice-to-Recipe Conversion

Record a family cook explaining a recipe in their natural language.

Andaaz Se processes the recording and produces:

-   Structured ingredient lists.
-   Ingredient quantities and ranges.
-   Step-by-step cooking instructions.
-   Cooking temperatures and durations when stated.
-   Sensory and visual cooking cues.
-   Source references for individual recipe lines.

### 2. Honest Quantity Extraction

Traditional cooking instructions frequently use expressions such as:

-   "Thoda sa namak"
-   "Ek chutki haldi"
-   "Do chammach tel"
-   "Jab tak golden brown na ho"

Instead of silently converting these into fabricated exact measurements,
Andaaz Se uses an extraction process that preserves uncertainty and
proposes reasonable ranges for confirmation.

The cook remains in control of the final quantities.

### 3. Recipe Creation from YouTube Videos

Paste a supported YouTube URL to create a recipe from an existing
cooking video.

Before processing, the application displays available video metadata:

-   Thumbnail and title.
-   Channel name.
-   Video duration.
-   Available captions.
-   Whether the description contains an ingredient list.

Once confirmed, Andaaz Se extracts information from the video's
**captions and description**, not the video itself.

The generated recipe:

-   Uses a written ingredient list exactly as provided when available.
-   Preserves source attribution.
-   Links back to the original video.
-   Maintains line-level source references.
-   Does not republish video captions when shared with the community.

Powered by [yt-dlp](https://github.com/yt-dlp/yt-dlp).

Videos without captions and without a written recipe, live streams, and
videos longer than one hour are rejected with an explanation.

### 4. Sabki Rasoi --- Community Kitchen

A shared space where users can discover and exchange family recipes.

Features include:

-   Searchable recipe feed.
-   Recipe sharing.
-   Loves.
-   Comments.
-   Recipe ownership and editing permissions.

Identity is deliberately lightweight until full account authentication
is introduced.

Users have a display name and a device-stored secret token. Only its
hash is stored on the server.

Recipe ownership stays with the person who shares it. Only the owner can
edit or remove their recipe.

Transcripts remain private unless the owner chooses to share them.

------------------------------------------------------------------------

## How It Works

### AWS Processing Pipeline

``` text
                 ┌──────────────────┐
                 │     Browser      │
                 └────────┬─────────┘
                          │
                          ▼
                 ┌──────────────────┐
                 │   API Gateway    │
                 └────────┬─────────┘
                          │
                          ▼
                 ┌──────────────────┐
                 │ Lambda + FastAPI │
                 └────────┬─────────┘
                          │
                   Presigned PUT
                          │
                          ▼
                 ┌──────────────────┐
                 │   Amazon S3      │
                 │   Audio Storage  │
                 └────────┬─────────┘
                          │
                       S3 Event
                          │
                          ▼
                 ┌──────────────────┐
                 │      Lambda      │
                 └────────┬─────────┘
                          │
                          ▼
                 ┌──────────────────┐
                 │ Amazon Transcribe│
                 └────────┬─────────┘
                          │
                          ▼
                 ┌──────────────────┐
                 │   EventBridge    │
                 └────────┬─────────┘
                          │
                          ▼
                 ┌──────────────────┐
                 │      Lambda      │
                 │ Strands + Bedrock│
                 │      Claude      │
                 └────────┬─────────┘
                          │
                          ▼
                 ┌──────────────────┐
                 │    DynamoDB      │
                 └──────────────────┘
```

The processing pipeline separates audio ingestion, transcription, recipe
structuring, and persistence into independent stages.

This allows the application to handle longer-running processing tasks
asynchronously rather than keeping the original API request open.

### Local and Cloud Execution

Andaaz Se supports two execution environments:

1.  **Local mode:** Uses local storage, SQLite, optional Whisper
    transcription, and deterministic offline extraction rules. No AWS
    account is required.
2.  **AWS mode:** Uses managed AWS services for storage, transcription,
    asynchronous processing, and AI-assisted recipe structuring.

------------------------------------------------------------------------

## Technology Stack

  Layer                            Technology
  -------------------------------- ------------------------------------------
  Frontend                         React, Vite, TypeScript
  Backend                          Python 3.13, FastAPI
  Local database                   SQLite
  AWS database                     Amazon DynamoDB
  Local audio storage              Local filesystem
  Cloud audio storage              Amazon S3
  Local speech recognition         Whisper via faster-whisper
  Cloud speech recognition         Amazon Transcribe
  AI orchestration                 Strands Agents
  Foundation model                 Claude on Amazon Bedrock
  Background processing            Thread pool / AWS Lambda and EventBridge
  Video metadata and captions      yt-dlp
  Infrastructure                   AWS SAM
  Frontend hosting configuration   AWS Amplify

------------------------------------------------------------------------

## Getting Started

Andaaz Se can run entirely locally. An AWS account is not required for
local development.

### Prerequisites

  Requirement   Version
  ------------- ---------
  Python        3.13
  uv            Latest
  Node.js       24

Install [uv](https://docs.astral.sh/uv/) if it is not already available.

### 1. Clone the Repository

``` powershell
git clone <YOUR_REPOSITORY_URL>
cd <REPOSITORY_DIRECTORY>
```

Replace the placeholders with your Git repository URL and directory
name.

### 2. Start the Backend

Open a terminal:

``` powershell
cd backend

uv venv .venv --python 3.13

uv pip install --python .venv\Scripts\python.exe -e . uvicorn pytest "moto[s3,dynamodb]" httpx

.venv\Scripts\python.exe -m andaaz.local_server
```

The backend will be available at:

-   API: http://127.0.0.1:8000
-   Interactive API documentation: http://127.0.0.1:8000/api/docs

Local application data is stored in:

``` text
backend/.data/
```

### 3. Start the Frontend

Open another terminal:

``` powershell
cd frontend

npm ci

npm run dev
```

Open the application at:

http://localhost:5173

### 4. Enable Local Voice Processing (Optional)

For offline speech recognition, install the optional local voice
dependencies:

``` powershell
cd backend

uv pip install --python .venv\Scripts\python.exe -e ".[local-voice]"
```

This installs Whisper through faster-whisper.

The small model (approximately 480 MB) downloads on first use.

Without Whisper, voice recording and audio uploads are disabled, and the
application explains why.

------------------------------------------------------------------------

## Usage

Once the backend and frontend are running:

1.  Open the application in your browser.
2.  Record a family cook explaining a dish or upload an audio recording.
3.  Alternatively, provide a supported YouTube cooking video link.
4.  Review the generated ingredients, quantities, and instructions.
5.  Confirm proposed quantity ranges where necessary.
6.  Save the recipe.
7.  Share it with the community through Sabki Rasoi.

The local pipeline uses deterministic extraction rules rather than a
cloud-based AI model.

### Local vs AWS Capabilities

  -----------------------------------------------------------------------
  Component               Local Mode              AWS Mode
  ----------------------- ----------------------- -----------------------
  Recipe and author       SQLite                  DynamoDB
  storage                                         

  Comments                SQLite                  DynamoDB

  Audio storage           Local filesystem        Amazon S3

  Audio upload            Signed local upload URL S3 presigned PUT

  Speech recognition      Whisper (optional)      Amazon Transcribe

  Recipe structuring      Deterministic offline   Strands Agents + Claude
                          rules                   on Bedrock

  Background processing   Thread pool             S3 events, EventBridge,
                                                  Lambda

  Video processing        yt-dlp                  yt-dlp in structurer
                                                  Lambda
  -----------------------------------------------------------------------

Each adapter can be configured independently.

Refer to `backend/.env.example` and the [AWS deployment
guide](docs/DEPLOY_AWS.md) for configuration details.

------------------------------------------------------------------------

## Privacy and Data Handling

Family recipes can contain personal information. Andaaz Se is designed
with privacy in mind.

-   **Direct audio uploads:** Recordings are uploaded from the browser
    directly to a private S3 bucket.
-   **Automatic deletion:** Cloud recordings are deleted after one day.
-   **Draft expiration:** Drafts expire after seven days.
-   **Minimal logging:** Logs contain identifiers, processing stages,
    and counts, not audio or transcripts.
-   **Private transcripts:** Full transcripts remain private unless the
    recipe owner explicitly chooses to share them.
-   **Consent-based evaluation:** Recordings used for evaluation require
    the speaker's consent and are never committed to the repository.

------------------------------------------------------------------------

## Testing

### Backend Tests

``` powershell
cd backend

.venv\Scripts\python.exe -m pytest
```

The backend tests cover the processing pipeline, API endpoints,
extraction logic, and AWS adapters using Moto and test stubs.

### Frontend Tests

``` powershell
cd frontend

npm test

npm run typecheck

npm run build
```

------------------------------------------------------------------------

## Project Structure

``` text
.
├── backend/
│   ├── andaaz/
│   │   ├── FastAPI application
│   │   ├── Processing pipeline
│   │   ├── Storage adapters
│   │   └── Recipe extractors
│   ├── tests/
│   ├── scripts/
│   │   └── preflight.py
│   └── .data/
│
├── frontend/
│   └── React + Vite + TypeScript
│       └── Dadi's recipe book design
│
├── infra/
│   ├── AWS SAM template
│   └── samconfig
│
├── docs/
│   ├── assets/
│   │   └── andaaz-se-homepage.webp
│   ├── PROJECT_OVERVIEW.md
│   ├── PHASES.md
│   ├── ENGINEERING_RULES.md
│   └── DEPLOY_AWS.md
│
├── reports/
│   └── Development round reports
│
└── amplify.yml
```

------------------------------------------------------------------------

## Documentation

  -------------------------------------------------------------------------
  Document                              Description
  ------------------------------------- -----------------------------------
  [Project                              Complete architecture and design
  Overview](docs/PROJECT_OVERVIEW.md)   

  [Development Phases](docs/PHASES.md)  Implementation roadmap

  [Engineering                          Development conventions and
  Rules](docs/ENGINEERING_RULES.md)     constraints

  [AWS Deployment](docs/DEPLOY_AWS.md)  AWS configuration and deployment
                                        instructions
  -------------------------------------------------------------------------

------------------------------------------------------------------------

## Contributing

Contributions, suggestions, and improvements are welcome.

1.  Fork the repository.
2.  Create a feature branch.
3.  Make your changes.
4.  Run the backend and frontend tests.
5.  Submit a pull request describing your changes.

Please ensure that contributions preserve the project's core principles:

-   Do not fabricate ingredient quantities or cooking instructions.
-   Preserve source attribution for generated recipe content.
-   Respect recipe ownership and transcript privacy.
-   Keep local development independent of AWS.
-   Maintain clear separation between local and cloud adapters.

------------------------------------------------------------------------

## License

A license has not yet been specified for this repository. Check the
repository for an accompanying license before using or redistributing
the project.

------------------------------------------------------------------------

```{=html}
<p align="center">
```
`<strong>`{=html}Andaaz Se --- because some recipes are better told than
written.`</strong>`{=html}
```{=html}
</p>
```
