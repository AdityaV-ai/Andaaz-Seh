"""Indian-language recordings: the language hint, translations, and each engine's language settings."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from conftest import FakeTranscriber, make_service

from andaaz import languages
from andaaz.adapters.transcribers import AwsTranscriber
from andaaz.adapters.whisper_transcriber import WhisperTranscriber
from andaaz.ports import JobState, TranscriptionResult
from andaaz.service import InvalidRequest
from andaaz.status import Status


def test_normalize_and_tag():
    assert languages.normalize("ta-IN") == "ta"
    assert languages.normalize("TA") == "ta"
    assert languages.normalize(None) == "auto"
    assert languages.normalize("xx") == "auto"
    assert languages.tag("ta") == "ta-IN"
    assert languages.tag("ur") == "ur-IN"  # no Transcribe code, still a sensible tag


def _upload(service, language="auto"):
    record, _ = service.create_audio("audio/mpeg", 10, language=language)
    service.storage.write_bytes(record.audio_key, b"x" * 10, "audio/mpeg")
    service.on_audio_uploaded(record.audio_key)
    return record


def test_language_hint_reaches_the_transcriber(tmp_path):
    fake = FakeTranscriber()
    service = make_service(tmp_path, transcriber=fake)
    record = _upload(service, "ta-IN")
    assert fake.started_languages == ["ta"]
    assert service.get(record.recipe_id).spoken_language == "ta"


def test_unsupported_language_is_refused(tmp_path):
    fake = FakeTranscriber()
    fake.languages = ("hi", "en")
    service = make_service(tmp_path, transcriber=fake)
    with pytest.raises(InvalidRequest) as err:
        service.create_audio("audio/mpeg", 10, language="ta")
    assert err.value.code == "LANGUAGE_UNSUPPORTED"
    service.create_audio("audio/mpeg", 10, language="auto")  # auto is always fine


def test_translation_is_kept_beside_the_original_words(tmp_path):
    fake = FakeTranscriber()
    fake.default = TranscriptionResult(
        state=JobState.COMPLETED,
        transcript="ஒரு கப் தண்ணீர் கொதிக்க வைக்கவும். இரண்டு ஸ்பூன் சர்க்கரை சேர்க்கவும்.",
        languages=["ta-IN", "en-IN"],
        translation="Boil one cup of water. Add two spoons of sugar.",
    )
    service = make_service(tmp_path, transcriber=fake)
    record = service.get(_upload(service, "ta").recipe_id)
    assert record.status == Status.READY
    original, _, english = record.transcript.partition(languages.TRANSLATION_HEADER)
    assert "தண்ணீர்" in original
    assert "Boil one cup of water" in english
    names = [i.name.lower() for i in record.recipe.ingredients]
    assert any("water" in n for n in names) and any("sugar" in n for n in names)
    assert all(i.quote_verified for i in record.recipe.ingredients)


def test_aws_language_params():
    t = AwsTranscriber(client=None, storage=None, language_options=["en-IN", "hi-IN"])
    assert t._language_params("auto") == {"IdentifyMultipleLanguages": True, "LanguageOptions": ["en-IN", "hi-IN"]}
    assert t._language_params("ta") == {"IdentifyMultipleLanguages": True, "LanguageOptions": ["ta-IN", "en-IN"]}
    assert t._language_params("en") == {"LanguageCode": "en-IN"}
    assert "ur" not in t.languages  # Transcribe has no batch Urdu (India) model listed


class _Model:
    """Stands in for faster-whisper: returns one segment per task and records the calls."""

    def __init__(self):
        self.calls = []

    def transcribe(self, audio, **kw):
        self.calls.append(kw)
        text = "One cup of water." if kw["task"] == "translate" else "ஒரு கப் தண்ணீர்."
        return iter([SimpleNamespace(text=text)]), SimpleNamespace(language=kw["language"])


class _Storage:
    def read_bytes(self, key):
        return b"audio"


def _run(language):
    model = _Model()
    t = WhisperTranscriber(_Storage(), "small", model_factory=lambda: model)
    from andaaz.adapters.whisper_transcriber import _Job

    t._jobs["r1"] = _Job()
    t._run("r1", "k", "audio/mpeg", language)  # run synchronously instead of on the worker thread
    return t.result("r1"), model


def test_whisper_uses_the_chosen_language_and_adds_a_translation():
    result, model = _run("ta")
    assert result.state == JobState.COMPLETED
    assert [c["task"] for c in model.calls] == ["transcribe", "translate"]
    assert all(c["language"] == "ta" for c in model.calls)
    assert result.transcript == "ஒரு கப் தண்ணீர்."
    assert result.translation == "One cup of water."
    assert result.languages == ["ta-IN", "en-IN"]


def test_whisper_hindi_needs_no_translation():
    result, model = _run("hi")
    assert [c["task"] for c in model.calls] == ["transcribe"]
    assert result.translation is None
