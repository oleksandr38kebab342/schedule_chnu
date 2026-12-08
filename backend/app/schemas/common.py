"""Спільні валідатори схем.

PATCH-схеми приймають поля з «не передано» (None за замовчуванням). Явний null для поля,
яке в БД NOT NULL, раніше доходив до flush і давав 500 — тепер це 422.
"""

from typing import TypeVar

T = TypeVar("T")


def not_null(value: T | None) -> T:
    """Для field_validator: відхиляє явний null у полі, що в БД не може бути порожнім."""
    if value is None:
        raise ValueError("Поле не може бути null")
    return value
