"""Builds the service and its adapters from Settings. The only place adapters are chosen."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from andaaz.adapters.local_storage import LocalBlobStorage
from andaaz.adapters.schedulers import InlineScheduler, LambdaScheduler, ThreadScheduler
from andaaz.adapters.sqlite_repository import (
    SqliteAuthorRepository,
    SqliteCommentRepository,
    SqliteDatabase,
    SqliteRecipeRepository,
)
from andaaz.community import CommunityService
from andaaz.adapters.transcribers import AwsTranscriber, NoTranscriber
from andaaz.adapters.whisper_transcriber import WhisperTranscriber, whisper_available
from andaaz.adapters.youtube_source import YtDlpVideoSource, youtube_available
from andaaz.extraction.offline_extractor import OfflineExtractor
from andaaz.service import RecipeService
from andaaz.settings import Settings


@dataclass
class Container:
    settings: Settings
    service: RecipeService
    community: CommunityService


def build_container(settings: Settings) -> Container:
    settings.validate()
    boto_session = None
    needs_aws = (
        settings.repository == "dynamodb" or settings.storage == "s3"
        or settings.transcriber == "aws" or settings.scheduler == "lambda"
    )
    if needs_aws:
        import boto3

        boto_session = boto3.session.Session(region_name=settings.aws_region)

    if settings.repository == "dynamodb":
        from andaaz.adapters.dynamodb_repository import (
            DynamoAuthorRepository,
            DynamoCommentRepository,
            DynamoRecipeRepository,
        )

        ddb = boto_session.resource("dynamodb")
        repo = DynamoRecipeRepository(ddb.Table(settings.table_name))
        authors = DynamoAuthorRepository(ddb.Table(settings.authors_table))
        comments = DynamoCommentRepository(ddb.Table(settings.comments_table))
    else:
        db = SqliteDatabase(settings.data_dir / "andaaz.sqlite3")
        repo = SqliteRecipeRepository(db)
        authors = SqliteAuthorRepository(db)
        comments = SqliteCommentRepository(db)

    if settings.storage == "s3":
        from botocore.config import Config

        from andaaz.adapters.s3_storage import S3BlobStorage

        s3 = boto_session.client(
            "s3", config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
            endpoint_url=f"https://s3.{settings.aws_region}.amazonaws.com",
        )
        storage = S3BlobStorage(s3, settings.bucket_name)
    else:
        storage = LocalBlobStorage(settings.data_dir / "blobs", settings.public_base_url, settings.local_upload_secret)

    choice = settings.transcriber
    if choice == "auto":
        choice = "whisper" if whisper_available() else "none"
    if choice == "aws":
        transcriber = AwsTranscriber(boto_session.client("transcribe"), storage, list(settings.transcribe_languages))
    elif choice == "whisper":
        transcriber = WhisperTranscriber(storage, model_size=settings.whisper_model)
    else:
        transcriber = NoTranscriber()

    if settings.extractor == "bedrock":
        from andaaz.extraction.bedrock_extractor import BedrockExtractor

        extractor = BedrockExtractor(settings.bedrock_model_id, settings.bedrock_region or settings.aws_region)
    else:
        extractor = OfflineExtractor()

    if settings.scheduler == "lambda":
        scheduler = LambdaScheduler(boto_session.client("lambda"), settings.structurer_function)
    elif settings.scheduler == "inline":
        scheduler = InlineScheduler()
    else:
        scheduler = ThreadScheduler()

    videos_choice = settings.videos
    if videos_choice == "auto":
        videos_choice = "youtube" if youtube_available() else "none"
    videos = (
        YtDlpVideoSource(proxy=settings.youtube_proxy, api_key=settings.youtube_api_key)
        if videos_choice == "youtube" else None
    )

    service = RecipeService(repo, storage, transcriber, extractor, scheduler, videos)
    scheduler.service = service
    if isinstance(transcriber, WhisperTranscriber):
        transcriber.on_partial = service.record_partial_transcript
    return Container(settings=settings, service=service, community=CommunityService(repo, authors, comments))


@lru_cache(maxsize=1)
def default_container() -> Container:
    return build_container(Settings.from_env())
