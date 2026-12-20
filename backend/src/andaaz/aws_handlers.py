"""AWS Lambda entry points. Thin: parse the event, call the service.

- api_handler:        API Gateway HTTP API (payload 2.0) -> FastAPI via Mangum
- upload_handler:     S3 ObjectCreated on audio/ -> start transcription
- structure_handler:  EventBridge "Transcribe Job State Change", or {"action": "structure", "recipe_id": …}
"""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import unquote_plus

from andaaz.adapters.transcribers import recipe_id_from_job
from andaaz.container import default_container
from andaaz.logging_setup import configure_logging
from andaaz.ports import RecordNotFound

_container = default_container()
configure_logging(_container.settings.log_level)
log = logging.getLogger("andaaz.lambda")
_api = None


def api_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    global _api
    if _api is None:
        from mangum import Mangum

        from andaaz.api.app import create_app

        _api = Mangum(create_app(_container), lifespan="off")
    return _api(event, context)


def upload_handler(event: dict[str, Any], context: Any) -> None:
    service = _container.service
    for record in event.get("Records", []):
        key = unquote_plus(record.get("s3", {}).get("object", {}).get("key", ""))
        try:
            service.on_audio_uploaded(key)
        except RecordNotFound:
            log.warning("upload for unknown or expired recipe")


def structure_handler(event: dict[str, Any], context: Any) -> None:
    service = _container.service
    if event.get("action") in ("structure", "video"):
        recipe_id = event.get("recipe_id", "")
        try:
            if event["action"] == "video":
                service.process_video(recipe_id)
            else:
                service.structure(recipe_id)
        except RecordNotFound:
            log.warning("work requested for unknown recipe", extra={"recipe_id": recipe_id})
        return

    detail = event.get("detail", {})
    # Event shape is logged (field names and status only, no content) so it can be checked against the PRD.
    log.info("transcribe event", extra={
        "detail_type": event.get("detail-type"), "detail_keys": sorted(detail),
        "job_status": detail.get("TranscriptionJobStatus"),
    })
    recipe_id = recipe_id_from_job(detail.get("TranscriptionJobName", ""))
    if not recipe_id:
        log.info("ignoring transcription job not started by Andaaz Se")
        return
    try:
        finished = service.on_transcription_finished(recipe_id)
    except RecordNotFound:
        log.warning("transcription event for unknown recipe", extra={"recipe_id": recipe_id})
        return
    if not finished:
        # EventBridge only fires on COMPLETED/FAILED, so this means Transcribe's API is lagging. Retry via Lambda.
        raise RuntimeError(f"transcription for {recipe_id} not finished yet")
