"""Область дії при змінах розкладу: диспетчер факультету редагує лише свої заняття."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.models import (
    Department,
    Faculty,
    Group,
    Role,
    Stream,
    StreamGroup,
    Subgroup,
    User,
    UserRole,
)
from tests.conftest import TEST_PASSWORD, TEST_PASSWORD_HASH

MONDAY_ODD = "2025-09-01"


def _entry_payload(ref, **over):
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


def _create(client: TestClient, headers, payload) -> dict:
    response = client.post("/api/v1/schedule", json=payload, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["saved"] is True, response.text
    return response.json()["entry"]


def _second_faculty(db: Session, ref: dict) -> dict:
    """Факультет F2 з групою 403; факультет F1 — з фікстури `reference`."""
    faculty = Faculty(name="ФІТ", code="FIT")
    db.add(faculty)
    db.flush()
    dept = Department(faculty_id=faculty.id, name="ІС", code="IS")
    db.add(dept)
    db.flush()
    group = Group(department_id=dept.id, name="403")
    db.add(group)
    db.commit()
    return {"faculty": faculty.id, "group": group.id}


def _scoped_headers(client: TestClient, db: Session, role_code: str, faculty_id: int) -> dict:
    """Користувач з роллю role_code, обмеженою факультетом faculty_id."""
    user = User(
        email=f"{role_code}-scoped-{faculty_id}@chnu.edu.ua",
        full_name="Тест scoped",
        password_hash=TEST_PASSWORD_HASH,
        is_active=True,
    )
    db.add(user)
    db.flush()
    role = db.scalar(select(Role).where(Role.code == role_code))
    db.add(UserRole(user_id=user.id, role_id=role.id, scope_type="faculty", scope_id=faculty_id))
    db.commit()
    response = client.post(
        "/api/v1/auth/login", json={"email": user.email, "password": TEST_PASSWORD}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _exception(client: TestClient, headers, entry_id: int, **body):
    return client.post(f"/api/v1/schedule/{entry_id}/exceptions", json=body, headers=headers)


def test_faculty_dispatcher_creates_lesson_for_own_group(
    client: TestClient, db: Session, auth_headers, reference
):
    scoped = _scoped_headers(client, db, perm.DISPATCHER, reference["faculty"])
    r = client.post("/api/v1/schedule", json=_entry_payload(reference), headers=scoped)
    assert r.status_code == 200, r.text
    assert r.json()["saved"] is True


def test_faculty_dispatcher_cannot_create_lesson_for_other_faculty_group(
    client: TestClient, db: Session, auth_headers, reference
):
    other = _second_faculty(db, reference)
    scoped = _scoped_headers(client, db, perm.DISPATCHER, reference["faculty"])
    payload = _entry_payload(reference, group_ids=[other["group"]])
    r = client.post("/api/v1/schedule", json=payload, headers=scoped)
    assert r.status_code == 403, r.text

    # Відхилене створення нічого не зберігає.
    listed = client.get(
        "/api/v1/schedule/entries",
        params={"semester_id": reference["semester"]},
        headers=auth_headers(perm.SUPER_ADMIN),
    ).json()
    assert listed == []


def test_cross_faculty_stream_is_forbidden(client: TestClient, db: Session, reference):
    other = _second_faculty(db, reference)
    stream = Stream(name="Спільний потік")
    db.add(stream)
    db.flush()
    db.add_all(
        [
            StreamGroup(stream_id=stream.id, group_id=reference["group1"]),
            StreamGroup(stream_id=stream.id, group_id=other["group"]),
        ]
    )
    db.commit()
    scoped = _scoped_headers(client, db, perm.DISPATCHER, reference["faculty"])
    payload = _entry_payload(reference, group_ids=[], stream_ids=[stream.id])
    r = client.post("/api/v1/schedule", json=payload, headers=scoped)
    assert r.status_code == 403, r.text


def test_own_stream_is_allowed(client: TestClient, db: Session, reference):
    stream = Stream(name="Потік F1")
    db.add(stream)
    db.flush()
    db.add(StreamGroup(stream_id=stream.id, group_id=reference["group1"]))
    db.commit()
    scoped = _scoped_headers(client, db, perm.DISPATCHER, reference["faculty"])
    payload = _entry_payload(reference, group_ids=[], stream_ids=[stream.id])
    r = client.post("/api/v1/schedule", json=payload, headers=scoped)
    assert r.status_code == 200, r.text
    assert r.json()["saved"] is True


def test_subgroup_of_other_faculty_group_is_forbidden(client: TestClient, db: Session, reference):
    other = _second_faculty(db, reference)
    subgroup = Subgroup(group_id=other["group"], name="1")
    db.add(subgroup)
    db.commit()
    scoped = _scoped_headers(client, db, perm.DISPATCHER, reference["faculty"])
    payload = _entry_payload(reference, group_ids=[], subgroup_ids=[subgroup.id])
    r = client.post("/api/v1/schedule", json=payload, headers=scoped)
    assert r.status_code == 403, r.text


def test_mixed_audience_needs_every_group_in_scope(client: TestClient, db: Session, reference):
    other = _second_faculty(db, reference)
    scoped = _scoped_headers(client, db, perm.DISPATCHER, reference["faculty"])
    payload = _entry_payload(reference, group_ids=[reference["group1"], other["group"]])
    r = client.post("/api/v1/schedule", json=payload, headers=scoped)
    assert r.status_code == 403, r.text


def test_update_moving_lesson_to_other_faculty_is_forbidden(
    client: TestClient, db: Session, auth_headers, reference
):
    other = _second_faculty(db, reference)
    scoped = _scoped_headers(client, db, perm.DISPATCHER, reference["faculty"])
    entry = _create(client, scoped, _entry_payload(reference))

    moved = client.put(
        f"/api/v1/schedule/{entry['id']}",
        json=_entry_payload(reference, group_ids=[other["group"]]),
        headers=scoped,
    )
    assert moved.status_code == 403, moved.text

    # Заняття лишилося в групі F1.
    current = client.get(f"/api/v1/schedule/{entry['id']}", headers=scoped).json()
    assert current["group_ids"] == [reference["group1"]]


def test_faculty_dispatcher_cannot_edit_other_faculty_lesson(
    client: TestClient, db: Session, auth_headers, reference
):
    other = _second_faculty(db, reference)
    entry = _create(
        client, auth_headers(perm.DISPATCHER), _entry_payload(reference, group_ids=[other["group"]])
    )
    scoped = _scoped_headers(client, db, perm.DISPATCHER, reference["faculty"])

    r = client.put(
        f"/api/v1/schedule/{entry['id']}", json=_entry_payload(reference), headers=scoped
    )
    assert r.status_code == 403, r.text


def test_faculty_dispatcher_cannot_delete_other_faculty_lesson(
    client: TestClient, db: Session, auth_headers, reference
):
    other = _second_faculty(db, reference)
    entry = _create(
        client, auth_headers(perm.DISPATCHER), _entry_payload(reference, group_ids=[other["group"]])
    )
    scoped = _scoped_headers(client, db, perm.DISPATCHER, reference["faculty"])

    assert client.delete(f"/api/v1/schedule/{entry['id']}", headers=scoped).status_code == 403
    assert client.get(f"/api/v1/schedule/{entry['id']}", headers=scoped).status_code == 200


def test_faculty_dispatcher_deletes_own_lesson(client: TestClient, db: Session, reference):
    scoped = _scoped_headers(client, db, perm.DISPATCHER, reference["faculty"])
    entry = _create(client, scoped, _entry_payload(reference))
    assert client.delete(f"/api/v1/schedule/{entry['id']}", headers=scoped).status_code == 204


def test_exception_on_other_faculty_lesson_is_forbidden(
    client: TestClient, db: Session, auth_headers, reference
):
    other = _second_faculty(db, reference)
    entry = _create(
        client, auth_headers(perm.DISPATCHER), _entry_payload(reference, group_ids=[other["group"]])
    )
    scoped = _scoped_headers(client, db, perm.DISPATCHER, reference["faculty"])

    cancel = _exception(client, scoped, entry["id"], action="CANCEL", on_date=MONDAY_ODD)
    assert cancel.status_code == 403, cancel.text

    add = _exception(
        client, scoped, entry["id"], action="ADD", on_date="2025-09-08",
        new_pair_time_id=reference["pair2"],
    )
    assert add.status_code == 403, add.text


def test_exception_deletion_on_other_faculty_lesson_is_forbidden(
    client: TestClient, db: Session, auth_headers, reference
):
    other = _second_faculty(db, reference)
    global_headers = auth_headers(perm.DISPATCHER)
    entry = _create(client, global_headers, _entry_payload(reference, group_ids=[other["group"]]))
    exception_id = _exception(
        client, global_headers, entry["id"], action="CANCEL", on_date=MONDAY_ODD
    ).json()["id"]
    scoped = _scoped_headers(client, db, perm.DISPATCHER, reference["faculty"])

    r = client.delete(f"/api/v1/schedule/exceptions/{exception_id}", headers=scoped)
    assert r.status_code == 403, r.text


def test_exception_on_own_lesson_is_allowed(client: TestClient, db: Session, reference):
    scoped = _scoped_headers(client, db, perm.DISPATCHER, reference["faculty"])
    entry = _create(client, scoped, _entry_payload(reference))
    r = _exception(client, scoped, entry["id"], action="CANCEL", on_date=MONDAY_ODD)
    assert r.status_code == 201, r.text


def test_global_dispatcher_is_not_restricted(client: TestClient, db: Session, auth_headers, reference):
    other = _second_faculty(db, reference)
    headers = auth_headers(perm.DISPATCHER)

    entry = _create(client, headers, _entry_payload(reference, group_ids=[other["group"]]))
    moved = client.put(
        f"/api/v1/schedule/{entry['id']}",
        json=_entry_payload(reference, group_ids=[reference["group1"]]),
        headers=headers,
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["saved"] is True

    cancel = _exception(client, headers, entry["id"], action="CANCEL", on_date=MONDAY_ODD)
    assert cancel.status_code == 201, cancel.text
    assert client.delete(f"/api/v1/schedule/exceptions/{cancel.json()['id']}", headers=headers).status_code == 204
    assert client.delete(f"/api/v1/schedule/{entry['id']}", headers=headers).status_code == 204
