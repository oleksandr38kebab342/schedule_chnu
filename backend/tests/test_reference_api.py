import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.models import (
    AcademicYear,
    Parity,
    ScheduleEntry,
    ScheduleGroup,
    ScheduleRoom,
    ScheduleStream,
    ScheduleSubgroup,
    Stream,
    Subgroup,
    natural_key,
    normalize_room_code,
)


def test_natural_key_sorts_groups_numerically():
    names = ["КН-10", "КН-1", "КН-2"]
    assert sorted(names, key=natural_key) == ["КН-1", "КН-2", "КН-10"]


def test_normalize_room_code_collapses_separators():
    assert normalize_room_code("А.203А") == normalize_room_code("А203А")
    assert normalize_room_code("А.203А") == normalize_room_code("А-203А")
    # Різні кімнати лишаються різними.
    assert normalize_room_code("А.203А") != normalize_room_code("А.203Б")


def test_groups_listed_in_natural_order(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.SUPER_ADMIN)
    for name in ("КН-10", "КН-2", "КН-1"):
        r = client.post(
            "/api/v1/groups",
            json={"department_id": reference["department"], "name": name},
            headers=headers,
        )
        assert r.status_code == 201, r.text
    listed = [g["name"] for g in client.get("/api/v1/groups", headers=headers).json()]
    # 121, 122 з фікстури + нові; перевіряємо саме природний порядок КН-*.
    kn = [n for n in listed if n.startswith("КН")]
    assert kn == ["КН-1", "КН-2", "КН-10"]


def test_room_search_by_alias(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.SUPER_ADMIN)
    r = client.post(
        "/api/v1/rooms",
        json={
            "building_id": reference["building"],
            "number": "Б.101",
            "aliases": ["Б101", "Б-101"],
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text
    # Пошук за іншим написанням знаходить ту саму аудиторію.
    found = client.get("/api/v1/rooms", params={"search": "б-101"}, headers=headers).json()
    assert any(room["number"] == "Б.101" for room in found)


def test_duplicate_room_in_building_rejected(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.SUPER_ADMIN)
    body = {"building_id": reference["building"], "number": "В.1"}
    assert client.post("/api/v1/rooms", json=body, headers=headers).status_code == 201
    # «В1» нормалізується так само -> конфлікт у межах корпусу.
    dup = client.post("/api/v1/rooms", json={**body, "number": "В1"}, headers=headers)
    assert dup.status_code == 409


def test_pair_time_rejects_reversed_interval(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.SUPER_ADMIN)
    r = client.post(
        "/api/v1/times",
        json={"number": 9, "starts_at": "11:00:00", "ends_at": "10:00:00"},
        headers=headers,
    )
    assert r.status_code == 422


def test_teacher_with_departments(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.SUPER_ADMIN)
    r = client.post(
        "/api/v1/teachers",
        json={
            "first_name": "Олена",
            "last_name": "Петренко",
            "department_ids": [reference["department"]],
            "primary_department_id": reference["department"],
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text
    assert r.json()["department_ids"] == [reference["department"]]


def test_teacher_rejects_unknown_department(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.SUPER_ADMIN)
    r = client.post(
        "/api/v1/teachers",
        json={"first_name": "X", "last_name": "Y", "department_ids": [999999]},
        headers=headers,
    )
    assert r.status_code == 422


def test_update_teacher_departments_and_short_name(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.SUPER_ADMIN)
    created = client.post(
        "/api/v1/teachers",
        json={
            "first_name": "Олена",
            "last_name": "Петренко",
            "department_ids": [reference["department"]],
            "primary_department_id": reference["department"],
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text

    second = client.post(
        "/api/v1/departments",
        json={
            "faculty_id": reference["faculty"],
            "name": "Кафедра прикладної математики",
            "code": "PM",
        },
        headers=headers,
    )
    assert second.status_code == 201, second.text
    second_id = second.json()["id"]

    updated = client.patch(
        f"/api/v1/teachers/{created.json()['id']}",
        json={
            "short_name": "Петренко О. М.",
            "department_ids": [reference["department"], second_id],
            "primary_department_id": second_id,
        },
        headers=headers,
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["short_name"] == "Петренко О. М."
    assert sorted(body["department_ids"]) == sorted([reference["department"], second_id])


def test_department_crud(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.SUPER_ADMIN)

    created = client.post(
        "/api/v1/departments",
        json={
            "faculty_id": reference["faculty"],
            "name": "Кафедра кібербезпеки",
            "code": "CYBER",
            "short_name": "Кібербезпеки",
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    department_id = created.json()["id"]

    updated = client.patch(
        f"/api/v1/departments/{department_id}",
        json={"name": "Кафедра інформаційної безпеки", "code": "INFOSEC"},
        headers=headers,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Кафедра інформаційної безпеки"
    assert updated.json()["code"] == "INFOSEC"

    deleted = client.delete(f"/api/v1/departments/{department_id}", headers=headers)
    assert deleted.status_code == 204


def test_generate_weeks_endpoint(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.SUPER_ADMIN)
    r = client.post(
        f"/api/v1/semesters/{reference['semester']}/generate-weeks", headers=headers
    )
    assert r.status_code == 201, r.text
    weeks = r.json()
    assert weeks[0]["number"] == 1
    assert weeks[0]["parity"] == "ODD"
    assert weeks[1]["parity"] == "EVEN"


def test_week_for_date_endpoint(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.SUPER_ADMIN)
    r = client.get(
        f"/api/v1/semesters/{reference['semester']}/week-for-date",
        params={"day": "2025-09-01"},
        headers=headers,
    )
    assert r.status_code == 200
    assert r.json()["number"] == 1


# ---------------------------------------------------------------------------
# Видалення довідника, на який посилаються заняття: 409 замість 500
# ---------------------------------------------------------------------------


def _schedule_entry(db: Session, ref, *, day: int = 1, pair: str = "pair1") -> ScheduleEntry:
    entry = ScheduleEntry(
        semester_id=ref["semester"],
        subject_id=ref["subject"],
        lesson_type_id=ref["lesson_type"],
        pair_time_id=ref[pair],
        day_of_week=day,
        week_parity=Parity.ODD,
    )
    db.add(entry)
    db.flush()
    return entry


def test_group_used_by_lesson_cannot_be_deleted(client: TestClient, auth_headers, db: Session, reference):
    entry = _schedule_entry(db, reference)
    db.add(ScheduleGroup(entry_id=entry.id, group_id=reference["group1"]))
    db.commit()

    r = client.delete(f"/api/v1/groups/{reference['group1']}", headers=auth_headers(perm.SUPER_ADMIN))
    assert r.status_code == 409, r.text
    assert "пов'язано 1 заняття розкладу" in r.json()["detail"]


def test_group_used_through_subgroup_cannot_be_deleted(client: TestClient, auth_headers, db: Session, reference):
    subgroup = Subgroup(group_id=reference["group1"], name="грА")
    db.add(subgroup)
    db.flush()
    entry = _schedule_entry(db, reference)
    db.add(ScheduleSubgroup(entry_id=entry.id, subgroup_id=subgroup.id))
    db.commit()

    r = client.delete(f"/api/v1/groups/{reference['group1']}", headers=auth_headers(perm.SUPER_ADMIN))
    assert r.status_code == 409, r.text


def test_unused_group_can_be_deleted(client: TestClient, auth_headers, reference):
    r = client.delete(f"/api/v1/groups/{reference['group2']}", headers=auth_headers(perm.SUPER_ADMIN))
    assert r.status_code == 204, r.text


def test_room_used_by_lesson_cannot_be_deleted(client: TestClient, auth_headers, db: Session, reference):
    entry = _schedule_entry(db, reference)
    db.add(ScheduleRoom(entry_id=entry.id, room_id=reference["room"]))
    db.commit()

    r = client.delete(f"/api/v1/rooms/{reference['room']}", headers=auth_headers(perm.SUPER_ADMIN))
    assert r.status_code == 409, r.text
    assert "з цією аудиторією" in r.json()["detail"]


def test_subject_used_by_lessons_reports_count(client: TestClient, auth_headers, db: Session, reference):
    _schedule_entry(db, reference, day=1)
    _schedule_entry(db, reference, day=2)
    _schedule_entry(db, reference, day=3)
    db.commit()

    r = client.delete(f"/api/v1/subjects/{reference['subject']}", headers=auth_headers(perm.SUPER_ADMIN))
    assert r.status_code == 409, r.text
    assert "3 заняття" in r.json()["detail"]


def test_stream_used_by_lesson_cannot_be_deleted(client: TestClient, auth_headers, db: Session, reference):
    stream = Stream(name="Потік")
    db.add(stream)
    db.flush()
    entry = _schedule_entry(db, reference)
    db.add(ScheduleStream(entry_id=entry.id, stream_id=stream.id))
    db.commit()

    r = client.delete(f"/api/v1/streams/{stream.id}", headers=auth_headers(perm.SUPER_ADMIN))
    assert r.status_code == 409, r.text


# ---------------------------------------------------------------------------
# Явний null у PATCH для полів, що в БД NOT NULL: 422, а не 500
# ---------------------------------------------------------------------------

NULL_PATCH_CASES = [
    ("/api/v1/times/{pair1}", {"starts_at": None}),
    ("/api/v1/times/{pair1}", {"ends_at": None}),
    ("/api/v1/groups/{group1}", {"name": None}),
    ("/api/v1/groups/{group1}", {"department_id": None}),
    ("/api/v1/groups/{group1}", {"is_active": None}),
    ("/api/v1/teachers/{teacher}", {"first_name": None}),
    ("/api/v1/teachers/{teacher}", {"department_ids": None}),
    ("/api/v1/semesters/{semester}", {"start_date": None}),
    ("/api/v1/semesters/{semester}", {"end_date": None}),
    ("/api/v1/semesters/{semester}", {"first_week_parity": None}),
    ("/api/v1/faculties/{faculty}", {"name": None}),
    ("/api/v1/departments/{department}", {"faculty_id": None}),
    ("/api/v1/departments/{department}", {"code": None}),
]


@pytest.mark.parametrize("path, body", NULL_PATCH_CASES)
def test_patch_rejects_explicit_null_for_non_nullable_field(
    client: TestClient, auth_headers, reference, path, body
):
    r = client.patch(path.format(**reference), json=body, headers=auth_headers(perm.SUPER_ADMIN))
    assert r.status_code == 422, r.text


def test_patch_accepts_null_for_nullable_fields(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.SUPER_ADMIN)
    r = client.patch(
        f"/api/v1/groups/{reference['group1']}",
        json={"course": None, "students_count": None},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    assert r.json()["course"] is None

    r = client.patch(
        f"/api/v1/teachers/{reference['teacher']}",
        json={"middle_name": None, "position": None},
        headers=headers,
    )
    assert r.status_code == 200, r.text


# ---------------------------------------------------------------------------
# Межі полів: довжини з колонок БД, позитивні значення, діапазони курсу
# ---------------------------------------------------------------------------


def _group_payload(ref, **overrides):
    return {"department_id": ref["department"], "name": "КН-7", **overrides}


VALIDATION_CASES = [
    pytest.param("POST", "/api/v1/groups", lambda r: _group_payload(r, course=7), id="course-7"),
    pytest.param("POST", "/api/v1/groups", lambda r: _group_payload(r, course=0), id="course-0"),
    pytest.param("POST", "/api/v1/groups", lambda r: _group_payload(r, students_count=0), id="students-0"),
    pytest.param("POST", "/api/v1/groups", lambda r: _group_payload(r, name="Г" * 65), id="group-name-65"),
    pytest.param("PATCH", "/api/v1/groups/{group1}", lambda r: {"course": 7}, id="patch-course-7"),
    pytest.param("PATCH", "/api/v1/groups/{group1}", lambda r: {"students_count": -1}, id="patch-students-neg"),
    pytest.param(
        "POST", "/api/v1/rooms",
        lambda r: {"building_id": r["building"], "number": "Д.1", "capacity": 0}, id="room-capacity-0",
    ),
    pytest.param(
        "POST", "/api/v1/rooms",
        lambda r: {"building_id": r["building"], "number": "Д.2", "aliases": ["А" * 65]},
        id="room-alias-65",
    ),
    pytest.param(
        "POST", "/api/v1/rooms",
        lambda r: {"building_id": r["building"], "number": "Д.3", "aliases": [""]},
        id="room-alias-empty",
    ),
    pytest.param(
        "POST", "/api/v1/teachers",
        lambda r: {"first_name": "І" * 129, "last_name": "Х"}, id="teacher-first-name-129",
    ),
    pytest.param(
        "POST", "/api/v1/buildings",
        lambda r: {"name": "Новий", "code": "Z" * 33}, id="building-code-33",
    ),
    pytest.param(
        "POST", "/api/v1/subjects",
        lambda r: {"name": "С" * 256, "code": "SUB"}, id="subject-name-256",
    ),
    pytest.param(
        "POST", "/api/v1/times",
        lambda r: {"number": 9, "starts_at": "10:00:00", "ends_at": "10:00:00"}, id="time-zero-length",
    ),
    pytest.param(
        "POST", "/api/v1/times",
        lambda r: {"number": 21, "starts_at": "08:00:00", "ends_at": "09:00:00"}, id="time-number-21",
    ),
    pytest.param(
        "POST", "/api/v1/times",
        lambda r: {"number": 9, "starts_at": "08:00:00", "ends_at": "09:00:00", "label": "L" * 65},
        id="time-label-65",
    ),
    pytest.param(
        "POST", "/api/v1/semesters/{semester}/exceptions",
        lambda r: {"kind": "HOLIDAY", "date_from": "2025-10-10", "date_to": "2025-10-09"},
        id="exception-reversed-dates",
    ),
    pytest.param(
        "POST", "/api/v1/semesters/{semester}/exceptions",
        lambda r: {"kind": "HOLIDAY", "date_from": "2025-10-10", "date_to": "2025-10-11",
                   "description": "Д" * 256},
        id="exception-description-256",
    ),
]


@pytest.mark.parametrize("method, path, make_body", VALIDATION_CASES)
def test_out_of_range_payload_is_422(client: TestClient, auth_headers, reference, method, path, make_body):
    body = make_body(reference)
    url = path.format(**reference)
    r = client.request(method, url, json=body, headers=auth_headers(perm.SUPER_ADMIN))
    assert r.status_code == 422, r.text


def test_course_six_is_accepted(client: TestClient, auth_headers, reference):
    r = client.post(
        "/api/v1/groups",
        json=_group_payload(reference, name="КН-6", course=6),
        headers=auth_headers(perm.SUPER_ADMIN),
    )
    assert r.status_code == 201, r.text


def test_semester_end_before_start_is_422(client: TestClient, auth_headers, db: Session, reference):
    year_id = db.scalar(select(AcademicYear.id))
    r = client.post(
        "/api/v1/semesters",
        json={
            "academic_year_id": year_id,
            "ordinal": 2,
            "name": "II семестр",
            "start_date": "2026-02-10",
            "end_date": "2026-02-09",
        },
        headers=auth_headers(perm.SUPER_ADMIN),
    )
    assert r.status_code == 422, r.text


def test_semester_end_equal_to_start_is_allowed(client: TestClient, auth_headers, db: Session, reference):
    year_id = db.scalar(select(AcademicYear.id))
    r = client.post(
        "/api/v1/semesters",
        json={
            "academic_year_id": year_id,
            "ordinal": 2,
            "name": "II семестр",
            "start_date": "2026-02-10",
            "end_date": "2026-02-10",
        },
        headers=auth_headers(perm.SUPER_ADMIN),
    )
    assert r.status_code == 201, r.text


def test_semester_patch_end_before_start_is_422(client: TestClient, auth_headers, reference):
    r = client.patch(
        f"/api/v1/semesters/{reference['semester']}",
        json={"end_date": "2025-08-01"},
        headers=auth_headers(perm.SUPER_ADMIN),
    )
    assert r.status_code == 422, r.text


def test_exception_on_single_day_is_allowed(client: TestClient, auth_headers, reference):
    r = client.post(
        f"/api/v1/semesters/{reference['semester']}/exceptions",
        json={"kind": "HOLIDAY", "date_from": "2025-10-14", "date_to": "2025-10-14"},
        headers=auth_headers(perm.SUPER_ADMIN),
    )
    assert r.status_code == 201, r.text
