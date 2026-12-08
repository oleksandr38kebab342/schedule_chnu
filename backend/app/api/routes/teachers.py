from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core import permissions
from app.core.database import get_db
from app.core.scope import department_ids_in_scope, ensure_departments, scope_for
from app.models import Department, ScheduleTeacher, Teacher, TeacherDepartment
from app.schemas.reference import TeacherCreate, TeacherRead, TeacherUpdate

router = APIRouter(prefix="/teachers", tags=["teachers"])
PERM = permissions.TEACHER_MANAGE
manage = require_permission(PERM)


def _to_read(teacher: Teacher) -> TeacherRead:
    return TeacherRead(
        id=teacher.id,
        first_name=teacher.first_name,
        last_name=teacher.last_name,
        middle_name=teacher.middle_name,
        short_name=teacher.short_name,
        full_name=teacher.full_name,
        degree=teacher.degree,
        position=teacher.position,
        is_active=teacher.is_active,
        department_ids=[link.department_id for link in teacher.department_links],
        primary_department_id=next(
            (link.department_id for link in teacher.department_links if link.is_primary), None
        ),
    )


def _checked_departments(
    db: Session, department_ids: list[int], primary_department_id: int | None
) -> list[int]:
    """Прибирає дублікати й перевіряє, що кафедри існують, а основна — серед них."""
    unique = list(dict.fromkeys(department_ids))
    if primary_department_id is not None and primary_department_id not in unique:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Основна кафедра має бути серед обраних",
        )
    existing = {d for d in db.scalars(select(Department.id).where(Department.id.in_(unique)))}
    missing = set(unique) - existing
    if missing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Кафедри не існують: {sorted(missing)}",
        )
    return unique


def _get_or_404(db: Session, teacher_id: int) -> Teacher:
    teacher = db.get(Teacher, teacher_id)
    if teacher is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Викладача не знайдено")
    return teacher


def _deny(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=message)


def _ensure_links_allowed(db: Session, actor, department_ids: set[int]) -> None:
    """Створення: викладач мусить бути хоча б на одній кафедрі, і всі вони в області.

    Викладач без кафедр не належить жодній області, тож його створює лише глобальна роль.
    """
    if scope_for(actor, PERM).is_global:
        return
    if not department_ids:
        raise _deny("Викладача без кафедри може створити лише адміністратор рівня університету")
    ensure_departments(db, actor, PERM, department_ids)


def _ensure_teacher_in_scope(db: Session, actor, teacher: Teacher, *, require_all: bool) -> None:
    """Викладач у області актора.

    require_all=False (редагування): хоча б одна поточна кафедра викладача в області.
    require_all=True (видалення): усі поточні кафедри викладача в області.
    Викладач без жодної кафедри доступний лише глобальній ролі.
    """
    allowed = department_ids_in_scope(db, scope_for(actor, PERM))
    if allowed is None:
        return
    current = {link.department_id for link in teacher.department_links}
    if not current:
        raise _deny("Викладач без кафедри доступний лише адміністратору рівня університету")
    in_scope = current <= allowed if require_all else bool(current & allowed)
    if not in_scope:
        raise _deny("Викладач поза вашою областю керування")


def _apply_departments(
    db: Session,
    actor,
    teacher: Teacher,
    department_ids: list[int] | None,
    primary_department_id: int | None,
) -> None:
    """Оновлює звʼязки викладача з кафедрами, не чіпаючи кафедр поза областю актора.

    - Звʼязки з кафедрами ПОЗА областю актора зберігаються як є (і прапорець основної),
      навіть якщо payload їх не містить: актор не бачить і не може прибрати чужі кафедри.
    - Додати звʼязок з кафедрою поза областю не можна (403).
    - Звʼязки в області приводяться до списку з payload; основна кафедра може бути
      лише в області або серед збережених звʼязків поза областю.
    - Якщо основна кафедра призначена в області, прапорець «основна» знімається
      зі звʼязків поза областю.
    """
    current = {link.department_id: link for link in teacher.department_links}
    if department_ids is None:
        # Лише зміна основної кафедри: склад звʼязків лишається, змінюємо прапорці.
        if primary_department_id not in current:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Основна кафедра має бути серед обраних",
            )
        requested = list(current)
    else:
        requested = _checked_departments(db, department_ids, primary_department_id)

    allowed = department_ids_in_scope(db, scope_for(actor, PERM))
    if allowed is None:
        outside_links: list[TeacherDepartment] = []
        in_scope_ids = requested
    else:
        ensure_departments(db, actor, PERM, set(requested) - set(current))
        outside_links = [link for d_id, link in current.items() if d_id not in allowed]
        in_scope_ids = [d_id for d_id in requested if d_id in allowed]

    kept: list[TeacherDepartment] = []
    for d_id in in_scope_ids:
        # Існуючий звʼязок оновлюємо на місці: так не конфліктує унікальний індекс.
        link = current[d_id] if d_id in current else TeacherDepartment(department_id=d_id)
        link.is_primary = d_id == primary_department_id
        kept.append(link)

    if primary_department_id is not None and primary_department_id in in_scope_ids:
        for link in outside_links:
            link.is_primary = False

    result = outside_links + kept
    if not result and allowed is not None:
        raise _deny("Викладач має лишатися хоча б на одній кафедрі")
    teacher.department_links = result


@router.get("", response_model=list[TeacherRead])
def list_teachers(
    department_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
) -> list[TeacherRead]:
    teachers = db.scalars(select(Teacher).order_by(Teacher.last_name, Teacher.first_name)).all()
    if department_id is not None:
        teachers = [
            t for t in teachers if any(l.department_id == department_id for l in t.department_links)
        ]
    return [_to_read(t) for t in teachers]


@router.get("/{teacher_id}", response_model=TeacherRead)
def get_teacher(
    teacher_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)
) -> TeacherRead:
    return _to_read(_get_or_404(db, teacher_id))


@router.post("", response_model=TeacherRead, status_code=status.HTTP_201_CREATED)
def create_teacher(
    payload: TeacherCreate, db: Session = Depends(get_db), actor=Depends(manage)
) -> TeacherRead:
    dept_ids = _checked_departments(db, payload.department_ids, payload.primary_department_id)
    _ensure_links_allowed(db, actor, set(dept_ids))

    teacher = Teacher(
        first_name=payload.first_name,
        last_name=payload.last_name,
        middle_name=payload.middle_name,
        short_name=payload.short_name or None,
        degree=payload.degree or None,
        position=payload.position or None,
    )
    teacher.department_links = [
        TeacherDepartment(
            department_id=d, is_primary=(d == payload.primary_department_id)
        )
        for d in dept_ids
    ]
    db.add(teacher)
    db.commit()
    db.refresh(teacher)
    return _to_read(teacher)


@router.patch("/{teacher_id}", response_model=TeacherRead)
def update_teacher(
    teacher_id: int,
    payload: TeacherUpdate,
    db: Session = Depends(get_db),
    actor=Depends(manage),
) -> TeacherRead:
    teacher = _get_or_404(db, teacher_id)
    _ensure_teacher_in_scope(db, actor, teacher, require_all=False)
    data = payload.model_dump(exclude_unset=True)
    department_ids = data.pop("department_ids", None)
    primary_department_id = data.pop("primary_department_id", None)

    for field, value in data.items():
        # Порожні рядки у формі означають «не вказано», а не "".
        if field in {"middle_name", "short_name", "degree", "position"}:
            value = value or None
        setattr(teacher, field, value)

    if department_ids is not None or primary_department_id is not None:
        _apply_departments(db, actor, teacher, department_ids, primary_department_id)

    db.commit()
    db.refresh(teacher)
    return _to_read(teacher)


@router.delete("/{teacher_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_teacher(
    teacher_id: int, db: Session = Depends(get_db), actor=Depends(manage)
) -> None:
    teacher = _get_or_404(db, teacher_id)
    _ensure_teacher_in_scope(db, actor, teacher, require_all=True)
    used_in_schedule = db.scalar(
        select(ScheduleTeacher.id).where(ScheduleTeacher.teacher_id == teacher_id)
    )
    if used_in_schedule is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Викладач використовується у заняттях. Спочатку приберіть його із занять "
                "або деактивуйте — тоді він не показуватиметься у виборі."
            ),
        )
    db.delete(teacher)
    db.commit()
