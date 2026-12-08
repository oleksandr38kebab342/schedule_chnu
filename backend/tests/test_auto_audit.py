"""Автоматичний аудит довідників і користувачів (services/audit.py)."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.models import AuditLog, Faculty

FACULTY = {"name": "Факультет математики та інформатики", "code": "FMI", "short_name": "ФМІ"}


def _logs(db: Session, entity_type: str) -> list[AuditLog]:
    db.expire_all()
    return list(
        db.scalars(
            select(AuditLog).where(AuditLog.entity_type == entity_type).order_by(AuditLog.id)
        )
    )


def test_faculty_create_update_delete_are_logged_with_author(
    client: TestClient, auth_headers, db: Session
) -> None:
    headers = auth_headers(perm.SUPER_ADMIN)
    created = client.post("/api/v1/faculties", json=FACULTY, headers=headers).json()
    client.patch(f"/api/v1/faculties/{created['id']}", json={"name": "ФМІ (нова назва)"}, headers=headers)
    client.delete(f"/api/v1/faculties/{created['id']}", headers=headers)

    logs = _logs(db, "faculty")
    assert [log.action for log in logs] == ["faculty.create", "faculty.update", "faculty.delete"]
    assert all(log.entity_id == created["id"] for log in logs)
    assert all(log.user_id is not None for log in logs)
    assert logs[0].new_value["code"] == "FMI"
    assert logs[1].old_value == {"name": FACULTY["name"]}
    assert logs[1].new_value == {"name": "ФМІ (нова назва)"}
    assert logs[2].old_value["name"] == "ФМІ (нова назва)"


def test_unchanged_patch_writes_nothing(client: TestClient, auth_headers, db: Session) -> None:
    headers = auth_headers(perm.SUPER_ADMIN)
    created = client.post("/api/v1/faculties", json=FACULTY, headers=headers).json()
    client.patch(f"/api/v1/faculties/{created['id']}", json={"name": FACULTY["name"]}, headers=headers)

    assert [log.action for log in _logs(db, "faculty")] == ["faculty.create"]


def test_user_changes_never_store_password_hash(
    client: TestClient, auth_headers, db: Session
) -> None:
    headers = auth_headers(perm.SUPER_ADMIN)
    created = client.post(
        "/api/v1/users",
        json={
            "email": "new.user@chnu.edu.ua",
            "full_name": "Новий Користувач",
            "password": "Secret12345",
            "is_active": True,
            "assignments": [{"role": "teacher", "scope_type": None, "scope_id": None}],
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    user_id = created.json()["id"]
    client.patch(
        f"/api/v1/users/{user_id}",
        json={"full_name": "Новий Користувач", "password": "Another12345", "is_active": True, "assignments": [{"role": "teacher", "scope_type": None, "scope_id": None}]},
        headers=headers,
    )

    logs = _logs(db, "user")
    created_log = next(log for log in logs if log.action == "user.create" and log.entity_id == user_id)
    assert "password_hash" not in created_log.new_value
    assert created_log.new_value["email"] == "new.user@chnu.edu.ua"
    updates = [log for log in logs if log.action == "user.update" and log.entity_id == user_id]
    assert updates and updates[-1].new_value.get("password") == "змінено"
    for log in logs:
        for value in (log.old_value or {}, log.new_value or {}):
            assert "password_hash" not in value


def test_changes_without_request_user_are_not_logged(db: Session) -> None:
    """Сід і скрипти працюють без користувача запиту — журнал не засмічується."""
    db.info.pop("audit_user_id", None)
    db.add(Faculty(name="Скриптовий факультет", code="SCR"))
    db.commit()

    assert _logs(db, "faculty") == []
