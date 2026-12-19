"""Builds the service and its adapters from Settings. The only place adapters are chosen."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from andaaz.adapters.local_storage import LocalBlobStorage
from andaaz.adapters.schedulers import InlineScheduler, LambdaScheduler, ThreadScheduler
from andaaz.adapters.sqlite_repository import SqliteRecipeRepository
from andaaz.adapters.transcribers import AwsTranscriber, NoTranscriber
from andaaz.extraction.offline_extractor import OfflineExtractor
from andaaz.service import RecipeService
from andaaz.settings import Settings


@dataclass
class Container:
    settings: Settings
    service: RecipeService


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
        from andaaz.adapters.dynamodb_repository import DynamoRecipeRepository

        repo = DynamoRecipeRepository(boto_session.resource("dynamodb").Table(settings.table_name))
    else:
        repo = SqliteRecipeRepository(settings.data_dir / "andaaz.sqlite3")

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

    if settings.transcriber == "aws":
        transcriber = AwsTranscriber(boto_session.client("transcribe"), storage, list(settings.transcribe_languages))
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

    service = RecipeService(repo, storage, transcriber, extractor, scheduler)
    scheduler.service = service
    return Container(settings=settings, service=service)


@lru_cache(maxsize=1)
def default_container() -> Container:
    return build_container(Settings.from_env())
