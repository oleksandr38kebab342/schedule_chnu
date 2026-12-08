"""Публічний кеш: попадання без БД, інвалідація версією, ключі, заголовки, Redis недоступний."""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from app.api.routes import public
from app.core import permissions as perm
from app.core.config import settings
from app.main import InvalidateScheduleCacheMiddleware
from app.models import ExceptionAction, Parity, ScheduleEntry, ScheduleGroup, ScheduleRoom
from app.services import cache
from tests.test_cache import FakeRedis, clock, fake_redis, failing_connect  # noqa: F401

MONDAY_ODD = date(2025, 9, 1)
TUESDAY_ODD = date(2025, 9, 2)
DAY_PATH = "/api/v1/public/schedule/group/{group}/day"
CACHE_CONTROL = "public, max-age=15"


@pytest.fixture
def lesson(db: Session, reference) -> ScheduleEntry:
    entry = ScheduleEntry(
        semester_id=reference["semester"],
        subject_id=reference["subject"],
        lesson_type_id=reference["lesson_type"],
        pair_time_id=reference["pair1"],
        day_of_week=1,
        week_parity=Parity.BOTH,
    )
    entry.groups = [ScheduleGroup(group_id=reference["group1"])]
    entry.rooms = [ScheduleRoom(room_id=reference["room"])]
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


@pytest.fixture
def sql_counter(db: Session) -> Iterator[dict[str, int]]:
    """Рахує SQL-запити до БД: попадання в кеш не має їх робити."""
    counter = {"n": 0}

    def before_cursor_execute(*_args, **_kwargs) -> None:
        counter["n"] += 1

    engine = db.get_bind()
    event.listen(engine, "before_cursor_execute", before_cursor_execute)
    try:
        yield counter
    finally:
        event.remove(engine, "before_cursor_execute", before_cursor_execute)


@pytest.fixture
def cached_redis(fake_redis: FakeRedis) -> FakeRedis:
    """Redis доступний (фейковий), версія ініціалізована."""
    assert cache.current_version() is not None
    return fake_redis


def _public_keys(fake: FakeRedis, path_fragment: str) -> list[str]:
    return [k for k in fake.store if k.startswith("public:v") and path_fragment in k]


# ---------- попадання в кеш ----------


def test_hit_is_served_without_db_even_after_data_is_gone(
    client: TestClient, reference, lesson, db: Session, cached_redis, sql_counter
) -> None:
    url = DAY_PATH.format(group=reference["group1"])
    first = client.get(url, params={"date": MONDAY_ODD.isoformat()})
    assert first.status_code == 200
    assert sql_counter["n"] > 0, "перший запит мав ходити в БД"

    db.query(ScheduleEntry).delete()
    db.commit()

    sql_counter["n"] = 0
    second = client.get(url, params={"date": MONDAY_ODD.isoformat()})
    assert second.status_code == 200
    assert second.json() == first.json()
    assert len(second.json()["lessons"]) == 1
    assert sql_counter["n"] == 0


@pytest.mark.parametrize(
    "url",
    [
        "/api/v1/public/groups",
        "/api/v1/public/groups/{group1}/subgroups",
        "/api/v1/public/teachers",
        "/api/v1/public/rooms",
        "/api/v1/public/lesson-types",
        "/api/v1/public/times",
        "/api/v1/public/calendar",
        "/api/v1/public/schedule/group/{group1}/day",
        "/api/v1/public/schedule/group/{group1}/week",
        "/api/v1/public/schedule/teacher/{teacher}/day",
        "/api/v1/public/schedule/teacher/{teacher}/week",
        "/api/v1/public/schedule/room/{room}/day",
        "/api/v1/public/schedule/room/{room}/week",
    ],
)
def test_every_public_get_is_cached_with_headers(
    client: TestClient, reference, lesson, cached_redis, sql_counter, url: str
) -> None:
    target = url.format(
        group1=reference["group1"], teacher=reference["teacher"], room=reference["room"]
    )
    params = {"date": MONDAY_ODD.isoformat()}
    first = client.get(target, params=params)
    assert first.status_code == 200, first.text
    assert first.headers["cache-control"] == CACHE_CONTROL
    assert _public_keys(cached_redis, target.split("?")[0]), "відповідь не закешована"

    sql_counter["n"] = 0
    second = client.get(target, params=params)
    assert second.status_code == 200
    assert second.json() == first.json()
    assert second.headers["cache-control"] == CACHE_CONTROL
    assert sql_counter["n"] == 0


# ---------- інвалідація ----------


def test_successful_mutation_invalidates_public_views(
    client: TestClient, reference, lesson, cached_redis, auth_headers
) -> None:
    url = DAY_PATH.format(group=reference["group1"])
    params = {"date": MONDAY_ODD.isoformat()}
    before = client.get(url, params=params).json()

    version_before = cache.current_version()
    response = client.post(
        f"/api/v1/schedule/{lesson.id}/exceptions",
        json={"action": ExceptionAction.CANCEL.value, "on_date": MONDAY_ODD.isoformat()},
        headers=auth_headers(perm.DISPATCHER),
    )
    assert response.status_code == 201, response.text
    assert cache.current_version() == version_before + 1

    after = client.get(url, params=params).json()
    assert after != before, "після зміни відповідь має перерахуватися, а не браться зі старого кешу"


def test_failed_mutation_does_not_bump_version(
    client: TestClient, reference, cached_redis, auth_headers
) -> None:
    version_before = cache.current_version()
    response = client.post(
        "/api/v1/schedule/999999/exceptions",
        json={"action": ExceptionAction.CANCEL.value, "on_date": MONDAY_ODD.isoformat()},
        headers=auth_headers(perm.DISPATCHER),
    )
    assert response.status_code == 404
    assert cache.current_version() == version_before


# ---------- ключі ----------


def test_key_includes_sorted_query_params(
    client: TestClient, reference, lesson, cached_redis
) -> None:
    url = DAY_PATH.format(group=reference["group1"])
    client.get(url, params=[("date", MONDAY_ODD.isoformat()), ("semester_id", "1")])
    client.get(url, params=[("semester_id", "1"), ("date", MONDAY_ODD.isoformat())])
    keys = _public_keys(cached_redis, f"/group/{reference['group1']}/day?")
    assert len(keys) == 1, keys  # порядок параметрів не розділяє кеш
    assert keys[0].endswith(f"?date={MONDAY_ODD.isoformat()}&semester_id=1")

    client.get(url, params={"date": TUESDAY_ODD.isoformat()})
    assert len(_public_keys(cached_redis, f"/group/{reference['group1']}/day?")) == 2


def test_no_date_key_contains_today(
    monkeypatch: pytest.MonkeyPatch, client: TestClient, reference, lesson, cached_redis
) -> None:
    url = DAY_PATH.format(group=reference["group1"])
    monkeypatch.setattr(public, "_today", lambda: MONDAY_ODD)
    monday = client.get(url).json()
    assert len(monday["lessons"]) == 1

    # Наступна доба: без date відповідь має бути вже для нового "сьогодні".
    monkeypatch.setattr(public, "_today", lambda: TUESDAY_ODD)
    tuesday = client.get(url).json()
    assert tuesday["lessons"] == []

    keys = _public_keys(cached_redis, f"/group/{reference['group1']}/day?")
    assert any(f"_today={MONDAY_ODD.isoformat()}" in k for k in keys)
    assert any(f"_today={TUESDAY_ODD.isoformat()}" in k for k in keys)


def test_reference_lists_do_not_depend_on_today(
    monkeypatch: pytest.MonkeyPatch, client: TestClient, reference, cached_redis
) -> None:
    client.get("/api/v1/public/groups")
    keys = _public_keys(cached_redis, "/api/v1/public/groups?")
    assert keys and all("_today=" not in k for k in keys)


# ---------- помилки й вимкнений доступ ----------


def test_404_is_not_cached(client: TestClient, cached_redis) -> None:
    response = client.get(DAY_PATH.format(group=999999), params={"date": MONDAY_ODD.isoformat()})
    assert response.status_code == 404
    assert _public_keys(cached_redis, "/999999/") == []


def test_public_disabled_returns_403_even_when_cached(
    monkeypatch: pytest.MonkeyPatch, client: TestClient, reference, lesson, cached_redis
) -> None:
    url = DAY_PATH.format(group=reference["group1"])
    assert client.get(url, params={"date": MONDAY_ODD.isoformat()}).status_code == 200
    assert _public_keys(cached_redis, "/day?")

    monkeypatch.setattr(settings, "public_schedule_enabled", False)
    response = client.get(url, params={"date": MONDAY_ODD.isoformat()})
    assert response.status_code == 403


# ---------- Redis недоступний ----------


def test_redis_down_endpoints_still_work_and_backoff_limits_connects(
    client: TestClient,
    reference,
    lesson,
    failing_connect: list[int],
    clock,
) -> None:
    url = DAY_PATH.format(group=reference["group1"])
    for _ in range(5):
        response = client.get(url, params={"date": MONDAY_ODD.isoformat()})
        assert response.status_code == 200
        assert len(response.json()["lessons"]) == 1
        assert response.headers["cache-control"] == CACHE_CONTROL
        assert client.get("/api/v1/public/groups").status_code == 200
    assert len(failing_connect) == 1, "під час backoff не слід перепідключатися при кожному запиті"

    clock.advance(settings.redis_retry_backoff_seconds + 1)
    assert client.get("/api/v1/public/groups").status_code == 200
    assert len(failing_connect) == 2


# ---------- middleware інвалідації ----------


def _mini_app() -> Starlette:
    async def handler(request):
        return PlainTextResponse("ok", status_code=int(request.query_params.get("status", "200")))

    paths = [
        "/api/v1/schedule",
        "/api/v1/schedule/1",
        "/api/v1/auth/login",
        "/api/v1/authority",
        "/api/v1/export",
        "/api/v1/public/groups",
    ]
    routes = [Route(p, handler, methods=["GET", "POST", "PUT", "PATCH", "DELETE"]) for p in paths]
    return Starlette(routes=routes)


@pytest.fixture
def bump_calls(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    calls: list[int] = []

    def bump() -> int:
        calls.append(1)
        return len(calls)

    monkeypatch.setattr(cache, "bump_version", bump)
    return calls


@pytest.mark.parametrize(
    ("method", "path", "status", "expect_bump"),
    [
        ("POST", "/api/v1/schedule", "201", True),
        ("PUT", "/api/v1/schedule/1", "200", True),
        ("DELETE", "/api/v1/schedule/1", "200", True),
        ("PATCH", "/api/v1/schedule/1", "200", True),
        ("POST", "/api/v1/schedule", "400", False),
        ("POST", "/api/v1/schedule", "404", False),
        ("POST", "/api/v1/auth/login", "200", False),
        ("POST", "/api/v1/export", "200", False),
        ("POST", "/api/v1/authority", "200", True),
        ("GET", "/api/v1/public/groups", "200", False),
    ],
)
def test_middleware_bumps_only_for_successful_mutations(
    bump_calls: list[int], method: str, path: str, status: str, expect_bump: bool
) -> None:
    client = TestClient(InvalidateScheduleCacheMiddleware(_mini_app()))
    response = client.request(method, path, params={"status": status})
    assert response.status_code == int(status)
    assert bool(bump_calls) is expect_bump


def test_real_app_registers_middleware() -> None:
    from app.main import app

    assert any(m.cls is InvalidateScheduleCacheMiddleware for m in app.user_middleware)
