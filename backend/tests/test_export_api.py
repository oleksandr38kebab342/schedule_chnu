from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.models import (
    AuditLog,
    Group,
    Parity,
    Room,
    ScheduleEntry,
    ScheduleGroup,
    ScheduleRoom,
    ScheduleStream,
    ScheduleSubgroup,
    ScheduleTeacher,
    Stream,
    StreamGroup,
    Subgroup,
    Subject,
    Teacher,
)

SUBJECT_NAME = "Математичний аналіз"


def _entry(db: Session, ref, *, day: int = 1, parity: Parity = Parity.ODD, pair: str = "pair1") -> ScheduleEntry:
    entry = ScheduleEntry(
        semester_id=ref["semester"],
        subject_id=ref["subject"],
        lesson_type_id=ref["lesson_type"],
        pair_time_id=ref[pair],
        day_of_week=day,
        week_parity=parity,
    )
    db.add(entry)
    db.flush()
    return entry


def _open(content: bytes):
    return load_workbook(BytesIO(content))


def _column_values(ws, header: str) -> list[str]:
    """Усі непорожні значення в колонці групи (шапка — рядок 4, тіло — з рядка 5)."""
    col = next(c for c in range(4, ws.max_column + 1) if ws.cell(4, c).value == header)
    return [str(ws.cell(r, col).value) for r in range(5, ws.max_row + 1) if ws.cell(r, col).value]


def _export(client: TestClient, headers, payload: dict):
    return client.post("/api/v1/export", json=payload, headers=headers)


def test_default_layout_is_faculty(client: TestClient, auth_headers, db: Session, reference):
    entry = _entry(db, reference)
    db.add(ScheduleGroup(entry_id=entry.id, group_id=reference["group1"]))
    db.commit()

    r = _export(client, auth_headers(perm.SUPER_ADMIN),
                {"semester_id": reference["semester"], "group_ids": [reference["group1"]]})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/vnd.openxml")
    ws = _open(r.content)["Розклад"]
    assert ws["A1"].value == "Розклад занять — I семестр"
    assert ws["A4"].value == "День"
    assert ws["D4"].value == "121"
    assert ws.freeze_panes == "D5"


def test_faculty_layout_includes_subgroup_and_stream_bound_entries(
    client: TestClient, auth_headers, db: Session, reference
):
    g1, g2 = reference["group1"], reference["group2"]
    # Заняття лише через підгрупу групи 121.
    subgroup = Subgroup(group_id=g1, name="грА")
    db.add(subgroup)
    db.flush()
    sub_entry = _entry(db, reference, day=2)
    db.add(ScheduleSubgroup(entry_id=sub_entry.id, subgroup_id=subgroup.id))

    # Заняття лише через потік, до якого входить група 122.
    stream = Stream(name="Потік ПЗ")
    db.add(stream)
    db.flush()
    db.add(StreamGroup(stream_id=stream.id, group_id=g2))
    stream_entry = _entry(db, reference, day=3)
    db.add(ScheduleStream(entry_id=stream_entry.id, stream_id=stream.id))
    db.commit()

    r = _export(client, auth_headers(perm.SUPER_ADMIN),
                {"semester_id": reference["semester"], "group_ids": [g1, g2]})
    assert r.status_code == 200, r.text
    ws = _open(r.content)["Розклад"]

    g121 = _column_values(ws, "121")
    g122 = _column_values(ws, "122")
    # Кожна група бачить рівно своє одне заняття (підгрупова — лише 121, потокова — лише 122).
    assert sum(SUBJECT_NAME in v for v in g121) == 1
    assert sum(SUBJECT_NAME in v for v in g122) == 1
    assert any("грА" in v for v in g121)


@pytest.mark.parametrize("layout", ["faculty", "group"])
def test_stream_bound_entry_reaches_group_in_both_layouts(
    client: TestClient, auth_headers, db: Session, reference, layout
):
    g2 = reference["group2"]
    stream = Stream(name="Потік")
    db.add(stream)
    db.flush()
    db.add(StreamGroup(stream_id=stream.id, group_id=g2))
    entry = _entry(db, reference)
    db.add(ScheduleStream(entry_id=entry.id, stream_id=stream.id))
    db.commit()

    r = _export(client, auth_headers(perm.SUPER_ADMIN),
                {"semester_id": reference["semester"], "group_ids": [g2], "layout": layout})
    assert r.status_code == 200, r.text
    wb = _open(r.content)
    if layout == "faculty":
        assert any(SUBJECT_NAME in v for v in _column_values(wb["Розклад"], "122"))
    else:
        values = [str(c.value) for row in wb["122"].iter_rows() for c in row if c.value]
        assert any(SUBJECT_NAME in v for v in values)


def test_teacher_and_room_lines_follow_paper_format(client: TestClient, auth_headers, db: Session, reference):
    teacher = db.get(Teacher, reference["teacher"])
    teacher.position = "Доцент"
    entry = _entry(db, reference)
    db.add(ScheduleGroup(entry_id=entry.id, group_id=reference["group1"]))
    db.add(ScheduleTeacher(entry_id=entry.id, teacher_id=reference["teacher"]))
    db.add(ScheduleRoom(entry_id=entry.id, room_id=reference["room"]))
    db.commit()

    r = _export(client, auth_headers(perm.SUPER_ADMIN),
                {"semester_id": reference["semester"], "group_ids": [reference["group1"]]})
    text = _column_values(_open(r.content)["Розклад"], "121")[0]
    lines = text.split("\n")
    assert lines[0] == f"{SUBJECT_NAME} (Лк)"
    assert lines[1] == "доц. Іваненко І."
    assert lines[2] == "к.A, а.А.203"


def test_unknown_semester_returns_404(client: TestClient, auth_headers, reference):
    r = _export(client, auth_headers(perm.SUPER_ADMIN),
                {"semester_id": 999999, "group_ids": [reference["group1"]]})
    assert r.status_code == 404
    assert r.json()["detail"] == "Семестр не знайдено"


def test_group_layout_still_works(client: TestClient, auth_headers, db: Session, reference):
    entry = _entry(db, reference)
    db.add(ScheduleGroup(entry_id=entry.id, group_id=reference["group1"]))
    db.commit()

    r = _export(client, auth_headers(perm.SUPER_ADMIN),
                {"semester_id": reference["semester"], "group_ids": [reference["group1"]], "layout": "group"})
    assert r.status_code == 200, r.text
    wb = _open(r.content)
    assert wb.sheetnames == ["121"]
    assert wb["121"]["A2"].value == "Пара"
    assert wb["121"].freeze_panes == "C3"


def test_invalid_layout_rejected(client: TestClient, auth_headers, reference):
    r = _export(client, auth_headers(perm.SUPER_ADMIN),
                {"semester_id": reference["semester"], "group_ids": [reference["group1"]], "layout": "xls"})
    assert r.status_code == 422


def test_audit_records_layout(client: TestClient, auth_headers, db: Session, reference):
    _export(client, auth_headers(perm.SUPER_ADMIN),
            {"semester_id": reference["semester"], "group_ids": [reference["group1"]], "layout": "group"})
    record = db.scalars(select(AuditLog).where(AuditLog.action == "schedule.export")).one()
    assert record.new_value["layout"] == "group"
    assert record.new_value["groups"] == [reference["group1"]]


def test_multiple_teachers_and_rooms_separated_by_semicolon(
    client: TestClient, auth_headers, db: Session, reference
):
    second_teacher = Teacher(first_name="Петро", last_name="Петренко", short_name="Петренко П.")
    second_room = Room(building_id=reference["building"], number="Б.101", normalized="б101")
    db.add_all([second_teacher, second_room])
    db.flush()
    entry = _entry(db, reference)
    db.add(ScheduleGroup(entry_id=entry.id, group_id=reference["group1"]))
    db.add_all(
        [
            ScheduleTeacher(entry_id=entry.id, teacher_id=reference["teacher"]),
            ScheduleTeacher(entry_id=entry.id, teacher_id=second_teacher.id),
            ScheduleRoom(entry_id=entry.id, room_id=reference["room"]),
            ScheduleRoom(entry_id=entry.id, room_id=second_room.id),
        ]
    )
    db.commit()

    r = _export(client, auth_headers(perm.SUPER_ADMIN),
                {"semester_id": reference["semester"], "group_ids": [reference["group1"]]})
    lines = _column_values(_open(r.content)["Розклад"], "121")[0].split("\n")
    assert sorted(lines[1].split("; ")) == ["Іваненко І.", "Петренко П."]
    assert sorted(lines[2].split("; ")) == ["к.A, а.А.203", "к.A, а.Б.101"]


@pytest.mark.parametrize("layout", ["faculty", "group"])
def test_export_never_stores_user_text_as_formula(
    client: TestClient, auth_headers, db: Session, reference, layout
):
    subject = db.get(Subject, reference["subject"])
    subject.short_name = "=1+1"
    entry = _entry(db, reference)
    db.add(ScheduleGroup(entry_id=entry.id, group_id=reference["group1"]))
    db.commit()

    r = _export(client, auth_headers(perm.SUPER_ADMIN),
                {"semester_id": reference["semester"], "group_ids": [reference["group1"]],
                 "layout": layout})
    assert r.status_code == 200, r.text
    wb = _open(r.content)
    cells = [c for ws in wb.worksheets for row in ws.iter_rows() for c in row]
    assert all(c.data_type != "f" for c in cells)
    # Видимий текст не змінився: формула лишилась звичайним рядком.
    assert any(c.value == "=1+1 (Лк)" for c in cells)


def test_group_layout_sheet_title_from_bad_group_name_is_sanitized(
    client: TestClient, auth_headers, db: Session, reference
):
    group = db.get(Group, reference["group1"])
    group.name = "КН[1]:A"
    entry = _entry(db, reference)
    db.add(ScheduleGroup(entry_id=entry.id, group_id=reference["group1"]))
    db.commit()

    r = _export(client, auth_headers(perm.SUPER_ADMIN),
                {"semester_id": reference["semester"], "group_ids": [reference["group1"]],
                 "layout": "group"})
    assert r.status_code == 200, r.text
    wb = _open(r.content)
    assert wb.sheetnames == ["КН_1__A"]
    assert wb["КН_1__A"]["A1"].value == "КН[1]:A"


def test_group_layout_duplicate_sheet_titles_get_suffix(
    client: TestClient, auth_headers, db: Session, reference
):
    # "КН:1" і "КН/1" після санітизації дають однакову назву "КН_1" -> другий аркуш із суфіксом.
    db.get(Group, reference["group1"]).name = "КН:1"
    db.add(Group(department_id=reference["department"], name="КН/1"))
    db.commit()
    group_ids = [reference["group1"], db.scalar(select(Group.id).where(Group.name == "КН/1"))]

    r = _export(client, auth_headers(perm.SUPER_ADMIN),
                {"semester_id": reference["semester"], "group_ids": group_ids, "layout": "group"})
    assert r.status_code == 200, r.text
    assert _open(r.content).sheetnames == ["КН_1", "КН_1 (2)"]
