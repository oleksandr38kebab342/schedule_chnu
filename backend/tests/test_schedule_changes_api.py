"""Редагування занять, точкові зміни (заміна/перенесення/скасування) і аудит."""

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.models import AuditLog, CalendarException, ExceptionKind, Teacher

MONDAY_ODD = date(2025, 9, 1)
WEDNESDAY_ODD = date(2025, 9, 3)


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


def _create(client: TestClient, ref, headers, **over) -> int:
    response = client.post("/api/v1/schedule", json=_entry_payload(ref, **over), headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["entry"]["id"]


def test_dispatcher_edits_entry(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)

    response = client.put(
        f"/api/v1/schedule/{entry_id}",
        json=_entry_payload(reference, pair_time_id=reference["pair2"], day_of_week=2),
        headers=headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["saved"] is True
    assert body["entry"]["pair_time_id"] == reference["pair2"]
    assert body["entry"]["day_of_week"] == 2


def test_edit_into_conflict_is_blocked_then_overridden(
    client: TestClient, auth_headers, reference
):
    headers = auth_headers(perm.DISPATCHER)
    _create(client, reference, headers)  # пара 1, понеділок, та сама аудиторія
    movable = _create(client, reference, headers, pair_time_id=reference["pair2"],
                      group_ids=[reference["group2"]])

    clash = _entry_payload(
        reference, pair_time_id=reference["pair1"], group_ids=[reference["group2"]]
    )
    blocked = client.put(f"/api/v1/schedule/{movable}", json=clash, headers=headers)
    assert blocked.status_code == 200
    assert blocked.json()["saved"] is False
    assert any(c["kind"] == "ROOM" for c in blocked.json()["conflicts"])

    # Правка не застосувалася: заняття лишилось на парі 2.
    unchanged = client.get(f"/api/v1/schedule/{movable}", headers=headers).json()
    assert unchanged["pair_time_id"] == reference["pair2"]

    forced = client.put(
        f"/api/v1/schedule/{movable}",
        json={**clash, "override_reason": "Дозвіл декана, аудиторія ділиться"},
        headers=headers,
    )
    assert forced.json()["saved"] is True
    assert forced.json()["overridden"] is True


def test_student_cannot_edit_entry(client: TestClient, auth_headers, reference):
    entry_id = _create(client, reference, auth_headers(perm.DISPATCHER))
    response = client.put(
        f"/api/v1/schedule/{entry_id}",
        json=_entry_payload(reference),
        headers=auth_headers(perm.STUDENT),
    )
    assert response.status_code == 403


def test_cancel_shows_in_public_view(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)

    created = client.post(
        f"/api/v1/schedule/{entry_id}/exceptions",
        json={"action": "CANCEL", "on_date": MONDAY_ODD.isoformat(), "reason": "Карантин"},
        headers=headers,
    )
    assert created.status_code == 201, created.text

    day = client.get(
        f"/api/v1/public/schedule/group/{reference['group1']}/day",
        params={"date": MONDAY_ODD.isoformat()},
    ).json()
    assert day["lessons"][0]["status"] == "CANCELLED"
    assert day["lessons"][0]["change_reason"] == "Карантин"


def test_replacement_requires_target_and_shows_substitute(
    client: TestClient, db: Session, auth_headers, reference
):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)

    empty = client.post(
        f"/api/v1/schedule/{entry_id}/exceptions",
        json={"action": "REPLACE", "on_date": MONDAY_ODD.isoformat()},
        headers=headers,
    )
    assert empty.status_code == 422

    substitute = Teacher(first_name="Олена", last_name="Петренко", short_name="Петренко О.")
    db.add(substitute)
    db.commit()

    created = client.post(
        f"/api/v1/schedule/{entry_id}/exceptions",
        json={
            "action": "REPLACE",
            "on_date": MONDAY_ODD.isoformat(),
            "new_teacher_id": substitute.id,
            "reason": "Лікарняний",
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text

    day = client.get(
        f"/api/v1/public/schedule/group/{reference['group1']}/day",
        params={"date": MONDAY_ODD.isoformat()},
    ).json()
    lesson = day["lessons"][0]
    assert lesson["status"] == "REPLACED"
    assert lesson["teachers"][0]["short_name"] == "Петренко О."
    assert lesson["teachers"][0]["is_substitute"] is True


def test_move_requires_new_slot(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)

    response = client.post(
        f"/api/v1/schedule/{entry_id}/exceptions",
        json={"action": "MOVE", "on_date": MONDAY_ODD.isoformat()},
        headers=headers,
    )
    assert response.status_code == 422


def test_teacher_cannot_cancel_lesson(client: TestClient, auth_headers, reference):
    entry_id = _create(client, reference, auth_headers(perm.DISPATCHER))
    response = client.post(
        f"/api/v1/schedule/{entry_id}/exceptions",
        json={"action": "CANCEL", "on_date": MONDAY_ODD.isoformat()},
        headers=auth_headers(perm.TEACHER),
    )
    assert response.status_code == 403
    assert "schedule.cancel" in response.json()["detail"]


def test_deleting_exception_restores_lesson(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    exception_id = client.post(
        f"/api/v1/schedule/{entry_id}/exceptions",
        json={"action": "CANCEL", "on_date": MONDAY_ODD.isoformat()},
        headers=headers,
    ).json()["id"]

    listed = client.get(f"/api/v1/schedule/{entry_id}/exceptions", headers=headers).json()
    assert [e["id"] for e in listed] == [exception_id]

    deleted = client.delete(f"/api/v1/schedule/exceptions/{exception_id}", headers=headers)
    assert deleted.status_code == 204

    day = client.get(
        f"/api/v1/public/schedule/group/{reference['group1']}/day",
        params={"date": MONDAY_ODD.isoformat()},
    ).json()
    assert day["lessons"][0]["status"] == "NORMAL"


def test_changes_are_written_to_audit_log(
    client: TestClient, db: Session, auth_headers, reference
):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    client.post(
        f"/api/v1/schedule/{entry_id}/exceptions",
        json={"action": "CANCEL", "on_date": MONDAY_ODD.isoformat(), "reason": "Карантин"},
        headers=headers,
    )

    actions = [log.action for log in db.scalars(select(AuditLog))]
    assert "schedule.create" in actions
    assert "schedule.exception.cancel" in actions


def test_audit_endpoint_needs_permission(client: TestClient, auth_headers, reference):
    dispatcher = auth_headers(perm.DISPATCHER)
    _create(client, reference, dispatcher)

    assert client.get("/api/v1/audit", headers=dispatcher).status_code == 403

    admin = client.get("/api/v1/audit", headers=auth_headers(perm.SUPER_ADMIN))
    assert admin.status_code == 200
    body = admin.json()
    assert body[0]["action"] == "schedule.create"
    assert body[0]["user_email"] == "dispatcher@chnu.edu.ua"


# ---------- валідація точкових змін ----------

TUESDAY_ODD = date(2025, 9, 2)
MONDAY_EVEN = date(2025, 9, 8)  # семестр починається з непарного тижня
BEFORE_SEMESTER = date(2025, 8, 25)  # понеділок до початку семестру
AFTER_SEMESTER = date(2026, 1, 5)


def _exception(client: TestClient, headers, entry_id: int, **body):
    return client.post(f"/api/v1/schedule/{entry_id}/exceptions", json=body, headers=headers)


def test_exception_date_must_be_inside_semester(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    for day in (BEFORE_SEMESTER, AFTER_SEMESTER):
        r = _exception(client, headers, entry_id, action="CANCEL", on_date=day.isoformat())
        assert r.status_code == 422, r.text


def test_exception_must_fall_on_entry_weekday(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)  # понеділок
    r = _exception(client, headers, entry_id, action="CANCEL", on_date=TUESDAY_ODD.isoformat())
    assert r.status_code == 422
    assert "день тижня" in r.json()["detail"]


def test_exception_must_match_week_parity(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers, week_parity="ODD")
    wrong = _exception(client, headers, entry_id, action="CANCEL", on_date=MONDAY_EVEN.isoformat())
    assert wrong.status_code == 422, wrong.text

    right = _exception(client, headers, entry_id, action="CANCEL", on_date=MONDAY_ODD.isoformat())
    assert right.status_code == 201, right.text


def test_duplicate_exception_for_same_day_is_conflict(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    first = _exception(client, headers, entry_id, action="CANCEL", on_date=MONDAY_ODD.isoformat())
    assert first.status_code == 201
    second = _exception(
        client, headers, entry_id, action="REPLACE", on_date=MONDAY_ODD.isoformat(),
        new_room_id=reference["room"],
    )
    assert second.status_code == 409, second.text


def test_move_target_date_must_be_inside_semester(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    r = _exception(
        client, headers, entry_id, action="MOVE", on_date=MONDAY_ODD.isoformat(),
        new_date=AFTER_SEMESTER.isoformat(),
    )
    assert r.status_code == 422


def test_move_to_date_already_in_regular_schedule_is_rejected(
    client: TestClient, auth_headers, reference
):
    """Перенесене заняття не покажеться на даті, де воно вже є за шаблоном."""
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)  # понеділок, BOTH
    r = _exception(
        client, headers, entry_id, action="MOVE", on_date=MONDAY_ODD.isoformat(),
        new_date=MONDAY_EVEN.isoformat(),
    )
    assert r.status_code == 422


def test_move_to_other_weekday_is_accepted(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    r = _exception(
        client, headers, entry_id, action="MOVE", on_date=MONDAY_ODD.isoformat(),
        new_date=date(2025, 9, 6).isoformat(),  # субота
    )
    assert r.status_code == 201, r.text


def test_add_only_where_regular_schedule_has_no_lesson(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers, week_parity="ODD")
    # Понеділок парного тижня — основного заняття немає, додаткове можна.
    ok = _exception(client, headers, entry_id, action="ADD", on_date=MONDAY_EVEN.isoformat())
    assert ok.status_code == 201, ok.text
    # Понеділок непарного тижня — там заняття є за шаблоном.
    bad = _exception(client, headers, entry_id, action="ADD", on_date=MONDAY_ODD.isoformat())
    assert bad.status_code == 422


# ---------- кілька появ заняття на одній даті ----------


def _public_day(client: TestClient, ref, day: date) -> dict:
    return client.get(
        f"/api/v1/public/schedule/group/{ref['group1']}/day",
        params={"date": day.isoformat()},
    ).json()


def _statuses(day: dict) -> list[tuple[str, int]]:
    return [(lesson["status"], lesson["pair_number"]) for lesson in day["lessons"]]


def test_move_onto_pattern_date_at_other_pair_is_accepted(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)  # понеділок, BOTH, пара 1
    r = _exception(
        client, headers, entry_id, action="MOVE", on_date=MONDAY_ODD.isoformat(),
        new_date=MONDAY_EVEN.isoformat(), new_pair_time_id=reference["pair2"],
    )
    assert r.status_code == 201, r.text

    target = _public_day(client, reference, MONDAY_EVEN)
    assert _statuses(target) == [("NORMAL", 1), ("MOVED_IN", 2)]
    assert target["lessons"][1]["exception_id"] == r.json()["id"]
    assert target["lessons"][0]["exception_id"] is None

    source = _public_day(client, reference, MONDAY_ODD)
    assert _statuses(source) == [("MOVED_OUT", 1)]


def test_add_on_pattern_day_at_other_pair_is_accepted(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    r = _exception(
        client, headers, entry_id, action="ADD", on_date=MONDAY_ODD.isoformat(),
        new_pair_time_id=reference["pair2"],
    )
    assert r.status_code == 201, r.text
    assert _statuses(_public_day(client, reference, MONDAY_ODD)) == [("NORMAL", 1), ("ADDED", 2)]


def test_add_on_pattern_day_at_same_pair_is_rejected(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    r = _exception(client, headers, entry_id, action="ADD", on_date=MONDAY_ODD.isoformat())
    assert r.status_code == 422, r.text


def test_two_adds_on_same_date_at_different_pairs_are_accepted(
    client: TestClient, auth_headers, reference
):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    wednesday = WEDNESDAY_ODD.isoformat()
    first = _exception(
        client, headers, entry_id, action="ADD", on_date=wednesday,
        new_pair_time_id=reference["pair1"],
    )
    second = _exception(
        client, headers, entry_id, action="ADD", on_date=wednesday,
        new_pair_time_id=reference["pair2"],
    )
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text

    # Той самий час удруге — дублікат.
    dup = _exception(
        client, headers, entry_id, action="ADD", on_date=wednesday,
        new_pair_time_id=reference["pair2"],
    )
    assert dup.status_code == 422, dup.text

    assert _statuses(_public_day(client, reference, WEDNESDAY_ODD)) == [
        ("ADDED", 1),
        ("ADDED", 2),
    ]


def test_add_at_pair_taken_by_moved_in_lesson_is_rejected(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    moved = _exception(
        client, headers, entry_id, action="MOVE", on_date=MONDAY_ODD.isoformat(),
        new_date=MONDAY_EVEN.isoformat(), new_pair_time_id=reference["pair2"],
    )
    assert moved.status_code == 201, moved.text

    clash = _exception(
        client, headers, entry_id, action="ADD", on_date=MONDAY_EVEN.isoformat(),
        new_pair_time_id=reference["pair2"],
    )
    assert clash.status_code == 422, clash.text


def test_move_in_place_onto_pair_taken_by_add_is_rejected(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    added = _exception(
        client, headers, entry_id, action="ADD", on_date=MONDAY_ODD.isoformat(),
        new_pair_time_id=reference["pair2"],
    )
    assert added.status_code == 201, added.text

    shift = _exception(
        client, headers, entry_id, action="MOVE", on_date=MONDAY_ODD.isoformat(),
        new_pair_time_id=reference["pair2"],
    )
    assert shift.status_code == 422, shift.text


def test_add_is_accepted_where_cancelled_regular_lesson_was(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    cancel = _exception(client, headers, entry_id, action="CANCEL", on_date=MONDAY_ODD.isoformat())
    assert cancel.status_code == 201, cancel.text

    # Основна пара скасована, тож та сама пара вільна для додаткового заняття.
    add = _exception(client, headers, entry_id, action="ADD", on_date=MONDAY_ODD.isoformat())
    assert add.status_code == 201, add.text
    assert _statuses(_public_day(client, reference, MONDAY_ODD)) == [
        ("CANCELLED", 1),
        ("ADDED", 1),
    ]


def test_add_is_accepted_where_regular_lesson_moved_out(client: TestClient, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    moved = _exception(
        client, headers, entry_id, action="MOVE", on_date=MONDAY_ODD.isoformat(),
        new_date=WEDNESDAY_ODD.isoformat(),
    )
    assert moved.status_code == 201, moved.text

    add = _exception(client, headers, entry_id, action="ADD", on_date=MONDAY_ODD.isoformat())
    assert add.status_code == 201, add.text


def test_regular_lesson_takes_only_one_change_per_date(client: TestClient, auth_headers, reference):
    """Дві зміни основного заняття на одну дату — конфлікт, навіть якщо пари різні."""
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    first = _exception(
        client, headers, entry_id, action="REPLACE", on_date=MONDAY_ODD.isoformat(),
        new_pair_time_id=reference["pair2"],
    )
    assert first.status_code == 201, first.text
    second = _exception(
        client, headers, entry_id, action="CANCEL", on_date=MONDAY_ODD.isoformat(),
    )
    assert second.status_code == 409, second.text


def test_database_rejects_second_regular_change_on_same_date(
    db: Session, client: TestClient, auth_headers, reference
):
    """Обмеження БД (частковий унікальний індекс) страхує від гонок двох запитів."""
    from sqlalchemy.exc import IntegrityError

    from app.models import ExceptionAction, ScheduleException

    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    db.add(
        ScheduleException(
            entry_id=entry_id, action=ExceptionAction.CANCEL, on_date=MONDAY_ODD,
        )
    )
    db.commit()
    db.add(
        ScheduleException(
            entry_id=entry_id, action=ExceptionAction.MOVE, on_date=MONDAY_ODD,
            new_date=WEDNESDAY_ODD,
        )
    )
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    # Додаткові заняття на ту саму дату обмеженням не стримуються.
    db.add(
        ScheduleException(
            entry_id=entry_id, action=ExceptionAction.ADD, on_date=MONDAY_ODD,
            new_pair_time_id=reference["pair2"],
        )
    )
    db.commit()


# ---------- перенесення із заміною викладача ----------


def _public_teacher_day(client: TestClient, teacher_id: int, day: date) -> dict:
    return client.get(
        f"/api/v1/public/schedule/teacher/{teacher_id}/day",
        params={"date": day.isoformat()},
    ).json()


def test_move_with_substitute_shows_in_substitute_public_view(
    client: TestClient, db: Session, auth_headers, reference
):
    headers = auth_headers(perm.DISPATCHER)
    substitute = Teacher(first_name="Олена", last_name="Петренко", short_name="Петренко О.")
    db.add(substitute)
    db.commit()
    entry_id = _create(client, reference, headers)

    r = _exception(
        client, headers, entry_id, action="MOVE", on_date=MONDAY_ODD.isoformat(),
        new_date=WEDNESDAY_ODD.isoformat(), new_teacher_id=substitute.id,
    )
    assert r.status_code == 201, r.text

    sub_day = _public_teacher_day(client, substitute.id, WEDNESDAY_ODD)
    assert _statuses(sub_day) == [("MOVED_IN", 1)]
    assert sub_day["lessons"][0]["teachers"][0]["is_substitute"] is True
    assert sub_day["lessons"][0]["exception_id"] == r.json()["id"]

    # Базовий викладач на даті перенесення пари не бачить.
    assert _statuses(_public_teacher_day(client, reference["teacher"], WEDNESDAY_ODD)) == []
    # Група бачить перенесену пару з заміною.
    group_day = _public_day(client, reference, WEDNESDAY_ODD)
    assert _statuses(group_day) == [("MOVED_IN", 1)]
    assert group_day["lessons"][0]["teachers"][0]["is_substitute"] is True


def test_move_in_place_with_substitute_is_accepted(
    client: TestClient, db: Session, auth_headers, reference
):
    headers = auth_headers(perm.DISPATCHER)
    substitute = Teacher(first_name="Олена", last_name="Петренко", short_name="Петренко О.")
    db.add(substitute)
    db.commit()
    entry_id = _create(client, reference, headers)

    r = _exception(
        client, headers, entry_id, action="MOVE", on_date=MONDAY_ODD.isoformat(),
        new_pair_time_id=reference["pair2"], new_teacher_id=substitute.id,
    )
    assert r.status_code == 201, r.text
    assert _statuses(_public_day(client, reference, MONDAY_ODD)) == [("SHIFTED", 2)]
    sub_day = _public_teacher_day(client, substitute.id, MONDAY_ODD)
    assert _statuses(sub_day) == [("SHIFTED", 2)]


# ---------- свята й канікули ----------


def _closed_day(db: Session, ref, day: date, kind: ExceptionKind, description: str | None = None):
    db.add(
        CalendarException(
            semester_id=ref["semester"], kind=kind, date_from=day, date_to=day,
            description=description,
        )
    )
    db.commit()


def test_add_on_holiday_is_rejected(client: TestClient, db: Session, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    _closed_day(db, reference, WEDNESDAY_ODD, ExceptionKind.HOLIDAY, "День міста")

    r = _exception(
        client, headers, entry_id, action="ADD", on_date=WEDNESDAY_ODD.isoformat(),
        new_pair_time_id=reference["pair2"],
    )
    assert r.status_code == 422, r.text
    assert r.json()["detail"] == "Дата 2025-09-03 — неробочий день (День міста)"


def test_move_onto_vacation_is_rejected(client: TestClient, db: Session, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    db.add(
        CalendarException(
            semester_id=reference["semester"], kind=ExceptionKind.VACATION,
            date_from=date(2025, 9, 2), date_to=date(2025, 9, 5),
        )
    )
    db.commit()

    r = _exception(
        client, headers, entry_id, action="MOVE", on_date=MONDAY_ODD.isoformat(),
        new_date=WEDNESDAY_ODD.isoformat(),
    )
    assert r.status_code == 422, r.text
    assert "неробочий день" in r.json()["detail"]
    assert "Канікули" in r.json()["detail"]
    # Пара не зникла з початкової дати: зміну відхилено повністю.
    assert _statuses(_public_day(client, reference, MONDAY_ODD)) == [("NORMAL", 1)]


def test_move_onto_working_day_kind_is_accepted(
    client: TestClient, db: Session, auth_headers, reference
):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    _closed_day(db, reference, WEDNESDAY_ODD, ExceptionKind.WORKING_DAY)

    r = _exception(
        client, headers, entry_id, action="MOVE", on_date=MONDAY_ODD.isoformat(),
        new_date=WEDNESDAY_ODD.isoformat(),
    )
    assert r.status_code == 201, r.text


def test_add_on_remote_day_is_accepted(client: TestClient, db: Session, auth_headers, reference):
    headers = auth_headers(perm.DISPATCHER)
    entry_id = _create(client, reference, headers)
    _closed_day(db, reference, WEDNESDAY_ODD, ExceptionKind.REMOTE, "Дистанційно")

    r = _exception(client, headers, entry_id, action="ADD", on_date=WEDNESDAY_ODD.isoformat())
    assert r.status_code == 201, r.text


def test_move_with_substitute_requires_edit_permission(
    client: TestClient, db: Session, auth_headers, reference
):
    """Передача пари іншому викладачеві — редагування, тож лише schedule.move замало."""
    from app.models import Permission, Role

    codes = {perm.SCHEDULE_VIEW, perm.SCHEDULE_CREATE, perm.SCHEDULE_MOVE}
    db.add(
        Role(
            code="mover",
            name="Лише перенесення",
            permissions=list(db.scalars(select(Permission).where(Permission.code.in_(codes)))),
        )
    )
    substitute = Teacher(first_name="Олена", last_name="Петренко", short_name="Петренко О.")
    db.add(substitute)
    db.commit()
    entry_id = _create(client, reference, auth_headers(perm.DISPATCHER))
    mover = auth_headers("mover")

    r = _exception(
        client, mover, entry_id, action="MOVE", on_date=MONDAY_ODD.isoformat(),
        new_pair_time_id=reference["pair2"], new_teacher_id=substitute.id,
    )
    assert r.status_code == 403, r.text
    assert perm.SCHEDULE_EDIT in r.json()["detail"]

    r = _exception(
        client, mover, entry_id, action="MOVE", on_date=MONDAY_ODD.isoformat(),
        new_pair_time_id=reference["pair2"],
    )
    assert r.status_code == 201, r.text
