"""Запис подій у журнал аудиту (ТЗ, розділ 42).

Два шляхи:
- `record()` — явний запис для подій розкладу (створення пари, override конфлікту,
  точкові зміни, експорт), де потрібні власні назви дій і причина;
- автоматичний аудит довідників і користувачів: подія SQLAlchemy перед flush
  збирає створення, зміни й видалення відстежуваних моделей, а після flush пише
  їх у журнал. Автор — користувач поточного запиту (`AUDIT_USER_KEY` у `db.info`,
  ставиться в `get_current_user`); сід і скрипти без користувача не журналюються.
"""

from __future__ import annotations

import enum
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from app.models import (
    AcademicYear,
    AuditLog,
    Building,
    CalendarException,
    Department,
    Faculty,
    Group,
    LessonType,
    PairTime,
    Room,
    Semester,
    Stream,
    Subgroup,
    Subject,
    Teacher,
    User,
    UserRole,
)

AUDIT_USER_KEY = "audit_user_id"
_PENDING_KEY = "_audit_pending"

# Моделі, зміни яких журналюються автоматично. Розклад (ScheduleEntry, винятки)
# пишеться явно через record(), тому тут його немає.
TRACKED: dict[type, str] = {
    Faculty: "faculty",
    Department: "department",
    Teacher: "teacher",
    Group: "group",
    Subgroup: "subgroup",
    Stream: "stream",
    Subject: "subject",
    LessonType: "lesson_type",
    Building: "building",
    Room: "room",
    PairTime: "pair_time",
    AcademicYear: "academic_year",
    Semester: "semester",
    CalendarException: "calendar_exception",
    User: "user",
    UserRole: "user_role",
}

# Ніколи не потрапляють у журнал: секрети й службові поля.
_HIDDEN = {"password_hash", "token_version", "created_at", "updated_at", "normalized"}


def record(
    db: Session,
    *,
    user_id: int | None,
    action: str,
    entity_type: str,
    entity_id: int | None = None,
    old_value: Any | None = None,
    new_value: Any | None = None,
    reason: str | None = None,
) -> AuditLog:
    """Додає запис у сесію (без commit — його робить виклична сторона)."""
    log = AuditLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        old_value=old_value,
        new_value=new_value,
        reason=reason,
    )
    db.add(log)
    return log


def _plain(value: Any) -> Any:
    """Значення колонки → JSON-сумісне."""
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


def _columns(obj: Any) -> list[str]:
    return [
        attr.key
        for attr in inspect(obj).mapper.column_attrs
        if attr.key not in _HIDDEN
    ]


def _snapshot(obj: Any) -> dict[str, Any]:
    return {key: _plain(getattr(obj, key)) for key in _columns(obj)}


def _diff(obj: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    state = inspect(obj)
    old: dict[str, Any] = {}
    new: dict[str, Any] = {}
    for key in _columns(obj):
        history = state.attrs[key].history
        if not history.has_changes():
            continue
        old[key] = _plain(history.deleted[0]) if history.deleted else None
        new[key] = _plain(history.added[0]) if history.added else None
    # Сам хеш не пишемо, але факт зміни пароля в журналі потрібен.
    if "password_hash" in state.attrs and state.attrs["password_hash"].history.has_changes():
        new["password"] = "змінено"
    return old, new


@event.listens_for(Session, "before_flush")
def _collect(session: Session, _flush_context, _instances) -> None:
    user_id = session.info.get(AUDIT_USER_KEY)
    if user_id is None:
        return
    pending = session.info.setdefault(_PENDING_KEY, [])
    for obj in session.new:
        if type(obj) in TRACKED:
            pending.append(("create", obj, None, None))
    for obj in session.dirty:
        if type(obj) in TRACKED and session.is_modified(obj, include_collections=False):
            old, new = _diff(obj)
            if new:
                pending.append(("update", obj, old, new))
    for obj in session.deleted:
        if type(obj) in TRACKED:
            pending.append(("delete", obj, _snapshot(obj), None))


@event.listens_for(Session, "after_flush_postexec")
def _write(session: Session, _flush_context) -> None:
    pending = session.info.pop(_PENDING_KEY, None)
    if not pending:
        return
    user_id = session.info.get(AUDIT_USER_KEY)
    for kind, obj, old, new in pending:
        entity = TRACKED[type(obj)]
        if kind == "create":
            new = _snapshot(obj)
        # Записи додаються в сесію й потрапляють у БД наступним flush у тому ж commit.
        session.add(
            AuditLog(
                user_id=user_id,
                action=f"{entity}.{kind}",
                entity_type=entity,
                entity_id=getattr(obj, "id", None),
                old_value=old,
                new_value=new,
            )
        )
