"""Local, offline speech-to-text with Whisper (faster-whisper / CTranslate2, MIT licence).

The open-source stand-in for Amazon Transcribe in local development, and a fallback later. It runs
in a background thread and reports each decoded segment as it arrives, so the UI can show the words
appearing live. Needs `pip install faster-whisper`; the model downloads to the Hugging Face cache on first use.
"""

from __future__ import annotations

import logging
import tempfile
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from andaaz.audio_formats import extension
from andaaz.languages import BY_CODE, BY_WHISPER, LANGUAGES, OFFLINE_READABLE, TRANSLATION_HEADER, normalize, tag
from andaaz.ports import JobState, TranscriptionResult

log = logging.getLogger("andaaz.whisper")



def _load_audio(path: str) -> Any:
    from faster_whisper import decode_audio

    return decode_audio(path, sampling_rate=16000)

# Nudges Whisper toward kitchen vocabulary and toward keeping Hinglish as spoken.
INITIAL_PROMPT = (
    "Recipe, spoken by a home cook in Hindi and English. Aloo gobhi, dal tadka, paneer, roti, kadhai, tadka. "
    "Namak, haldi, jeera, tel, ghee, pyaaz, tamatar, adrak, lehsun, garam masala, hara dhania, "
    "thoda sa, chutki bhar, do chammach, ek katori. नमक, हल्दी, जीरा, तेल, प्याज़, कड़ाही।"
)


@dataclass
class _Job:
    state: JobState = JobState.RUNNING
    text_parts: list[str] = field(default_factory=list)
    translation_parts: list[str] | None = None
    languages: list[str] = field(default_factory=list)
    failure: str | None = None


class WhisperTranscriber:
    name = "whisper-local"
    languages: tuple[str, ...] = tuple(l.code for l in LANGUAGES if l.whisper)

    def __init__(
        self,
        storage: Any,
        model_size: str = "small",
        device: str = "cpu",
        compute_type: str = "int8",
        model_factory: Callable[[], Any] | None = None,
    ):
        self._storage = storage
        self._model_size = model_size
        self._device = device
        self._compute_type = compute_type
        self._model_factory = model_factory
        self._model: Any = None
        self._model_lock = threading.Lock()
        self._jobs: dict[str, _Job] = {}
        self._jobs_lock = threading.Lock()
        # Whisper is CPU-heavy: one recording at a time, the rest queue.
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="andaaz-whisper")
        #: Set by the container: called with (recipe_id, transcript so far) after every segment.
        self.on_partial: Callable[[str, str], None] | None = None

    def _get_model(self) -> Any:
        with self._model_lock:
            if self._model is None:
                if self._model_factory:
                    self._model = self._model_factory()
                else:
                    from faster_whisper import WhisperModel

                    log.info("loading whisper model", extra={"model": self._model_size})
                    self._model = WhisperModel(self._model_size, device=self._device, compute_type=self._compute_type)
            return self._model

    def start(self, recipe_id: str, audio_key: str, content_type: str, language: str = "auto") -> None:
        with self._jobs_lock:
            existing = self._jobs.get(recipe_id)
            if existing and existing.state == JobState.RUNNING:
                return  # duplicate start: idempotent
            self._jobs[recipe_id] = _Job()
        self._pool.submit(self._run, recipe_id, audio_key, content_type, normalize(language))

    def _partial(self, recipe_id: str, job: _Job) -> None:
        if not self.on_partial:
            return
        text = " ".join(job.text_parts)
        if job.translation_parts is not None:
            text += "\n\n" + TRANSLATION_HEADER + "\n" + " ".join(job.translation_parts)
        try:
            self.on_partial(recipe_id, text)
        except Exception:
            log.exception("partial transcript update failed", extra={"recipe_id": recipe_id})

    def _decode(self, model: Any, audio: Any, *, language: str | None, task: str, parts: list[str], recipe_id: str,
                job: _Job) -> Any:
        prompt = INITIAL_PROMPT if task == "transcribe" and language in ("hi", "en") else None
        segments, info = model.transcribe(
            audio, beam_size=5, vad_filter=True, language=language, task=task,
            initial_prompt=prompt, condition_on_previous_text=False,
        )
        for segment in segments:  # a generator: decoding happens as we iterate
            text = (segment.text or "").strip()
            if text:
                parts.append(text)
                self._partial(recipe_id, job)
        return info

    def _run(self, recipe_id: str, audio_key: str, content_type: str, language: str) -> None:
        job = self._jobs[recipe_id]
        tmp: Path | None = None
        try:
            data = self._storage.read_bytes(audio_key)
            with tempfile.NamedTemporaryFile(suffix="." + extension(content_type), delete=False) as f:
                f.write(data)
                tmp = Path(f.name)
            model = self._get_model()
            audio = _load_audio(str(tmp)) if not self._model_factory else str(tmp)

            # 1. Which language? The person's choice, else Whisper's guess (limited to Indian languages + English).
            code = BY_CODE[language].whisper if language in BY_CODE else self._detect(model, audio)
            lang = BY_WHISPER.get(code or "")
            if lang:
                job.languages = [tag(lang.code)] + (["en-IN"] if lang.code not in ("en",) else [])

            # 2. The words, in the language's own script.
            self._decode(model, audio, language=code, task="transcribe", parts=job.text_parts, recipe_id=recipe_id, job=job)

            # 3. Languages the offline reader can't read get an English translation alongside (never instead).
            if lang and lang.code not in OFFLINE_READABLE and job.text_parts:
                job.translation_parts = []
                self._decode(model, audio, language=code, task="translate", parts=job.translation_parts,
                             recipe_id=recipe_id, job=job)
            job.state = JobState.COMPLETED
            log.info("whisper done", extra={"recipe_id": recipe_id, "segments": len(job.text_parts),
                                            "language": code, "translated": job.translation_parts is not None})
        except Exception as exc:
            log.exception("whisper failed", extra={"recipe_id": recipe_id})
            job.failure = type(exc).__name__
            job.state = JobState.FAILED
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)

    def _detect(self, model: Any, audio: Any) -> str | None:
        """Most likely language among the ones we support (Whisper alone sometimes picks a neighbour, e.g. Sindhi)."""
        detect = getattr(model, "detect_language", None)
        if detect is None or isinstance(audio, str):
            return None  # let transcribe() detect
        try:
            _best, _prob, ranked = detect(audio=audio, language_detection_segments=2)
        except Exception:
            log.warning("language detection failed; letting Whisper decide")
            return None
        for code, _p in ranked:
            if code in BY_WHISPER:
                return code
        return None

    def result(self, recipe_id: str) -> TranscriptionResult:
        job = self._jobs.get(recipe_id)
        if job is None:
            # The server restarted mid-job: in-memory work is gone.
            return TranscriptionResult(state=JobState.FAILED, failure_reason="transcription was interrupted")
        if job.state == JobState.RUNNING:
            return TranscriptionResult(state=JobState.RUNNING)
        if job.state == JobState.FAILED:
            return TranscriptionResult(state=JobState.FAILED, failure_reason=job.failure)
        translation = " ".join(job.translation_parts) if job.translation_parts else None
        return TranscriptionResult(
            state=JobState.COMPLETED, transcript=" ".join(job.text_parts),
            languages=job.languages or ["hi-IN"], translation=translation,
        )

    def discard(self, recipe_id: str) -> None:
        with self._jobs_lock:
            job = self._jobs.get(recipe_id)
            if job and job.state != JobState.RUNNING:
                del self._jobs[recipe_id]


def whisper_available() -> bool:
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        return False
    return True
