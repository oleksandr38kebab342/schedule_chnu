from dataclasses import dataclass
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core import permissions
from app.core.database import get_db
from app.models import (
    Building,
    Department,
    Group,
    LessonType,
    PairTime,
    Room,
    Semester,
    ScheduleEntry,
    ScheduleGroup,
    ScheduleStream,
    ScheduleSubgroup,
    StreamGroup,
    Subgroup,
    Subject,
    Teacher,
)
from app.services import audit
from app.services.excel_export import (
    FacultyColumn,
    FacultyLesson,
    Lesson,
    PairSlot,
    build_grid,
    generate_faculty_workbook,
    generate_workbook,
)

router = APIRouter(prefix="/export", tags=["export"])
export_perm = require_permission(permissions.SCHEDULE_EXPORT)

# Скорочення посад для викладачів у клітинці розкладу (ТЗ, паперовий макет).
_POSITION_PREFIX = {
    "професор": "проф.",
    "доцент": "доц.",
    "асистент": "ас.",
    "старший викладач": "ст.викл.",
    "викладач": "викл.",
}


class ExportRequest(BaseModel):
    semester_id: int
    group_ids: list[int] = Field(min_length=1)
    layout: Literal["faculty", "group"] = "faculty"


@dataclass(frozen=True)
class _Refs:
    """Довідники, потрібні для тексту заняття; завантажуються один раз на запит."""

    subjects: dict[int, Subject]
    types: dict[int, LessonType]
    teachers: dict[int, Teacher]
    rooms: dict[int, Room]
    buildings: dict[int, Building]
    subgroups: dict[int, Subgroup]


def _teacher_label(teacher: Teacher) -> str:
    name = teacher.short_name or teacher.full_name
    prefix = _POSITION_PREFIX.get((teacher.position or "").strip().lower(), "")
    return f"{prefix} {name}" if prefix else name


def _lesson_text(entry: ScheduleEntry, refs: _Refs) -> str:
    """Текст клітинки: предмет (тип) [підгрупи] / викладачі / аудиторії."""
    subject = refs.subjects.get(entry.subject_id)
    ltype = refs.types.get(entry.lesson_type_id)
    head = (subject.short_name or subject.name) if subject else f"#{entry.subject_id}"
    if ltype:
        head += f" ({ltype.short_name or ltype.code})"
    subgroup_names = [
        refs.subgroups[l.subgroup_id].name for l in entry.subgroups if l.subgroup_id in refs.subgroups
    ]
    if subgroup_names:
        head += " " + ", ".join(subgroup_names)
    lines = [head]

    teacher_labels = [
        _teacher_label(refs.teachers[l.teacher_id]) for l in entry.teachers if l.teacher_id in refs.teachers
    ]
    if teacher_labels:
        # "; " між викладачами: "," лишаємо всередині підпису (посада, ініціали).
        lines.append("; ".join(teacher_labels))

    room_labels = []
    for link in entry.rooms:
        room = refs.rooms.get(link.room_id)
        if room is None:
            continue
        building = refs.buildings.get(room.building_id)
        code = building.code if building else ""
        room_labels.append(f"к.{code}, а.{room.number}")
    if room_labels:
        # "; " між аудиторіями, щоб не плутати з комою всередині "к.X, а.Y".
        lines.append("; ".join(room_labels))
    return "\n".join(lines)


def _entry_group_links(db: Session, semester_id: int, group_ids: list[int]) -> dict[int, set[int]]:
    """entry_id -> вибрані групи, до яких заняття належить прямо, через підгрупу або через потік.

    Три bulk-запити замість N+1 по групах; результат фільтрується по семестру.
    """
    queries = (
        select(ScheduleGroup.entry_id, ScheduleGroup.group_id)
        .select_from(ScheduleGroup)
        .join(ScheduleEntry, ScheduleEntry.id == ScheduleGroup.entry_id)
        .where(ScheduleEntry.semester_id == semester_id, ScheduleGroup.group_id.in_(group_ids)),
        select(ScheduleSubgroup.entry_id, Subgroup.group_id)
        .select_from(ScheduleSubgroup)
        .join(ScheduleEntry, ScheduleEntry.id == ScheduleSubgroup.entry_id)
        .join(Subgroup, Subgroup.id == ScheduleSubgroup.subgroup_id)
        .where(ScheduleEntry.semester_id == semester_id, Subgroup.group_id.in_(group_ids)),
        select(ScheduleStream.entry_id, StreamGroup.group_id)
        .select_from(ScheduleStream)
        .join(ScheduleEntry, ScheduleEntry.id == ScheduleStream.entry_id)
        .join(StreamGroup, StreamGroup.stream_id == ScheduleStream.stream_id)
        .where(ScheduleEntry.semester_id == semester_id, StreamGroup.group_id.in_(group_ids)),
    )
    links: dict[int, set[int]] = {}
    for stmt in queries:
        for entry_id, group_id in db.execute(stmt).all():
            links.setdefault(entry_id, set()).add(group_id)
    return links


@router.post("")
def export_groups(
    payload: ExportRequest, db: Session = Depends(get_db), user=Depends(export_perm)
) -> Response:
    semester = db.get(Semester, payload.semester_id)
    if semester is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Семестр не знайдено")

    # selected = existing ∩ requested, щоб не експортувати неіснуючі групи.
    requested = list(dict.fromkeys(payload.group_ids))
    groups = {g.id: g for g in db.scalars(select(Group).where(Group.id.in_(requested)))}
    selected = [gid for gid in requested if gid in groups]
    if not selected:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Жодної з указаних груп не існує",
        )

    pair_rows = list(db.scalars(select(PairTime).order_by(PairTime.number)))
    pair_slots = [PairSlot(number=p.number, starts_at=p.starts_at, ends_at=p.ends_at) for p in pair_rows]
    pair_by_id = {p.id: p.number for p in pair_rows}

    refs = _Refs(
        subjects={s.id: s for s in db.scalars(select(Subject))},
        types={t.id: t for t in db.scalars(select(LessonType))},
        teachers={t.id: t for t in db.scalars(select(Teacher))},
        rooms={r.id: r for r in db.scalars(select(Room))},
        buildings={b.id: b for b in db.scalars(select(Building))},
        subgroups={s.id: s for s in db.scalars(select(Subgroup))},
    )
    departments = {d.id: d for d in db.scalars(select(Department))}

    links = _entry_group_links(db, payload.semester_id, selected)
    entries: list[ScheduleEntry] = []
    if links:
        entries = list(
            db.scalars(
                select(ScheduleEntry)
                .where(ScheduleEntry.id.in_(list(links)))
                .order_by(ScheduleEntry.id)
            ).all()
        )
    texts = {e.id: _lesson_text(e, refs) for e in entries}

    entries_by_group: dict[int, list[ScheduleEntry]] = {gid: [] for gid in selected}
    for entry in entries:
        for gid in links.get(entry.id, ()):
            entries_by_group[gid].append(entry)
    total_lessons = sum(len(v) for v in entries_by_group.values())

    if payload.layout == "faculty":
        columns = []
        for gid in selected:
            group = groups[gid]
            dept = departments.get(group.department_id)
            dept_label = (dept.short_name or dept.name) if dept else ""
            columns.append(
                FacultyColumn(group_id=gid, title=group.name, course=group.course, department=dept_label)
            )
        lessons = [
            FacultyLesson(
                group_id=gid,
                day_of_week=e.day_of_week,
                pair_number=pair_by_id.get(e.pair_time_id, 0),
                parity=e.week_parity,
                text=texts[e.id],
            )
            for e in entries
            for gid in sorted(links.get(e.id, ()))
        ]
        title = f"Розклад занять — {semester.name}"
        content = generate_faculty_workbook(title, columns, lessons, pair_slots)
    else:
        sheets = []
        for gid in selected:
            lessons = [
                Lesson(
                    day_of_week=e.day_of_week,
                    pair_number=pair_by_id.get(e.pair_time_id, 0),
                    parity=e.week_parity,
                    text=texts[e.id],
                )
                for e in entries_by_group[gid]
            ]
            sheets.append((groups[gid].name, build_grid(lessons, pair_slots)))
        content = generate_workbook(sheets)

    audit.record(
        db,
        user_id=user.id,
        action="schedule.export",
        entity_type="schedule",
        new_value={"groups": selected, "lessons": total_lessons, "layout": payload.layout},
    )
    db.commit()

    filename = f"rozklad_{payload.semester_id}.xlsx"
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
