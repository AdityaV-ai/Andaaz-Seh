# Andaaz Se: Deploying to AWS

> For whoever holds the AWS account. Everything in the repo already runs locally without AWS; these steps switch on voice (Amazon Transcribe) and the LLM extractor (Claude on Amazon Bedrock) and put it on a public URL.

**Time needed:** about 45 minutes the first time. **Region:** `ap-south-1` (Mumbai).

## 0. Tools

| Tool | Version used | Check |
|---|---|---|
| AWS CLI v2 | latest | `aws --version` |
| AWS SAM CLI | 1.175+ | `sam --version` |
| Python | 3.13 (matches the Lambda runtime) | `python --version` |
| Node.js | 24 LTS (only for local frontend builds) | `node --version` |

Configure credentials for an IAM user or SSO role that can create CloudFormation stacks, IAM roles, Lambda, S3, DynamoDB, API Gateway, EventBridge, SNS, CloudWatch and Budgets:

```powershell
aws configure --profile andaaz
$env:AWS_PROFILE = "andaaz"
```

## 1. Preflight: the go / no-go check (10 min)

This is the PRD's Phase 0 spike as one command. From `backend/`:

```powershell
uv venv .venv --python 3.13
uv pip install --python .venv\Scripts\python.exe -e . boto3
.venv\Scripts\python.exe scripts\preflight.py --model in.anthropic.claude-sonnet-5
```

It checks credentials, Transcribe, and that the Bedrock model answers. It also **lists the Claude inference profiles your account can see in Mumbai**: pick the best one there (newer models such as Sonnet 5.5 may be listed) and use that ID everywhere below.

- `AccessDeniedException` from Bedrock: open the Bedrock console → Model access, and request/accept the agreement for the Claude model.
- `ValidationException`: the model ID isn't valid in this region; use one from the printed list.

**Then try one real recording** (a consented 1–2 min Hindi/English clip, kept out of git). You need any bucket in `ap-south-1` for this; after step 2 you can use the stack's own bucket.

```powershell
.venv\Scripts\python.exe scripts\preflight.py --model <model-id> --audio C:\path\clip.m4a --bucket <bucket-name>
```

It prints the transcript and the extracted recipe. **Go** if most ingredients and amounts survive transcription. **No-go** otherwise: stop and decide before deploying. Compare with `--languages hi-IN` (single language) if the mixed result is poor.

## 2. Deploy the backend (15 min)

From `infra/`:

```powershell
sam build
sam deploy --guided
```

Answers for `--guided`:

| Prompt | Answer |
|---|---|
| Stack name | `andaaz-se` (lowercase; it becomes part of the bucket name) |
| Region | `ap-south-1` |
| AppOrigins | `http://localhost:5173` for now (updated in step 3) |
| BedrockModelId | the ID chosen in step 1 |
| BedrockFoundationModelPattern | leave `anthropic.claude-*` |
| AlertEmail | your email (creates the budget alert and Lambda error alarms; confirm the SNS email) |
| MonthlyBudgetUsd | `10` |
| Allow SAM CLI IAM role creation | `Y` |

Note the outputs: **ApiUrl**, BucketName, TableName.

Smoke test:

```powershell
curl.exe "<ApiUrl>/api/config"
```

You should see `"voice": true` and an extractor named `bedrock:<model-id>`.

## 3. Deploy the frontend on Amplify Hosting (10 min)

1. Amplify console → **Create new app** → GitHub → pick this repo and branch `main`.
2. Amplify detects `amplify.yml` (monorepo, `appRoot: frontend`). Keep it.
3. **Environment variables:** `VITE_API_BASE_URL` = the ApiUrl output (no trailing slash).
4. **Rewrites and redirects:** add `</^[^.]+$|\.(?!(css|gif|ico|jpg|js|png|txt|svg|woff|woff2|ttf|map|json|webp)$)([^.]+$)/>` → `/index.html` → `200 (Rewrite)`, so links like `/r/<id>` work on refresh.
5. Deploy and copy the app URL (e.g. `https://main.d123.amplifyapp.com`).
6. Allow that origin on the API and the bucket:

```powershell
cd infra
sam deploy --parameter-overrides AppOrigins="https://main.d123.amplifyapp.com,http://localhost:5173" BedrockModelId=<model-id> AlertEmail=<email>
```

## 3b. Updating a live deployment (after pulling new code)

Amplify rebuilds the **frontend** on every push, but the **backend** (the SAM stack) only changes when you deploy it. If the site shows new screens but a new feature is missing or greyed out (for example no "Video link" tab, or no "Spoken in" language picker), the backend is still the old version. Check:

```powershell
curl.exe https://<api-id>.execute-api.ap-south-1.amazonaws.com/api/config
```

An up-to-date backend returns `"video": true` and a `"languages": [...]` list. If those keys are missing, redeploy:

```powershell
git pull
cd infra
sam build
sam deploy   # reuses the settings saved by the first `sam deploy --guided` (samconfig.toml)
```

Run the `curl` again; then reload the site. No frontend change is needed.

If opening a link like `/new` or `/r/<id>` directly shows **"Not Found"**, the rewrite rule from step 3.4 is missing. Add it in the Amplify console (Hosting → Rewrites and redirects), or from the CLI:

```powershell
aws amplify update-app --app-id <amplify-app-id> --region ap-south-1 --custom-rules '[{\"source\":\"</^[^.]+$|\\.(?!(css|gif|ico|jpg|js|png|txt|svg|woff|woff2|ttf|map|json|webp)$)([^.]+$)/>\",\"target\":\"/index.html\",\"status\":\"200\"}]'
```

## 4. End-to-end check

On a phone, open the Amplify URL → Record → speak a short recipe → **Write my recipe**. You should see *Recording received → Listening… → Writing it down…* and then the recipe. Confirm one amber amount, then reload: it stays confirmed.

If something fails, the page shows a readable reason and a reference. For details:

```powershell
sam logs --stack-name andaaz-se --tail
```

Logs are JSON with `recipe_id` on every pipeline line. They never contain audio or transcripts.

**Capture one real EventBridge event** for the round report: CloudWatch → Logs → `/aws/lambda/andaaz-se-structure`, find the `"transcribe event"` line. It records the detail field names and the job status, so you can confirm they match what the code expects (`TranscriptionJobName`, `TranscriptionJobStatus`).

## 5. Running the local API against real AWS (optional)

To debug with real Transcribe + Bedrock from a laptop, copy `backend/.env.example` to `backend/.env` and set:

```
ANDAAZ_STORAGE=s3
ANDAAZ_TRANSCRIBER=aws
ANDAAZ_EXTRACTOR=bedrock
ANDAAZ_BUCKET=<BucketName output>
ANDAAZ_BEDROCK_MODEL_ID=<model-id>
```

Keep `ANDAAZ_REPOSITORY=sqlite` and `ANDAAZ_SCHEDULER=thread` (the local server polls Transcribe itself). Whisper (local voice) is not deployed to Lambda; the stack always uses Amazon Transcribe, and Whisper remains the local/offline fallback. The bucket's CORS must include `http://localhost:5173` (it does by default).

## Cooking-video recipes on AWS

`yt-dlp` is in `backend/src/requirements.txt`, so `sam build` bundles it. Links are checked by the API Lambda, and captions are read in the structurer Lambda (it has internet access by default; don't put it in a VPC without a NAT).

**YouTube blocks AWS.** YouTube answers most requests from cloud IP ranges with "Sign in to confirm you're not a bot", so yt-dlp can't read captions from Lambda even for ordinary videos (and never for age-restricted ones). The app handles this without any setup:

- The link is still checked and the video shown (title, channel, thumbnail from YouTube's public oEmbed endpoint), with an honest "YouTube didn't let us read this video's captions" message.
- The person can paste the recipe from under the video ("…more" → copy). It becomes a normal recipe that credits the channel and links the video.
- A private, removed or members-only video gets its own clear message.

To read videos automatically on AWS, add one or both (both are optional, no redeploy of code needed, only of parameters):

| Parameter | What it gives | How to get it |
|---|---|---|
| `YoutubeApiKey` | Title + full description from the YouTube Data API, so every video whose description lists the ingredients works automatically (no captions). Free quota: 10,000 units/day, 1 per lookup. | Google Cloud console → APIs & Services → enable "YouTube Data API v3" → Credentials → Create API key (restrict it to that API). |
| `YoutubeProxy` | Captions too, by sending yt-dlp through a proxy YouTube doesn't block (`http://user:pass@host:port`; a residential proxy, not another cloud server). | Any residential-proxy provider. Costs money; the traffic is small (a few hundred KB per video). |

```powershell
cd infra; sam deploy --parameter-overrides YoutubeApiKey=<key> YoutubeProxy=<proxy-url>
```

Pass your existing overrides (`AppOrigins`, `AlertEmail`, `BedrockModelId`…) in the same command, or the template defaults come back, and `AppOrigins` falling back to localhost breaks the hosted site. Check it worked: `POST /api/videos/lookup` with `{"url": "<a recipe video>"}` should return `"usable": true`. Set `ANDAAZ_VIDEOS=none` to hide the feature entirely.

## What the stack creates

| Resource | Notes |
|---|---|
| S3 bucket `<stack>-audio-<account>` | Private, SSE-S3, TLS only. `audio/` deleted after 1 day, `transcripts/` after 7 |
| DynamoDB tables | Recipes (on-demand, TTL on `expires_at`: drafts expire after 7 days, shared recipes are kept; sparse `public-feed` GSI for the community), Authors (keyed by token hash), Comments (recipe + comment id) |
| HTTP API + `-api` Lambda | FastAPI via Mangum, routes under `/api/*`, throttled 20 rps / burst 50 |
| `-upload` Lambda | S3 `audio/` ObjectCreated → starts Transcribe (hi-IN + en-IN identification) |
| `-structure` Lambda | EventBridge "Transcribe Job State Change" → Strands + Bedrock → READY / FAILED |
| Alarms, budget, SNS | Only when AlertEmail is set |

**Tear down:** empty the bucket, then `sam delete --stack-name andaaz-se`.
