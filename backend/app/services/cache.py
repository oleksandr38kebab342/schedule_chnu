"""Кешування розкладів у Redis (ТЗ, MVP-5).

Два простори ключів:
- schedule:{scope}:{id} — адмінський кеш (get_cached / set_cached / invalidate);
- public:v{version}:{path}?{query} — публічний кеш. Версія лежить у ключі
  schedule:version. Після будь-якої успішної зміни даних версію збільшують
  (bump_version), і всі старі публічні ключі стають недосяжними, а згодом
  самі зникають за TTL. Так не треба знати, які саме розклади зачепила правка.

Кеш не обовʼязковий для роботи API: якщо Redis недоступний, усі операції тихо
стають no-op, а дані беруться з БД. Після збою підключення на
`redis_retry_backoff_seconds` секунд взагалі не намагаємося звертатися до Redis,
щоб кожен запит не платив за таймаут.
"""

import json
import logging
import threading
import time
from collections.abc import Callable, Iterable
from urllib.parse import urlencode

import redis

from app.core.config import settings

logger = logging.getLogger(__name__)

VERSION_KEY = "schedule:version"
# Захист від stampede: лише один запит рахує значення, решта коротко чекають.
LOCK_TTL_MS = 5000
LOCK_WAIT_SECONDS = 0.25  # довше чекати не варто: потік пулу зайнятий
LOCK_POLL_SECONDS = 0.05

# FastAPI-ендпоінти із синхронними обробниками виконуються в пулі потоків,
# тому стан клієнта захищаємо блокуванням.
_lock = threading.Lock()
_client: redis.Redis | None = None
_failed_until: float = 0.0

# Годинник і сон винесені окремо, щоб тести могли їх підмінити.
_clock = time.monotonic
_sleep = time.sleep


def _create_client() -> redis.Redis:
    client = redis.Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=settings.redis_connect_timeout,
        socket_timeout=settings.redis_socket_timeout,
        health_check_interval=settings.redis_health_check_interval,
    )
    client.ping()
    return client


def _mark_failed(error: Exception) -> None:
    """Відпускає клієнта й вмикає backoff: до його завершення Redis не чіпаємо."""
    global _client, _failed_until
    with _lock:
        _client = None
        _failed_until = _clock() + settings.redis_retry_backoff_seconds
    logger.warning(
        "Redis недоступний, кеш пропущено на %s с: %s",
        settings.redis_retry_backoff_seconds,
        error,
    )


def get_client() -> redis.Redis | None:
    global _client, _failed_until
    if not settings.cache_enabled:
        return None
    with _lock:
        if _client is not None:
            return _client
        if _clock() < _failed_until:
            return None
        try:
            _client = _create_client()
        except (redis.RedisError, OSError) as error:
            _client = None
            _failed_until = _clock() + settings.redis_retry_backoff_seconds
            logger.warning(
                "Redis недоступний, наступна спроба через %s с: %s",
                settings.redis_retry_backoff_seconds,
                error,
            )
        return _client


def _key(scope: str, scope_id: int | str) -> str:
    return f"schedule:{scope}:{scope_id}"


def get_cached(scope: str, scope_id: int | str) -> list | dict | None:
    client = get_client()
    if client is None:
        return None
    try:
        raw = client.get(_key(scope, scope_id))
    except redis.RedisError as error:
        _mark_failed(error)
        return None
    return json.loads(raw) if raw else None


def set_cached(scope: str, scope_id: int | str, value: list | dict, ttl: int = 3600) -> None:
    client = get_client()
    if client is None:
        return
    try:
        client.set(_key(scope, scope_id), json.dumps(value, default=str), ex=ttl)
    except redis.RedisError as error:
        _mark_failed(error)


def invalidate(pairs: Iterable[tuple[str, int | str]]) -> None:
    """Скидає перелічені ключі (scope, id) після будь-якої зміни заняття."""
    client = get_client()
    if client is None:
        return
    keys = [_key(scope, scope_id) for scope, scope_id in pairs]
    if keys:
        try:
            client.delete(*keys)
        except redis.RedisError as error:
            _mark_failed(error)


# ---------- версія публічного кешу ----------


def _seed() -> int:
    """Початкова версія — поточний час у мілісекундах.

    Якщо ключ версії втратиться (наприклад, витіснить пам'ять Redis), новий
    відлік не повторить номери старих, ще живих ключів.
    """
    return int(time.time() * 1000)


def current_version() -> int | None:
    """Поточна версія публічного кешу або None, якщо Redis недоступний."""
    client = get_client()
    if client is None:
        return None
    try:
        raw = client.get(VERSION_KEY)
        if raw is None:
            client.set(VERSION_KEY, _seed(), nx=True)
            raw = client.get(VERSION_KEY)
    except redis.RedisError as error:
        _mark_failed(error)
        return None
    return int(raw) if raw is not None else None


def bump_version() -> int | None:
    """Викликається після кожної успішної зміни даних: старі публічні ключі стають недосяжними."""
    client = get_client()
    if client is None:
        return None
    try:
        client.set(VERSION_KEY, _seed(), nx=True)
        return int(client.incr(VERSION_KEY))
    except redis.RedisError as error:
        _mark_failed(error)
        return None


def public_key(version: int, path: str, params: Iterable[tuple[str, str]]) -> str:
    """Ключ публічної відповіді: версія, шлях і відсортовані query-параметри."""
    return f"public:v{version}:{path}?{urlencode(sorted(params))}"


# ---------- захист від stampede ----------


def get_or_compute(key: str, ttl: int, produce: Callable[[], str]) -> str:
    """Повертає значення з кешу або рахує його `produce` з одноразовим lock-ом.

    Після bump_version тисячі запитів одночасно промахуються по одному ключу.
    Той, хто взяв `SET lock NX PX`, рахує значення й записує його в кеш; інші
    коротко чекають на появу значення і лише потім рахують самі. Якщо Redis
    недоступний, `produce` викликається напряму.

    Виняток із `produce` (наприклад, 404) пробрасується далі й не кешується.
    """
    client = get_client()
    if client is None:
        return produce()

    lock_key = f"lock:{key}"
    try:
        raw = client.get(key)
        if raw:
            return raw
        is_owner = bool(client.set(lock_key, "1", nx=True, px=LOCK_TTL_MS))
    except redis.RedisError as error:
        _mark_failed(error)
        return produce()

    if is_owner:
        try:
            value = produce()
            _store(client, key, value, ttl)
            return value
        finally:
            _release(client, lock_key)

    deadline = _clock() + LOCK_WAIT_SECONDS
    while _clock() < deadline:
        _sleep(LOCK_POLL_SECONDS)
        try:
            raw = client.get(key)
        except redis.RedisError as error:
            _mark_failed(error)
            break
        if raw:
            return raw
    # Власник lock-а не встиг (або впав) — рахуємо самі, без запису в кеш.
    return produce()


def _store(client: redis.Redis, key: str, value: str, ttl: int) -> None:
    try:
        client.set(key, value, ex=ttl)
    except redis.RedisError as error:
        _mark_failed(error)


def _release(client: redis.Redis, lock_key: str) -> None:
    try:
        client.delete(lock_key)
    except redis.RedisError as error:
        _mark_failed(error)
