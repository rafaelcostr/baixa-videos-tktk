import pytest

from app.workers.jobs import JobEnvelope


def test_job_envelope_roundtrip_and_retry():
    job = JobEnvelope(task="collection", payload={"collection_id": 7}, label="collection-7")
    restored = JobEnvelope.from_json(job.to_json())
    retry = restored.next_attempt()
    assert restored.job_id == job.job_id
    assert retry.job_id == job.job_id
    assert retry.attempt == 2
    assert retry.payload == {"collection_id": 7}

def test_job_envelope_rejects_invalid_attempt():
    with pytest.raises(ValueError):
        JobEnvelope(task="collection", payload={}, attempt=0)
