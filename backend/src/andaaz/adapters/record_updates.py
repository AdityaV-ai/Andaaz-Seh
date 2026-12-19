"""Applying changes to a record; shared by every repository adapter so they behave identically."""

from __future__ import annotations

import time

from andaaz.records import RecipeRecord, now_iso
from andaaz.status import InvalidTransition, Status, can_transition


def with_fields(record: RecipeRecord, **fields) -> RecipeRecord:
    if "status" in fields:
        raise ValueError("Use transition() to change status")
    merged = record.model_copy(update={**fields, "updated_at": now_iso(), "version": record.version + 1})
    return RecipeRecord.model_validate(merged.model_dump())


def with_transition(record: RecipeRecord, target: Status, **fields) -> RecipeRecord:
    if not can_transition(record.status, target):
        raise InvalidTransition(record.status, target)
    stamp = now_iso()
    timings = {**record.timings, target.value: stamp}
    merged = record.model_copy(
        update={**fields, "status": target, "updated_at": stamp, "timings": timings, "version": record.version + 1}
    )
    return RecipeRecord.model_validate(merged.model_dump())


def is_expired(record: RecipeRecord) -> bool:
    return record.expires_at is not None and record.expires_at <= int(time.time())
