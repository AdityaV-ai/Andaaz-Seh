"""Where background pipeline work runs."""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

log = logging.getLogger("andaaz.scheduler")


class InlineScheduler:
    """Runs work immediately in the caller's thread. Used in tests."""

    def __init__(self) -> None:
        self.service: Any = None

    def structure_later(self, recipe_id: str) -> None:
        self.service.structure(recipe_id)

    def video_later(self, recipe_id: str) -> None:
        self.service.process_video(recipe_id)

    def watch_transcription(self, recipe_id: str) -> None:
        while not self.service.on_transcription_finished(recipe_id):
            time.sleep(0.01)


class ThreadScheduler:
    """Local development: a small thread pool; transcription jobs are polled every few seconds."""

    def __init__(self, workers: int = 2, poll_seconds: float = 3.0, poll_timeout: float = 20 * 60) -> None:
        self.service: Any = None
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="andaaz-pipeline")
        self._poll = poll_seconds
        self._timeout = poll_timeout
        self._stopping = threading.Event()

    def _submit(self, fn: Callable[[], None], recipe_id: str) -> None:
        def run() -> None:
            try:
                fn()
            except Exception:
                log.exception("background task failed", extra={"recipe_id": recipe_id})

        self._pool.submit(run)

    def structure_later(self, recipe_id: str) -> None:
        self._submit(lambda: self.service.structure(recipe_id), recipe_id)

    def video_later(self, recipe_id: str) -> None:
        self._submit(lambda: self.service.process_video(recipe_id), recipe_id)

    def watch_transcription(self, recipe_id: str) -> None:
        def poll() -> None:
            deadline = time.monotonic() + self._timeout
            while time.monotonic() < deadline and not self._stopping.is_set():
                if self.service.on_transcription_finished(recipe_id):
                    return
                self._stopping.wait(self._poll)

        self._submit(poll, recipe_id)

    def shutdown(self) -> None:
        self._stopping.set()
        self._pool.shutdown(wait=False, cancel_futures=True)


class LambdaScheduler:
    """AWS: structuring runs in the structurer Lambda (invoked asynchronously); EventBridge watches Transcribe."""

    def __init__(self, lambda_client: Any, structurer_function: str) -> None:
        self.service: Any = None
        self._lambda = lambda_client
        self._function = structurer_function

    def structure_later(self, recipe_id: str) -> None:
        self._lambda.invoke(
            FunctionName=self._function,
            InvocationType="Event",
            Payload=json.dumps({"action": "structure", "recipe_id": recipe_id}).encode(),
        )

    def video_later(self, recipe_id: str) -> None:
        # Reading captions and structuring both run in the structurer Lambda (5-minute timeout).
        self._lambda.invoke(
            FunctionName=self._function,
            InvocationType="Event",
            Payload=json.dumps({"action": "video", "recipe_id": recipe_id}).encode(),
        )

    def watch_transcription(self, recipe_id: str) -> None:
        return None  # the EventBridge rule on "Transcribe Job State Change" does this
