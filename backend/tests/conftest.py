from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import pytest

# Keep any module-level default container (aws_handlers, local_server) away from the repo's .data folder.
os.environ.setdefault("ANDAAZ_DATA_DIR", tempfile.mkdtemp(prefix="andaaz-test-"))
os.environ.setdefault("AWS_DEFAULT_REGION", "ap-south-1")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")

from andaaz.adapters.local_storage import LocalBlobStorage  # noqa: E402
from andaaz.adapters.schedulers import InlineScheduler  # noqa: E402
from andaaz.adapters.sqlite_repository import (  # noqa: E402
    SqliteAuthorRepository,
    SqliteCommentRepository,
    SqliteDatabase,
    SqliteRecipeRepository,
)
from andaaz.community import CommunityService  # noqa: E402
from andaaz.container import Container  # noqa: E402
from andaaz.extraction.offline_extractor import OfflineExtractor  # noqa: E402
from andaaz.ports import JobState, TranscriptionResult  # noqa: E402
from andaaz.service import RecipeService  # noqa: E402
from andaaz.settings import Settings  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"

ALOO_GOBHI = (
    "Aaj hum aloo gobhi banayenge, chaar logon ke liye. Iske liye humein chahiye do aloo, ek gobhi, do pyaaz, "
    "thoda sa namak aur chutki bhar haldi. Sabse pehle kadhai mein do chammach tel garam karo. Phir jeera daalo "
    "aur jab jeera chatakne lage tab pyaaz daal do. Pyaaz ko sunehra hone tak bhuno, lagbhag paanch minute. "
    "Uske baad haldi, lal mirch aur namak swaad anusaar daalo. Ab aloo gobhi daal ke dhak do aur dus minute "
    "pakao jab tak aloo naram na ho jaye. Last mein hara dhania daal ke garam garam serve karo."
)


@dataclass
class FakeTranscriber:
    """Scriptable transcriber: set ``outcomes[recipe_id]`` or ``default`` to a TranscriptionResult."""

    name: str = "fake"
    default: TranscriptionResult = field(
        default_factory=lambda: TranscriptionResult(state=JobState.COMPLETED, transcript=ALOO_GOBHI, languages=["hi-IN", "en-IN"])
    )
    outcomes: dict[str, TranscriptionResult] = field(default_factory=dict)
    started: list[str] = field(default_factory=list)
    discarded: list[str] = field(default_factory=list)
    fail_start: bool = False
    languages: tuple[str, ...] = ("hi", "en", "bn", "ta", "te", "mr", "gu", "kn", "ml", "pa")
    started_languages: list[str] = field(default_factory=list)

    def start(self, recipe_id: str, audio_key: str, content_type: str, language: str = "auto") -> None:
        if self.fail_start:
            raise RuntimeError("boom")
        self.started.append(recipe_id)
        self.started_languages.append(language)

    def result(self, recipe_id: str) -> TranscriptionResult:
        return self.outcomes.get(recipe_id, self.default)

    def discard(self, recipe_id: str) -> None:
        self.discarded.append(recipe_id)


class ManualScheduler(InlineScheduler):
    """Records work instead of running it, so tests can control timing."""

    def __init__(self) -> None:
        super().__init__()
        self.structure_calls: list[str] = []
        self.watch_calls: list[str] = []
        self.video_calls: list[str] = []

    def structure_later(self, recipe_id: str) -> None:
        self.structure_calls.append(recipe_id)

    def video_later(self, recipe_id: str) -> None:
        self.video_calls.append(recipe_id)

    def watch_transcription(self, recipe_id: str) -> None:
        self.watch_calls.append(recipe_id)


def make_community(tmp_path: Path, service: RecipeService) -> CommunityService:
    db = SqliteDatabase(tmp_path / "db.sqlite3")
    return CommunityService(service.repo, SqliteAuthorRepository(db), SqliteCommentRepository(db))


def make_service(tmp_path: Path, transcriber=None, extractor=None, scheduler=None) -> RecipeService:
    repo = SqliteRecipeRepository(tmp_path / "db.sqlite3")
    storage = LocalBlobStorage(tmp_path / "blobs", "http://testserver", b"secret")
    scheduler = scheduler or InlineScheduler()
    service = RecipeService(repo, storage, transcriber or FakeTranscriber(), extractor or OfflineExtractor(), scheduler)
    scheduler.service = service
    return service


@pytest.fixture
def service(tmp_path):
    return make_service(tmp_path)


@pytest.fixture
def container_factory(tmp_path):
    def build(**kwargs) -> Container:
        settings = Settings(data_dir=tmp_path, public_base_url="http://testserver", scheduler="inline",
                            allowed_origins=("http://localhost:5173",))
        service = make_service(tmp_path, **kwargs)
        return Container(settings=settings, service=service, community=make_community(tmp_path, service))

    return build
