"""Recipe processing states. The only place allowed transitions are defined."""

from __future__ import annotations

from enum import StrEnum


class Status(StrEnum):
    UPLOADING = "UPLOADING"
    TRANSCRIBING = "TRANSCRIBING"
    STRUCTURING = "STRUCTURING"
    READY = "READY"
    FAILED = "FAILED"


ALLOWED_TRANSITIONS: dict[Status, frozenset[Status]] = {
    Status.UPLOADING: frozenset({Status.TRANSCRIBING, Status.FAILED}),
    Status.TRANSCRIBING: frozenset({Status.STRUCTURING, Status.FAILED}),
    Status.STRUCTURING: frozenset({Status.READY, Status.FAILED}),
    Status.READY: frozenset(),
    # A failed recipe can be retried from the last stage that has its input.
    Status.FAILED: frozenset({Status.TRANSCRIBING, Status.STRUCTURING}),
}

TERMINAL = frozenset({Status.READY, Status.FAILED})


def can_transition(current: Status, target: Status) -> bool:
    return target in ALLOWED_TRANSITIONS[current]


class InvalidTransition(Exception):
    def __init__(self, current: Status, target: Status):
        super().__init__(f"Cannot move from {current} to {target}")
        self.current = current
        self.target = target
