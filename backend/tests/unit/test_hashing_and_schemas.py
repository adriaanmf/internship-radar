import uuid

from app.core.hashing import compute_job_dedup_hash
from app.schemas.profile import ProfileUpdate


def test_dedup_hash_normalizes_whitespace_and_isolates_by_owner() -> None:
    hash_a = compute_job_dedup_hash(
        source="manual",
        title="  Backend   Intern ",
        company="Acme Corp",
        url="https://example.com/jobs/1",
    )
    hash_b = compute_job_dedup_hash(
        source="manual",
        title="backend intern",
        company="  acme corp ",
        url="https://example.com/jobs/1",
    )
    assert hash_a == hash_b

    user_id = uuid.uuid4()
    hash_user = compute_job_dedup_hash(
        source="manual",
        title="Backend Intern",
        company="Acme Corp",
        url="https://example.com/jobs/1",
        owner_user_id=user_id,
    )
    assert hash_user != hash_a


def test_profile_update_deduplicates_lists_preserving_order() -> None:
    payload = ProfileUpdate(
        skills=[" Python ", "FastAPI", "python", "", "PostgreSQL"],
        target_regions=["EU", "eu", "NA"],
    )
    assert payload.skills == ["Python", "FastAPI", "PostgreSQL"]
    assert payload.target_regions == ["EU", "NA"]
