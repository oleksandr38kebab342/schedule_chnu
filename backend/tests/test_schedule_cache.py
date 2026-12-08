"""Адмінський кеш розкладу групи: інвалідація за семестр-кваліфікованим ключем і scope middleware."""

import pytest
from fastapi.testclient import TestClient

from app.core import permissions as perm
from app.main import _invalidates_public_cache
from tests.test_cache import FakeRedis, clock, fake_redis, failing_connect  # noqa: F401


def _payload(ref, **over):
    payload = {
        "semester_id": ref["semester"],
        "subject_id": ref["subject"],
        "lesson_type_id": ref["lesson_type"],
        "pair_time_id": ref["pair1"],
        "day_of_week": 1,
        "week_parity": "BOTH",
        "teacher_ids": [ref["teacher"]],
        "room_ids": [ref["room"]],
        "group_ids": [ref["group1"]],
    }
    payload.update(over)
    return payload


def _group_url(ref) -> str:
    return f"/api/v1/schedule/group/{ref['group1']}"


def _cache_key(ref) -> str:
    return f"schedule:group:{ref['group1']}:{ref['semester']}"


def test_create_invalidates_cached_group_schedule(
    client: TestClient, auth_headers, reference, fake_redis: FakeRedis
) -> None:
    headers = auth_headers(perm.DISPATCHER)
    params = {"semester_id": reference["semester"]}
    assert client.post("/api/v1/schedule", json=_payload(reference), headers=headers).status_code == 200

    first = client.get(_group_url(reference), params=params, headers=headers).json()
    assert len(first) == 1
    assert _cache_key(reference) in fake_redis.store, "відповідь мала б закешуватися"

    second_pair = _payload(reference, pair_time_id=reference["pair2"])
    assert client.post("/api/v1/schedule", json=second_pair, headers=headers).json()["saved"] is True
    assert _cache_key(reference) not in fake_redis.store, "створення заняття має скинути кеш групи"

    after = client.get(_group_url(reference), params=params, headers=headers).json()
    assert len(after) == 2, "без інвалідації тут була б стара відповідь із кешу"


def test_update_invalidates_cached_group_schedule(
    client: TestClient, auth_headers, reference, fake_redis: FakeRedis
) -> None:
    headers = auth_headers(perm.DISPATCHER)
    params = {"semester_id": reference["semester"]}
    entry_id = client.post("/api/v1/schedule", json=_payload(reference), headers=headers).json()["entry"]["id"]
    client.get(_group_url(reference), params=params, headers=headers)
    assert _cache_key(reference) in fake_redis.store

    moved = _payload(reference, pair_time_id=reference["pair2"])
    assert client.put(f"/api/v1/schedule/{entry_id}", json=moved, headers=headers).json()["saved"] is True

    after = client.get(_group_url(reference), params=params, headers=headers).json()
    assert [e["pair_time_id"] for e in after] == [reference["pair2"]]


def test_delete_invalidates_cached_group_schedule(
    client: TestClient, auth_headers, reference, fake_redis: FakeRedis
) -> None:
    headers = auth_headers(perm.DISPATCHER)
    params = {"semester_id": reference["semester"]}
    entry_id = client.post("/api/v1/schedule", json=_payload(reference), headers=headers).json()["entry"]["id"]
    client.get(_group_url(reference), params=params, headers=headers)
    assert _cache_key(reference) in fake_redis.store

    assert client.delete(f"/api/v1/schedule/{entry_id}", headers=headers).status_code == 204
    assert client.get(_group_url(reference), params=params, headers=headers).json() == []


@pytest.mark.parametrize(
    ("method", "path", "expected"),
    [
        ("POST", "/api/v1/schedule", True),
        ("POST", "/api/v1/teachers", True),
        ("POST", "/api/v1/authority", True),
        ("POST", "/api/v1/auth/login", False),
        ("POST", "/api/v1/export", False),
        ("POST", "/api/v1/export/xlsx", False),
        ("POST", "/api/v1/users", False),
        ("PATCH", "/api/v1/users/5", False),
        ("DELETE", "/api/v1/users/5", False),
    ],
)
def test_only_schedule_affecting_mutations_bump_public_cache(
    method: str, path: str, expected: bool
) -> None:
    assert _invalidates_public_cache({"type": "http", "method": method, "path": path}) is expected
