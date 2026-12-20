"""Configuration from environment variables. Every adapter is chosen independently.

Local development needs no variables at all. See backend/.env.example for the full list.
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    return value if value not in (None, "") else default


@dataclass(frozen=True)
class Settings:
    repository: str = "sqlite"          # sqlite | dynamodb
    storage: str = "local"              # local | s3
    transcriber: str = "auto"           # auto (whisper if installed, else none) | whisper | none | aws
    extractor: str = "offline"          # offline | bedrock
    scheduler: str = "thread"           # thread | lambda | inline
    videos: str = "auto"                # auto (youtube if yt-dlp installed) | youtube | none
    youtube_proxy: str | None = None    # http(s)://user:pass@host:port — gets past YouTube's bot check on AWS
    youtube_api_key: str | None = None  # YouTube Data API v3 key — title + description when yt-dlp is blocked
    aws_region: str = "ap-south-1"
    table_name: str | None = None
    authors_table: str | None = None
    comments_table: str | None = None
    bucket_name: str | None = None
    structurer_function: str | None = None
    bedrock_model_id: str = "in.anthropic.claude-sonnet-5"
    whisper_model: str = "small"
    bedrock_region: str | None = None
    transcribe_languages: tuple[str, ...] = ("en-IN", "hi-IN")
    data_dir: Path = Path(".data")
    public_base_url: str = "http://127.0.0.1:8000"
    local_upload_secret: bytes = field(default_factory=lambda: secrets.token_bytes(32))
    allowed_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> Settings:
        secret = _env("ANDAAZ_LOCAL_UPLOAD_SECRET")
        return cls(
            repository=_env("ANDAAZ_REPOSITORY", "sqlite"),
            storage=_env("ANDAAZ_STORAGE", "local"),
            transcriber=_env("ANDAAZ_TRANSCRIBER", "auto"),
            extractor=_env("ANDAAZ_EXTRACTOR", "offline"),
            scheduler=_env("ANDAAZ_SCHEDULER", "thread"),
            videos=_env("ANDAAZ_VIDEOS", "auto"),
            youtube_proxy=_env("ANDAAZ_YOUTUBE_PROXY") or None,
            youtube_api_key=_env("ANDAAZ_YOUTUBE_API_KEY") or None,
            aws_region=_env("AWS_REGION", _env("AWS_DEFAULT_REGION", "ap-south-1")),
            table_name=_env("ANDAAZ_TABLE"),
            authors_table=_env("ANDAAZ_AUTHORS_TABLE"),
            comments_table=_env("ANDAAZ_COMMENTS_TABLE"),
            bucket_name=_env("ANDAAZ_BUCKET"),
            structurer_function=_env("ANDAAZ_STRUCTURER_FUNCTION"),
            bedrock_model_id=_env("ANDAAZ_BEDROCK_MODEL_ID", "in.anthropic.claude-sonnet-5"),
            whisper_model=_env("ANDAAZ_WHISPER_MODEL", "small"),
            bedrock_region=_env("ANDAAZ_BEDROCK_REGION"),
            transcribe_languages=tuple((_env("ANDAAZ_TRANSCRIBE_LANGUAGES", "en-IN,hi-IN") or "").split(",")),
            data_dir=Path(_env("ANDAAZ_DATA_DIR", ".data")),
            public_base_url=_env("ANDAAZ_PUBLIC_BASE_URL", "http://127.0.0.1:8000"),
            local_upload_secret=secret.encode() if secret else secrets.token_bytes(32),
            allowed_origins=tuple(o.strip() for o in (_env("ANDAAZ_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173") or "").split(",") if o.strip()),
            log_level=_env("ANDAAZ_LOG_LEVEL", "INFO"),
        )

    def validate(self) -> None:
        choices = {
            "repository": ("sqlite", "dynamodb"), "storage": ("local", "s3"), "transcriber": ("auto", "whisper", "none", "aws"),
            "extractor": ("offline", "bedrock"), "scheduler": ("thread", "lambda", "inline"),
            "videos": ("auto", "youtube", "none"),
        }
        for attr, allowed in choices.items():
            if getattr(self, attr) not in allowed:
                raise ValueError(f"ANDAAZ_{attr.upper()} must be one of {allowed}, got {getattr(self, attr)!r}")
        if self.repository == "dynamodb" and not (self.table_name and self.authors_table and self.comments_table):
            raise ValueError("ANDAAZ_TABLE, ANDAAZ_AUTHORS_TABLE and ANDAAZ_COMMENTS_TABLE are required when ANDAAZ_REPOSITORY=dynamodb")
        if self.storage == "s3" and not self.bucket_name:
            raise ValueError("ANDAAZ_BUCKET is required when ANDAAZ_STORAGE=s3")
        if self.transcriber == "aws" and self.storage != "s3":
            raise ValueError("ANDAAZ_TRANSCRIBER=aws needs ANDAAZ_STORAGE=s3 (Transcribe reads audio from S3)")
        if self.scheduler == "lambda" and not self.structurer_function:
            raise ValueError("ANDAAZ_STRUCTURER_FUNCTION is required when ANDAAZ_SCHEDULER=lambda")
