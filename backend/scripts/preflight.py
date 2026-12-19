"""AWS preflight for Andaaz Se: the PRD's go / no-go spike, as one command.

Checks, in order (stops at the first hard failure):
  1. Credentials and region.
  2. Amazon Transcribe is reachable.
  3. Bedrock: the configured model / inference profile answers a tiny prompt.
  4. (optional, --audio + --bucket) A real recording: upload -> Transcribe (hi-IN + en-IN) -> extraction,
     printing the transcript and the recipe so you can judge quality before deploying.

Usage (from backend/):
  python scripts/preflight.py
  python scripts/preflight.py --model in.anthropic.claude-sonnet-5
  python scripts/preflight.py --audio C:\\path\\clip.m4a --bucket some-existing-bucket-in-ap-south-1

Nothing here deletes data. The --audio run leaves the clip and transcript in the bucket under
preflight/ (delete them afterwards, or let the deployed bucket's lifecycle rules handle it).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from pathlib import Path

import boto3
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from andaaz.audio_formats import AUDIO_TYPES, media_format  # noqa: E402
from andaaz.extraction.bedrock_extractor import BedrockExtractor  # noqa: E402
from andaaz.extraction.postprocess import finalize  # noqa: E402
from andaaz.transcript import parse_transcribe_output  # noqa: E402

OK, FAIL, WARN = "[ OK ]", "[FAIL]", "[WARN]"

EXT_TO_TYPE = {".m4a": "audio/mp4", ".mp4": "audio/mp4", ".mp3": "audio/mpeg", ".wav": "audio/wav",
               ".webm": "audio/webm", ".ogg": "audio/ogg", ".flac": "audio/flac"}


def step(label: str) -> None:
    print(f"\n== {label}")


def fail(msg: str) -> None:
    print(f"{FAIL} {msg}")
    print("\nNO-GO: fix the item above and run preflight again.")
    sys.exit(1)


def check_identity(session: boto3.session.Session) -> None:
    step("1. Credentials and region")
    try:
        ident = session.client("sts").get_caller_identity()
    except (NoCredentialsError, ClientError, BotoCoreError) as exc:
        fail(f"No working AWS credentials ({type(exc).__name__}). Run `aws configure` or set AWS_PROFILE.")
    print(f"{OK} account {ident['Account']} as {ident['Arn'].split(':')[-1]}")
    print(f"{OK} region {session.region_name}")
    if session.region_name != "ap-south-1":
        print(f"{WARN} the PRD's home region is ap-south-1 (Mumbai).")


def check_transcribe(session: boto3.session.Session) -> None:
    step("2. Amazon Transcribe")
    try:
        session.client("transcribe").list_transcription_jobs(MaxResults=1)
    except ClientError as exc:
        fail(f"Transcribe not usable: {exc.response['Error']['Code']}")
    print(f"{OK} Transcribe API reachable")


def check_bedrock(session: boto3.session.Session, model_id: str) -> None:
    step("3. Amazon Bedrock")
    try:
        profiles = session.client("bedrock").list_inference_profiles(maxResults=100).get("inferenceProfileSummaries", [])
        claude = sorted(p["inferenceProfileId"] for p in profiles if "anthropic" in p["inferenceProfileId"])
        if claude:
            print(f"{OK} Claude inference profiles visible here:")
            for pid in claude:
                print(f"       {pid}{'   <- configured' if pid == model_id else ''}")
        else:
            print(f"{WARN} no Claude inference profiles listed in {session.region_name}")
    except ClientError as exc:
        print(f"{WARN} could not list inference profiles ({exc.response['Error']['Code']}); trying the model anyway")

    runtime = session.client("bedrock-runtime")
    try:
        started = time.monotonic()
        resp = runtime.converse(
            modelId=model_id,
            messages=[{"role": "user", "content": [{"text": "Reply with the single word: namaste"}]}],
            inferenceConfig={"maxTokens": 20},
        )
        text = "".join(b.get("text", "") for b in resp["output"]["message"]["content"]).strip()
        print(f"{OK} {model_id} answered {text!r} in {time.monotonic() - started:.1f}s")
    except ClientError as exc:
        code = exc.response["Error"]["Code"]
        hint = {
            "AccessDeniedException": "Enable model access / accept the model agreement in the Bedrock console.",
            "ValidationException": "The model id is wrong for this region. Pick one from the list above.",
            "ResourceNotFoundException": "The model id is wrong for this region. Pick one from the list above.",
            "ThrottlingException": "Throttled. Wait a minute and retry; check Bedrock quotas.",
        }.get(code, "")
        fail(f"Bedrock call failed: {code}. {hint}")


def run_audio(session: boto3.session.Session, model_id: str, audio: Path, bucket: str, languages: list[str]) -> None:
    step("4. Real recording: Transcribe + extraction")
    content_type = EXT_TO_TYPE.get(audio.suffix.lower())
    if not content_type or content_type not in AUDIO_TYPES:
        fail(f"Unsupported file type {audio.suffix}")
    s3 = session.client("s3")
    transcribe = session.client("transcribe")
    run_id = uuid.uuid4().hex[:10]
    key = f"preflight/{run_id}{audio.suffix.lower()}"
    out_key = f"preflight/{run_id}.json"
    s3.upload_file(str(audio), bucket, key, ExtraArgs={"ContentType": content_type})
    print(f"{OK} uploaded s3://{bucket}/{key}")

    job = f"andaaz-preflight-{run_id}"
    transcribe.start_transcription_job(
        TranscriptionJobName=job, Media={"MediaFileUri": f"s3://{bucket}/{key}"}, MediaFormat=media_format(content_type),
        IdentifyMultipleLanguages=True, LanguageOptions=languages, OutputBucketName=bucket, OutputKey=out_key,
    )
    started = time.monotonic()
    while True:
        status = transcribe.get_transcription_job(TranscriptionJobName=job)["TranscriptionJob"]
        state = status["TranscriptionJobStatus"]
        if state in ("COMPLETED", "FAILED"):
            break
        print(f"       transcribing... {time.monotonic() - started:.0f}s", end="\r")
        time.sleep(5)
    if state == "FAILED":
        fail(f"Transcribe failed: {status.get('FailureReason')}")
    text, langs = parse_transcribe_output(s3.get_object(Bucket=bucket, Key=out_key)["Body"].read())
    print(f"{OK} transcribed in {time.monotonic() - started:.0f}s, languages {langs}")
    print("\n--- transcript ---\n" + text + "\n------------------")

    started = time.monotonic()
    extractor = BedrockExtractor(model_id, session.region_name)
    recipe = finalize(extractor.extract(text), text, langs, extractor.name)
    print(f"{OK} extracted in {time.monotonic() - started:.1f}s")
    print(json.dumps(recipe.model_dump(), ensure_ascii=False, indent=2))
    unverified = [i.name for i in recipe.ingredients if not i.quote_verified]
    print(f"\n{OK if not unverified else WARN} ingredients with unverified quotes: {unverified or 'none'}")
    print(f"       ingredients {len(recipe.ingredients)}, steps {len(recipe.steps)}, "
          f"to confirm {sum(i.needs_confirmation for i in recipe.ingredients)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--region", default=None, help="defaults to your AWS config, else ap-south-1")
    parser.add_argument("--profile", default=None)
    parser.add_argument("--model", default="in.anthropic.claude-sonnet-5")
    parser.add_argument("--languages", default="en-IN,hi-IN")
    parser.add_argument("--audio", type=Path)
    parser.add_argument("--bucket", help="existing bucket in the same region (needed with --audio)")
    args = parser.parse_args()

    session = boto3.session.Session(profile_name=args.profile, region_name=args.region)
    if not session.region_name:
        session = boto3.session.Session(profile_name=args.profile, region_name="ap-south-1")
    check_identity(session)
    check_transcribe(session)
    check_bedrock(session, args.model)
    if args.audio:
        if not args.bucket:
            fail("--audio needs --bucket")
        run_audio(session, args.model, args.audio, args.bucket, args.languages.split(","))
    print("\nGO: the account can run Andaaz Se. Next: `sam build && sam deploy --guided` in infra/.")


if __name__ == "__main__":
    main()
