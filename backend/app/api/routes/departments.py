from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core import permissions
from app.core.database import get_db
from app.core.scope import (
    department_ids_in_scope,
    ensure_departments,
    scope_for,
)
from app.models import Department, Faculty, Group, TeacherDepartment
from app.schemas.organization import (
    DeleteImpactRead,
    DepartmentCreate,
    DepartmentRead,
    DepartmentUpdate,
)
from app.services.delete_impact import count_delete_impact, revoke_role_assignments

router = APIRouter(prefix="/departments", tags=["departments"])

PERM = permissions.DEPARTMENT_MANAGE
manage = require_permission(PERM)


def _get_or_404(db: Session, department_id: int) -> Department:
    department = db.get(Department, department_id)
    if department is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Кафедру не знайдено")
    return department


def _deny(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=message)


def _ensure_department_in_scope(db: Session, actor, department: Department) -> None:
    """Кафедра (старе місце) має бути в області керування актора."""
    ensure_departments(db, actor, PERM, {department.id})


def _ensure_location(db: Session, actor, faculty_id: int, parent_id: int | None) -> None:
    """Нове місце кафедри (факультет + батько) має бути в області актора.

    Факультетний адміністратор може ставити кафедру будь-куди на свій факультет.
    Кафедральний — лише підкафедрою всередині своєї гілки (батько в області),
    без переходу на інший факультет і без кореневих кафедр.
    """
    scope = scope_for(actor, PERM)
    if scope.is_global:
        return
    if parent_id is None:
        if faculty_id not in scope.faculty_ids:
            raise _deny("Факультет поза вашою областю керування")
        return
    parent = db.get(Department, parent_id)
    if parent is not None and parent.faculty_id != faculty_id:
        raise _deny("Підкафедра має належати тому самому факультету, що й батьківська кафедра")
    ensure_departments(db, actor, PERM, {parent_id})


def _ensure_can_delete(db: Session, actor, department: Department) -> None:
    """Видалити кафедру може актор, що керує нею, але не власну кореневу кафедру.

    Адміністратор кафедри видаляє лише свої підкафедри; саму свою кафедру (і
    кафедри «на її рівні») видаляє адміністратор факультету.
    """
    scope = scope_for(actor, PERM)
    if scope.is_global:
        return
    allowed = department_ids_in_scope(db, scope) or set()
    if department.id not in allowed:
        raise _deny("Кафедра поза вашою областю керування")
    if department.id in scope.department_ids:
        raise _deny("Адміністратор кафедри не може видалити власну кафедру")


def _descendant_ids(db: Session, department_id: int) -> set[int]:
    """Усі підкафедри (на будь-яку глибину) кафедри department_id."""
    children: dict[int, list[int]] = {}
    for d_id, parent_id in db.execute(select(Department.id, Department.parent_id)):
        if parent_id is not None:
            children.setdefault(parent_id, []).append(d_id)
    result: set[int] = set()
    frontier = list(children.get(department_id, []))
    while frontier:
        current = frontier.pop()
        if current not in result:
            result.add(current)
            frontier.extend(children.get(current, []))
    return result


@router.get("", response_model=list[DepartmentRead])
def list_departments(
    faculty_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
) -> list[Department]:
    stmt = select(Department).order_by(Department.name)
    if faculty_id is not None:
        stmt = stmt.where(Department.faculty_id == faculty_id)
    return list(db.scalars(stmt))


@router.get("/{department_id}", response_model=DepartmentRead)
def get_department(
    department_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)
) -> Department:
    return _get_or_404(db, department_id)


@router.get("/{department_id}/delete-impact", response_model=DeleteImpactRead)
def department_delete_impact(
    department_id: int, db: Session = Depends(get_db), actor=Depends(manage)
) -> DeleteImpactRead:
    """Наслідки видалення: сама кафедра і прямі підкафедри (відвʼязуються), групи,
    підгрупи, звʼязки викладачів і заняття цієї кафедри."""
    department = _get_or_404(db, department_id)
    _ensure_can_delete(db, actor, department)
    children = set(db.scalars(select(Department.id).where(Department.parent_id == department_id)))
    return DeleteImpactRead(
        **count_delete_impact(db, {department_id}, children)
    )


@router.post("", response_model=DepartmentRead, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreate, db: Session = Depends(get_db), actor=Depends(manage)
) -> Department:
    if db.get(Faculty, payload.faculty_id) is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Факультет {payload.faculty_id} не існує",
        )
    if payload.parent_id is not None and db.get(Department, payload.parent_id) is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Батьківська кафедра {payload.parent_id} не існує",
        )
    _ensure_location(db, actor, payload.faculty_id, payload.parent_id)
    if db.scalar(select(Department).where(Department.code == payload.code)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Кафедра з кодом {payload.code} вже існує",
        )

    department = Department(**payload.model_dump())
    db.add(department)
    db.commit()
    db.refresh(department)
    return department


@router.patch("/{department_id}", response_model=DepartmentRead)
def update_department(
    department_id: int,
    payload: DepartmentUpdate,
    db: Session = Depends(get_db),
    actor=Depends(manage),
) -> Department:
    department = _get_or_404(db, department_id)
    _ensure_department_in_scope(db, actor, department)
    data = payload.model_dump(exclude_unset=True)

    if "faculty_id" in data and db.get(Faculty, data["faculty_id"]) is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Факультет {data['faculty_id']} не існує",
        )
    if "code" in data:
        duplicate = db.scalar(
            select(Department).where(
                Department.code == data["code"], Department.id != department_id
            )
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Кафедра з кодом {data['code']} вже існує",
            )
    new_parent_id = data.get("parent_id")
    if new_parent_id == department_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Кафедра не може бути власним батьківським підрозділом",
        )
    if new_parent_id is not None:
        if db.get(Department, new_parent_id) is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Батьківська кафедра {new_parent_id} не існує",
            )
        if new_parent_id in _descendant_ids(db, department_id):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Кафедра не може бути підпорядкована власній підкафедрі",
            )

    # Перенесення (зміна факультету або батька) перевіряємо і для старого, і для нового місця:
    # старе вже перевірено вище, тут — нове. Зміна полів без переносу області не виходить.
    new_faculty_id = data.get("faculty_id", department.faculty_id)
    target_parent_id = data["parent_id"] if "parent_id" in data else department.parent_id
    if new_faculty_id != department.faculty_id or target_parent_id != department.parent_id:
        _ensure_location(db, actor, new_faculty_id, target_parent_id)

    # Факультет разом із кафедрою переїжджає і вся її гілка: підкафедри на старому
    # факультеті мають бути в області актора (як і сама кафедра), інакше перенос заборонено.
    moves_faculty = new_faculty_id != department.faculty_id
    descendants = _descendant_ids(db, department_id) if moves_faculty else set()
    if descendants:
        ensure_departments(db, actor, PERM, descendants)

    for field, value in data.items():
        setattr(department, field, value)
    if moves_faculty and descendants:
        for descendant in db.scalars(select(Department).where(Department.id.in_(descendants))):
            descendant.faculty_id = new_faculty_id
    db.commit()
    db.refresh(department)
    return department


@router.delete("/{department_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_department(
    department_id: int, db: Session = Depends(get_db), actor=Depends(manage)
) -> None:
    department = _get_or_404(db, department_id)
    _ensure_can_delete(db, actor, department)
    has_teachers = db.scalar(
        select(TeacherDepartment.id).where(TeacherDepartment.department_id == department_id)
    )
    has_groups = db.scalar(select(Group.id).where(Group.department_id == department_id))
    if has_teachers is not None or has_groups is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "До кафедри привʼязані викладачі або групи. Спочатку перепризначте їх "
                "або деактивуйте кафедру."
            ),
        )
    # Підкафедри лишаються (їх parent_id обнулить БД), тож їхні призначення не чіпаємо:
    # область зникає лише в самої видаленої кафедри.
    revoke_role_assignments(db, set(), {department_id})
    db.delete(department)
    db.commit()
