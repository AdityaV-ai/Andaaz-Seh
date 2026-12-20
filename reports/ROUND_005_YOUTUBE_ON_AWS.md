# Andaaz Se — Round 005: YouTube links on the hosted site

- **Date:** 2026-12-20
- **Phase:** A2 follow-up (bug fix on the deployed stack)
- **Status:** Fixed and tested locally, including a simulated AWS block. Pushed to `AdityaV-ai/Andaaz-Seh` `main`. Not yet redeployed to AWS.

## 1. Summary
On the hosted site (`andaaz-seh.amplify.app`, API in ap-south-1) every YouTube link failed with "It may be private, age-restricted, removed…", ordinary recipe videos included. The same links worked locally.

The cause: YouTube refuses yt-dlp from cloud IP ranges ("Sign in to confirm you're not a bot"). Our message then guessed at reasons that weren't true. Age-restricted videos were never readable without a signed-in account in any case.

Now:
- Failures are named honestly.
- The video is still shown using sources YouTube allows from AWS.
- The cook can paste the recipe from under the video, so the flow never dead-ends.
- Two optional parameters (a YouTube Data API key, a proxy) make videos read automatically on AWS.

## 2. What was built
**Backend** (`adapters/youtube_source.py`, `video.py`, `service.py`)
- **`classify_failure`:** sorts yt-dlp errors into private / members-only / removed, which are definitive and shown as they are, or age-restricted / blocked / network, which are about us and lead to the fallback.
- **Fallback when yt-dlp is refused:**
  1. The YouTube Data API v3, if `ANDAAZ_YOUTUBE_API_KEY` is set. It gives title, channel, duration, live status, age rating and the full description, so videos with a written ingredient list work automatically.
  2. Otherwise YouTube's public oEmbed endpoint, which gives title, channel and thumbnail.
  3. A 404 or 401 from oEmbed means the video is gone. A network failure gets "couldn't reach YouTube".
- **`ANDAAZ_YOUTUBE_PROXY`:** routes yt-dlp and caption downloads through a proxy. This is the way to get captions on AWS.
- **Faster failure:** `VideoInfo.can_paste` is new. yt-dlp now runs with `retries=1, extractor_retries=0`, so a refused lookup answers in about 6 s instead of 17 s, well inside API Gateway's 29 s.
- **Paste:** `create_video(url, text=…)` turns pasted text into a video recipe. It goes straight to STRUCTURING, the transcript starts "Pasted from the video:", and the recipe keeps the video credit and link. Live streams and videos over an hour can't be pasted.
- **Caption choice fix,** found while testing real links: a music-only Hebbars Kitchen video was "heard" as Polish, and its Hindi track was YouTube's machine translation of that noise. That produced a 4-ingredient recipe. Now:
  - Auto-captions are used only in languages we support.
  - Plain `hi`/`en` auto tracks are used only when no `-orig` track exists.
- **SAM template:** `YoutubeApiKey` and `YoutubeProxy` parameters (NoEcho, default empty) passed to the functions. `.env.example` lists both.

**Frontend** (`features/new/VideoPanel.tsx`)
- When the server can't read the video but it may be pasted, a "Recipe from the video" box appears under the preview. It explains where to copy from, links to the video, and has a "Write the recipe from this" button.
- Older servers without `can_paste` behave as before.

**Docs:** `DEPLOY_AWS.md` "Cooking-video recipes on AWS" rewritten: why AWS is blocked, what works with no setup, how to add the key or proxy, and a warning to re-pass existing overrides.

## 3. Testing
- **Backend:** 192 tests passed. New: failure classification (7 cases), oEmbed fallback, age gate, definitive errors skip the fallback, missing video behind the bot check, unreachable YouTube, the Data API path (list read, no list, failure falling back to oEmbed), ISO durations, paste → READY credited recipe, paste validation, the API accepting `text`, and the caption-language regression.
- **Frontend:** vitest 29 passed; `tsc -b` and `npm run build` clean. `cfn-lint` on the template is clean.
- **Real YouTube, normal mode (6 links):**
  - Kunal Kapur aloo gobhi (creator captions + list): READY, 21 ingredients.
  - bharatzkitchen chai (Hindi auto-captions only): READY, 10 ingredients.
  - CookingShooking dal tadka (list only): READY, 24 ingredients.
  - HomeCookingShow dal tadka: READY, 17 ingredients.
  - Hebbars paneer (music only): now refused with "nothing for us to read" and offered paste.
  - A fake id: "couldn't find that video".
  - 0 unverified quotes across all of them.
- **Simulated AWS block:** a dead proxy makes yt-dlp fail while oEmbed runs for real.
  - All 5 real videos showed title, channel and thumbnail with "YouTube didn't let us read…" and the paste box. The fake id still got "couldn't find that video".
  - In the browser: paste → writing desk with marks → finished recipe credited to "bharatzkitchen HINDI" with "Watch on YouTube".

## 4. Not done / risks
- **Not run on AWS.** That needs `git pull; cd infra; sam build; sam deploy`. oEmbed from Lambda is expected to work (it is a public embed endpoint), but that hasn't been seen yet.
- **Data API path:** tested against recorded response shapes only, with no real key.
- **Proxy path:** only the plumbing is tested.
- Without a key or proxy, AWS users must paste for every video. With a key, any video with a written list works automatically.
- **Age-restricted videos:** can't be read automatically even with a proxy. Paste works.
- The offline reader sometimes drops half of a compound step ("…then the milk"). This is the same as before; Bedrock on AWS does better.

## 5. Next
- The teammate redeploys, then tries a few links on the hosted site.
- Get a YouTube Data API key (free, five minutes) and redeploy with `YoutubeApiKey`.
