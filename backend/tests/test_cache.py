"""Юніт-тести кешу: backoff, версія публічного кешу, захист від stampede.

Redis у тестах немає: клієнта замінює FakeRedis (словник із TTL і NX).
"""

import time
from collections.abc import Callable, Iterator

import pytest
import redis

from app.core.config import settings
from app.services import cache


class FakeRedis:
    """Мінімальний in-memory двійник redis.Redis(decode_responses=True)."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.store: dict[str, str] = {}
        self.expiry: dict[str, float] = {}
        self.fail_with: Exception | None = None
        self._clock = clock

    def _check(self, key: str | None = None) -> None:
        if self.fail_with is not None:
            raise self.fail_with
        if key is not None and key in self.expiry and self.expiry[key] <= self._clock():
            self.store.pop(key, None)
            self.expiry.pop(key, None)

    def ping(self) -> bool:
        self._check()
        return True

    def get(self, key: str) -> str | None:
        self._check(key)
        return self.store.get(key)

    def set(
        self,
        key: str,
        value: object,
        ex: int | None = None,
        px: int | None = None,
        nx: bool = False,
    ) -> bool | None:
        self._check(key)
        if nx and key in self.store:
            return None
        self.store[key] = str(value)
        if ex is not None:
            self.expiry[key] = self._clock() + ex
        elif px is not None:
            self.expiry[key] = self._clock() + px / 1000
        else:
            self.expiry.pop(key, None)
        return True

    def delete(self, *keys: str) -> int:
        self._check()
        removed = 0
        for key in keys:
            if self.store.pop(key, None) is not None:
                removed += 1
            self.expiry.pop(key, None)
        return removed

    def incr(self, key: str) -> int:
        self._check(key)
        value = int(self.store.get(key, "0")) + 1
        self.store[key] = str(value)
        return value


class FakeClock:
    """Годинник, що рухається лише через sleep() або advance(); для backoff і polling."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.on_sleep: Callable[[], None] | None = None

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds

    def sleep(self, seconds: float) -> None:
        self.now += seconds
        if self.on_sleep is not None:
            self.on_sleep()


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> FakeClock:
    fake_clock = FakeClock()
    monkeypatch.setattr(cache, "_clock", fake_clock)
    monkeypatch.setattr(cache, "_sleep", fake_clock.sleep)
    return fake_clock


@pytest.fixture
def fake_redis(monkeypatch: pytest.MonkeyPatch, clock: FakeClock) -> Iterator[FakeRedis]:
    """Вмикає кеш і підставляє FakeRedis як клієнта; стан модуля відновлюється після тесту."""
    fake = FakeRedis(clock=clock)
    monkeypatch.setattr(settings, "cache_enabled", True)
    monkeypatch.setattr(cache, "_client", None)
    monkeypatch.setattr(cache, "_failed_until", 0.0)
    monkeypatch.setattr(cache, "_create_client", lambda: fake)
    yield fake


@pytest.fixture
def failing_connect(monkeypatch: pytest.MonkeyPatch, fake_redis: FakeRedis) -> list[int]:
    """Redis недоступний: кожна спроба підключення падає. Повертає лічильник спроб."""
    attempts: list[int] = []

    def connect() -> redis.Redis:
        attempts.append(1)
        raise redis.ConnectionError("Connection refused")

    monkeypatch.setattr(cache, "_create_client", connect)
    return attempts


# ---------- клієнт і backoff ----------


def test_disabled_cache_never_connects(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []
    monkeypatch.setattr(settings, "cache_enabled", False)
    monkeypatch.setattr(cache, "_create_client", lambda: calls.append(1))

    assert cache.get_client() is None
    assert cache.current_version() is None
    assert cache.bump_version() is None
    assert calls == []


def test_get_cached_set_cached_and_invalidate_still_work(fake_redis: FakeRedis) -> None:
    cache.set_cached("group", "7:1", [{"id": 1}], ttl=60)
    assert cache.get_cached("group", "7:1") == [{"id": 1}]

    cache.invalidate([("group", "7:1")])
    assert cache.get_cached("group", "7:1") is None


def test_connect_failure_backs_off_then_retries(
    fake_redis: FakeRedis, failing_connect: list[int], clock: FakeClock
) -> None:
    for _ in range(5):
        assert cache.get_client() is None
    assert len(failing_connect) == 1, "протягом backoff не було б іти на Redis повторно"

    clock.advance(settings.redis_retry_backoff_seconds + 1)
    assert cache.get_client() is None
    assert len(failing_connect) == 2


def test_recovers_after_backoff_when_redis_returns(
    monkeypatch: pytest.MonkeyPatch, fake_redis: FakeRedis, clock: FakeClock
) -> None:
    state = {"up": False}

    def connect() -> FakeRedis:
        if not state["up"]:
            raise redis.ConnectionError("down")
        return fake_redis

    monkeypatch.setattr(cache, "_create_client", connect)
    assert cache.get_client() is None

    state["up"] = True
    assert cache.get_client() is None  # ще в backoff
    clock.advance(settings.redis_retry_backoff_seconds + 1)
    assert cache.get_client() is fake_redis


def test_redis_error_during_get_marks_client_failed(
    monkeypatch: pytest.MonkeyPatch, fake_redis: FakeRedis
) -> None:
    connects: list[int] = []
    monkeypatch.setattr(cache, "_create_client", lambda: connects.append(1) or fake_redis)

    assert cache.get_cached("group", "1:1") is None  # підключилися, GET порожній
    fake_redis.fail_with = redis.ConnectionError("lost")
    assert cache.get_cached("group", "1:1") is None  # помилка під час GET вмикає backoff
    fake_redis.fail_with = None

    assert cache.get_client() is None
    assert cache.get_client() is None
    assert len(connects) == 1, "у backoff не можна знову підключатися"


def test_redis_error_on_set_and_delete_is_swallowed(fake_redis: FakeRedis) -> None:
    fake_redis.fail_with = redis.TimeoutError("slow")
    cache.set_cached("group", "1:1", [])
    cache.invalidate([("group", 1)])
    assert cache.get_client() is None  # після помилки клієнт відпущено


# ---------- версія публічного кешу ----------


def test_bump_version_makes_version_increase(fake_redis: FakeRedis) -> None:
    before = cache.current_version()
    assert isinstance(before, int)

    assert cache.bump_version() == before + 1
    assert cache.current_version() == before + 1


def test_version_bump_returns_none_when_redis_down(failing_connect: list[int]) -> None:
    assert cache.current_version() is None
    assert cache.bump_version() is None


def test_public_key_sorts_query_params() -> None:
    key = cache.public_key(3, "/api/v1/public/groups", [("search", "КН"), ("faculty_id", "2")])
    assert key == "public:v3:/api/v1/public/groups?faculty_id=2&search=%D0%9A%D0%9D"


# ---------- захист від stampede ----------


def test_get_or_compute_computes_once_and_stores_with_ttl(fake_redis: FakeRedis) -> None:
    calls: list[int] = []

    def produce() -> str:
        calls.append(1)
        return '{"v":1}'

    assert cache.get_or_compute("public:v1:/x?", 60, produce) == '{"v":1}'
    assert cache.get_or_compute("public:v1:/x?", 60, produce) == '{"v":1}'
    assert len(calls) == 1
    assert fake_redis.expiry["public:v1:/x?"] > 0
    assert "lock:public:v1:/x?" not in fake_redis.store, "lock має бути знятий"


def test_get_or_compute_does_not_cache_errors_and_releases_lock(fake_redis: FakeRedis) -> None:
    def produce() -> str:
        raise ValueError("not found")

    with pytest.raises(ValueError):
        cache.get_or_compute("public:v1:/y?", 60, produce)
    assert "public:v1:/y?" not in fake_redis.store
    assert "lock:public:v1:/y?" not in fake_redis.store


def test_get_or_compute_waits_for_lock_holder(fake_redis: FakeRedis, clock: FakeClock) -> None:
    key = "public:v1:/z?"
    fake_redis.store[f"lock:{key}"] = "1"  # інший процес уже рахує
    clock.on_sleep = lambda: fake_redis.store.__setitem__(key, '{"from":"holder"}')

    def produce() -> str:
        raise AssertionError("не мало рахуватися, бо значення з'явилося")

    assert cache.get_or_compute(key, 60, produce) == '{"from":"holder"}'


def test_get_or_compute_falls_back_when_holder_is_silent(
    fake_redis: FakeRedis, clock: FakeClock
) -> None:
    key = "public:v1:/silent?"
    fake_redis.store[f"lock:{key}"] = "1"
    calls: list[int] = []

    def produce() -> str:
        calls.append(1)
        return '{"computed":true}'

    start = clock.now
    assert cache.get_or_compute(key, 60, produce) == '{"computed":true}'
    assert len(calls) == 1
    assert clock.now - start >= cache.LOCK_WAIT_SECONDS
    # Чужий lock не чіпаємо: його власник сам зніме або він спливе за TTL.
    assert f"lock:{key}" in fake_redis.store


def test_get_or_compute_without_redis_just_produces(failing_connect: list[int]) -> None:
    assert cache.get_or_compute("public:v1:/n?", 60, lambda: "{}") == "{}"
