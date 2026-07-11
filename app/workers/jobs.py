from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from uuid import uuid4


@dataclass(slots=True)
class JobEnvelope:
    task: str
    payload: dict
    label: str = "job"
    job_id: str = field(default_factory=lambda: str(uuid4()))
    attempt: int = 1
    max_attempts: int = 3
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def __post_init__(self):
        if not self.task.strip():
            raise ValueError("task é obrigatória")
        if self.attempt < 1 or self.max_attempts < 1:
            raise ValueError("attempt e max_attempts devem ser positivos")

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_json(cls, raw: str):
        data = json.loads(raw)
        return cls(**data)

    def next_attempt(self):
        return JobEnvelope(
            task=self.task, payload=self.payload, label=self.label, job_id=self.job_id,
            attempt=self.attempt + 1, max_attempts=self.max_attempts, created_at=self.created_at,
        )
