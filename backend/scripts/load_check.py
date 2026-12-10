"""Простий навантажувальний прогін публічного розкладу (перевірка NFR-01).

Запуск при піднятому стеку (docker compose up -d):

    python backend/scripts/load_check.py
    python backend/scripts/load_check.py --url http://127.0.0.1:8000/api/v1/public/schedule/group/1/week

Скрипт б'є прямо в API (порт 8000), оминаючи nginx: у nginx діє ліміт
20 запитів/с на IP, який зрізав би навантаження з однієї машини.
Клієнт — потоки Python на тій самій машині, тож результат консервативний.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import time
import urllib.request

DEFAULT_URL = "http://127.0.0.1:8000/api/v1/public/schedule/group/1/week"
SCENARIOS = [(10, 1000), (50, 3000), (100, 3000)]


def hit(url: str) -> tuple[float, int]:
    started = time.perf_counter()
    with urllib.request.urlopen(url, timeout=10) as response:
        response.read()
        status = response.status
    return (time.perf_counter() - started) * 1000, status


def percentile(values: list[float], q: float) -> float:
    return values[max(0, int(len(values) * q) - 1)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default=DEFAULT_URL)
    args = parser.parse_args()

    for _ in range(20):  # прогріти кеш
        hit(args.url)

    for users, total in SCENARIOS:
        started = time.perf_counter()
        with cf.ThreadPoolExecutor(users) as pool:
            results = list(pool.map(lambda _: hit(args.url), range(total)))
        elapsed = time.perf_counter() - started
        latencies = sorted(r[0] for r in results)
        ok = sum(1 for r in results if r[1] == 200)
        print(
            f"users={users} n={total} ok={ok} rps={total / elapsed:.0f} "
            f"p50={percentile(latencies, 0.5):.0f}ms p95={percentile(latencies, 0.95):.0f}ms "
            f"p99={percentile(latencies, 0.99):.0f}ms"
        )


if __name__ == "__main__":
    main()
