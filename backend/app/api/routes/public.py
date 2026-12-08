"""Публічний перегляд розкладу — те, що відкривають студент і викладач.

Ці ендпоінти лише читають опублікований розклад і не потребують входу
(поки `PUBLIC_SCHEDULE_ENABLED` увімкнено). Усе, що змінює дані, лишається в
захищених роутерах із перевіркою прав на backend.
"""

import functools
import json
from collections.abc import Callable
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models import (
    Building,
    Department,
    Faculty,
    Group,
    LessonType,
    PairTime,
    Room,
    Semester,
    Subgroup,
    Teacher,
    natural_key,
    normalize_room_code,
)
from app.schemas.view import (
    CalendarInfo,
    DayView,
    GroupOption,
    LessonTypeOption,
    PairTimeOption,
    RoomOption,
    SubgroupOption,
    TeacherOption,
    WeekView,
)
from app.services import cache
from app.services import calendar as calendar_service
from app.services import schedule_view
from app.services.schedule_view import Target, TargetKind

router = APIRouter(prefix="/public", tags=["public"])


def public_access() -> None:
    """Вимикач публічного доступу: з ним розклад закривається за входом."""
    if not settings.public_schedule_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Публічний перегляд розкладу вимкнено адміністратором",
        )


public = Depends(public_access)


def _today() -> date:
    """Сьогодні для запитів без параметра date (окремою функцією — щоб тести могли підмінити)."""
    return date.today()


class _RawJSONResponse(JSONResponse):
    """JSONResponse, що віддає вже серіалізований рядок (з кешу без повторного dumps)."""

    def render(self, content: Any) -> bytes:
        if isinstance(content, str):
            return content.encode("utf-8")
        return super().render(content)


@functools.lru_cache(maxsize=None)
def _adapter(response_model: Any) -> TypeAdapter:
    return TypeAdapter(response_model)


def _render_json(response_model: Any, value: Any) -> str:
    """Серіалізує результат так само, як FastAPI серіалізує response_model."""
    adapter = _adapter(response_model)
    payload = adapter.validate_python(value, from_attributes=True)
    data = adapter.dump_python(payload, mode="json", by_alias=True)
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _cache_params(request: Request, date_sensitive: bool) -> list[tuple[str, str]]:
    """Query-параметри для ключа кешу; без date відповідь залежить від сьогодні."""
    params = list(request.query_params.multi_items())
    if date_sensitive and not request.query_params.get("date"):
        params.append(("_today", _today().isoformat()))
    return params


def cached_json(
    request: Request,
    response_model: Any,
    produce: Callable[[], Any],
    *,
    ttl: int,
    date_sensitive: bool = False,
) -> Response:
    """Спільна обгортка для всіх публічних GET-відповідей.

    Версію читаємо ДО обчислення: якщо зміна вже закомічена, її bump гарантовано
    видно, а результат під старою версією стає недосяжним. Помилки (HTTPException)
    пробрасуються й не кешуються. Якщо Redis недоступний, відповідь
    рахується напряму з БД.
    """
    headers = {"Cache-Control": f"public, max-age={settings.public_http_max_age}"}
    version = cache.current_version()
    if version is None:
        body = _render_json(response_model, produce())
    else:
        key = cache.public_key(version, request.url.path, _cache_params(request, date_sensitive))
        body = cache.get_or_compute(
            key, ttl, lambda: _render_json(response_model, produce())
        )
    return _RawJSONResponse(content=body, headers=headers)


# ---------- довідники для фільтрів ----------

REFERENCE_TTL = settings.public_cache_ttl_reference


def _build_groups(db: Session, search: str | None, faculty_id: int | None) -> list[GroupOption]:
    departments = {d.id: d for d in db.scalars(select(Department))}
    faculties = {f.id: f for f in db.scalars(select(Faculty))}

    options: list[GroupOption] = []
    for group in db.scalars(select(Group).where(Group.is_active.is_(True))):
        department = departments.get(group.department_id)
        faculty = faculties.get(department.faculty_id) if department else None
        if faculty_id is not None and (faculty is None or faculty.id != faculty_id):
            continue
        if search and search.strip().lower() not in group.name.lower():
            continue
        options.append(
            GroupOption(
                id=group.id,
                name=group.name,
                course=group.course,
                department_id=department.id if department else None,
                department_name=department.name if department else None,
                faculty_id=faculty.id if faculty else None,
                faculty_name=faculty.name if faculty else None,
                faculty_short_name=faculty.short_name if faculty else None,
            )
        )
    # КН-1, КН-2, КН-10 — природний порядок, а не лексикографічний.
    return sorted(options, key=lambda o: natural_key(o.name))


@router.get("/groups", response_model=list[GroupOption])
def list_groups(
    request: Request,
    search: str | None = Query(default=None),
    faculty_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    _=public,
) -> Response:
    return cached_json(
        request,
        list[GroupOption],
        lambda: _build_groups(db, search, faculty_id),
        ttl=REFERENCE_TTL,
    )


def _build_subgroups(db: Session, group_id: int) -> list[Subgroup]:
    if db.get(Group, group_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Групу не знайдено")
    subgroups = list(db.scalars(select(Subgroup).where(Subgroup.group_id == group_id)))
    return sorted(subgroups, key=lambda s: natural_key(s.name))


@router.get("/groups/{group_id}/subgroups", response_model=list[SubgroupOption])
def list_subgroups(
    group_id: int, request: Request, db: Session = Depends(get_db), _=public
) -> Response:
    return cached_json(
        request,
        list[SubgroupOption],
        lambda: _build_subgroups(db, group_id),
        ttl=REFERENCE_TTL,
    )


def _build_teachers(db: Session, search: str | None) -> list[TeacherOption]:
    needle = (search or "").strip().lower()
    options: list[TeacherOption] = []
    for teacher in db.scalars(
        select(Teacher)
        .where(Teacher.is_active.is_(True))
        .order_by(Teacher.last_name, Teacher.first_name)
    ):
        if needle and needle not in teacher.full_name.lower():
            continue
        options.append(
            TeacherOption(
                id=teacher.id,
                full_name=teacher.full_name,
                short_name=teacher.short_name or teacher.full_name,
                degree=teacher.degree,
                position=teacher.position,
                department_names=[
                    link.department.name for link in teacher.department_links if link.department
                ],
            )
        )
    return options


@router.get("/teachers", response_model=list[TeacherOption])
def list_teachers(
    request: Request,
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _=public,
) -> Response:
    return cached_json(
        request, list[TeacherOption], lambda: _build_teachers(db, search), ttl=REFERENCE_TTL
    )


def _build_rooms(db: Session, search: str | None) -> list[RoomOption]:
    buildings = {b.id: b for b in db.scalars(select(Building))}
    needle = normalize_room_code(search) if search else None

    options: list[RoomOption] = []
    for room in db.scalars(select(Room).where(Room.is_active.is_(True))):
        if needle:
            keys = {room.normalized} | {a.normalized for a in room.aliases}
            if not any(needle in key for key in keys):
                continue
        building = buildings.get(room.building_id)
        options.append(
            RoomOption(
                id=room.id,
                number=room.number,
                building_id=room.building_id,
                building_code=building.code if building else "",
                building_name=building.name if building else "",
                floor=room.floor,
                capacity=room.capacity,
            )
        )
    return sorted(options, key=lambda o: (o.building_code, natural_key(o.number)))


@router.get("/rooms", response_model=list[RoomOption])
def list_rooms(
    request: Request,
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _=public,
) -> Response:
    return cached_json(
        request, list[RoomOption], lambda: _build_rooms(db, search), ttl=REFERENCE_TTL
    )


@router.get("/lesson-types", response_model=list[LessonTypeOption])
def list_lesson_types(request: Request, db: Session = Depends(get_db), _=public) -> Response:
    return cached_json(
        request,
        list[LessonTypeOption],
        lambda: list(db.scalars(select(LessonType).order_by(LessonType.code))),
        ttl=REFERENCE_TTL,
    )


@router.get("/times", response_model=list[PairTimeOption])
def list_times(request: Request, db: Session = Depends(get_db), _=public) -> Response:
    return cached_json(
        request,
        list[PairTimeOption],
        lambda: list(db.scalars(select(PairTime).order_by(PairTime.number))),
        ttl=REFERENCE_TTL,
    )


# ---------- календар ----------


def _build_calendar(db: Session, day: date | None, semester_id: int | None) -> CalendarInfo:
    target_day = day or _today()
    semester = (
        db.get(Semester, semester_id)
        if semester_id is not None
        else schedule_view.current_semester(db, target_day)
    )
    if semester is None:
        return CalendarInfo(
            day=target_day,
            semester_id=None,
            semester_name=None,
            semester_start=None,
            semester_end=None,
            week_number=None,
            parity=None,
            week_starts_on=None,
            week_ends_on=None,
            is_working=False,
            closed_reason="Навчальний семестр не налаштовано",
        )

    week = calendar_service.week_for_date(semester, target_day)
    is_working, closed_reason = schedule_view.day_state(db, semester, target_day)
    return CalendarInfo(
        day=target_day,
        semester_id=semester.id,
        semester_name=semester.name,
        semester_start=semester.start_date,
        semester_end=semester.end_date,
        week_number=week.number if week else None,
        parity=week.parity if week else None,
        week_starts_on=week.starts_on if week else None,
        week_ends_on=week.ends_on if week else None,
        is_working=is_working and week is not None,
        closed_reason=closed_reason
        or (None if week else "Дата поза межами семестру"),
    )


@router.get("/calendar", response_model=CalendarInfo)
def calendar_info(
    request: Request,
    day: date | None = Query(default=None, alias="date"),
    semester_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    _=public,
) -> Response:
    """Семестр, номер навчального тижня і парність для дати (типово — сьогодні)."""
    return cached_json(
        request,
        CalendarInfo,
        lambda: _build_calendar(db, day, semester_id),
        ttl=settings.public_cache_ttl_calendar,
        date_sensitive=True,
    )


# ---------- розклад ----------

SCHEDULE_TTL = settings.public_cache_ttl_schedule


def _target_or_404(db: Session, kind: TargetKind, target_id: int) -> Target:
    model, message = {
        TargetKind.GROUP: (Group, "Групу не знайдено"),
        TargetKind.TEACHER: (Teacher, "Викладача не знайдено"),
        TargetKind.ROOM: (Room, "Аудиторію не знайдено"),
    }[kind]
    if db.get(model, target_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=message)
    return Target(kind=kind, id=target_id)


def _build_day(
    db: Session,
    kind: TargetKind,
    target_id: int,
    day: date | None,
    semester_id: int | None,
    subgroup_id: int | None = None,
) -> DayView:
    target = _target_or_404(db, kind, target_id)
    return DayView.model_validate(
        schedule_view.day_view(
            db,
            target=target,
            day=day or _today(),
            semester_id=semester_id,
            subgroup_id=subgroup_id,
        )
    )


def _build_week(
    db: Session,
    kind: TargetKind,
    target_id: int,
    day: date | None,
    semester_id: int | None,
    subgroup_id: int | None = None,
) -> WeekView:
    target = _target_or_404(db, kind, target_id)
    return WeekView.model_validate(
        schedule_view.week_view(
            db,
            target=target,
            day=day or _today(),
            semester_id=semester_id,
            subgroup_id=subgroup_id,
        )
    )


@router.get("/schedule/group/{group_id}/day", response_model=DayView)
def group_day(
    group_id: int,
    request: Request,
    day: date | None = Query(default=None, alias="date"),
    semester_id: int | None = Query(default=None),
    subgroup_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    _=public,
) -> Response:
    return cached_json(
        request,
        DayView,
        lambda: _build_day(db, TargetKind.GROUP, group_id, day, semester_id, subgroup_id),
        ttl=SCHEDULE_TTL,
        date_sensitive=True,
    )


@router.get("/schedule/group/{group_id}/week", response_model=WeekView)
def group_week(
    group_id: int,
    request: Request,
    day: date | None = Query(default=None, alias="date"),
    semester_id: int | None = Query(default=None),
    subgroup_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    _=public,
) -> Response:
    return cached_json(
        request,
        WeekView,
        lambda: _build_week(db, TargetKind.GROUP, group_id, day, semester_id, subgroup_id),
        ttl=SCHEDULE_TTL,
        date_sensitive=True,
    )


@router.get("/schedule/teacher/{teacher_id}/day", response_model=DayView)
def teacher_day(
    teacher_id: int,
    request: Request,
    day: date | None = Query(default=None, alias="date"),
    semester_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    _=public,
) -> Response:
    return cached_json(
        request,
        DayView,
        lambda: _build_day(db, TargetKind.TEACHER, teacher_id, day, semester_id),
        ttl=SCHEDULE_TTL,
        date_sensitive=True,
    )


@router.get("/schedule/teacher/{teacher_id}/week", response_model=WeekView)
def teacher_week(
    teacher_id: int,
    request: Request,
    day: date | None = Query(default=None, alias="date"),
    semester_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    _=public,
) -> Response:
    return cached_json(
        request,
        WeekView,
        lambda: _build_week(db, TargetKind.TEACHER, teacher_id, day, semester_id),
        ttl=SCHEDULE_TTL,
        date_sensitive=True,
    )


@router.get("/schedule/room/{room_id}/day", response_model=DayView)
def room_day(
    room_id: int,
    request: Request,
    day: date | None = Query(default=None, alias="date"),
    semester_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    _=public,
) -> Response:
    return cached_json(
        request,
        DayView,
        lambda: _build_day(db, TargetKind.ROOM, room_id, day, semester_id),
        ttl=SCHEDULE_TTL,
        date_sensitive=True,
    )


@router.get("/schedule/room/{room_id}/week", response_model=WeekView)
def room_week(
    room_id: int,
    request: Request,
    day: date | None = Query(default=None, alias="date"),
    semester_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    _=public,
) -> Response:
    return cached_json(
        request,
        WeekView,
        lambda: _build_week(db, TargetKind.ROOM, room_id, day, semester_id),
        ttl=SCHEDULE_TTL,
        date_sensitive=True,
    )
