from dataclasses import dataclass
from enum import StrEnum
from typing import Generic, TypeVar

T = TypeVar("T")

class StageStatus(StrEnum):
    SUCCESS = "success"
    SKIPPED = "skipped"
    FAILED = "failed"

@dataclass(slots=True)
class StageResult(Generic[T]):
    status: StageStatus
    value: T | None = None
    reason: str | None = None
    retryable: bool = False

    @classmethod
    def success(cls, value: T):
        return cls(status=StageStatus.SUCCESS, value=value)

    @classmethod
    def skipped(cls, reason: str):
        return cls(status=StageStatus.SKIPPED, reason=reason)

    @classmethod
    def failed(cls, reason: str, *, retryable: bool = False):
        return cls(status=StageStatus.FAILED, reason=reason, retryable=retryable)

    @property
    def ok(self) -> bool:
        return self.status is StageStatus.SUCCESS
