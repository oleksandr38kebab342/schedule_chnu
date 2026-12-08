from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core import permissions
from app.core.database import get_db
from app.core.errors import lessons_in_use_conflict
from app.core.scope import ensure_faculty, ensure_global
from app.models import Department, Faculty
from app.schemas.organization import (
    DeleteImpactRead,
    FacultyCreate,
    FacultyRead,
    FacultyUpdate,
)
from app.services.delete_impact import count_delete_impact, revoke_role_assignments

router = APIRouter(prefix="/faculties", tags=["faculties"])

manage = require_permission(permissions.FACULTY_MANAGE)


def _get_or_404(db: Session, faculty_id: int) -> Faculty:
    faculty = db.get(Faculty, faculty_id)
    if faculty is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Факультет не знайдено")
    return faculty


def _faculty_department_ids(db: Session, faculty_id: int) -> set[int]:
    return set(db.scalars(select(Department.id).where(Department.faculty_id == faculty_id)))


def _plural_departments(count: int) -> str:
    """«кафедру» / «кафедри» / «кафедр» для числа (1, 2-4, 5+ і 11-14)."""
    last_two, last = count % 100, count % 10
    if last == 1 and last_two != 11:
        return "кафедру"
    if last in (2, 3, 4) and last_two not in (12, 13, 14):
        return "кафедри"
    return "кафедр"


def _plural_groups(count: int) -> str:
    """«групу» / «групи» / «груп» для числа."""
    last_two, last = count % 100, count % 10
    if last == 1 and last_two != 11:
        return "групу"
    if last in (2, 3, 4) and last_two not in (12, 13, 14):
        return "групи"
    return "груп"


@router.get("", response_model=list[FacultyRead])
def list_faculties(
    db: Session = Depends(get_db), _=Depends(get_current_user)
) -> list[Faculty]:
    return list(db.scalars(select(Faculty).order_by(Faculty.name)))


@router.get("/{faculty_id}", response_model=FacultyRead)
def get_faculty(
    faculty_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)
) -> Faculty:
    return _get_or_404(db, faculty_id)


@router.get("/{faculty_id}/delete-impact", response_model=DeleteImpactRead)
def faculty_delete_impact(
    faculty_id: int, db: Session = Depends(get_db), actor=Depends(manage)
) -> DeleteImpactRead:
    """Скільки кафедр, груп, підгруп, звʼязків викладачів і занять зачепить видалення."""
    _get_or_404(db, faculty_id)
    ensure_global(actor, permissions.FACULTY_MANAGE)
    return DeleteImpactRead(
        **count_delete_impact(db, _faculty_department_ids(db, faculty_id), set(), {faculty_id})
    )


@router.post("", response_model=FacultyRead, status_code=status.HTTP_201_CREATED)
def create_faculty(
    payload: FacultyCreate, db: Session = Depends(get_db), actor=Depends(manage)
) -> Faculty:
    ensure_global(actor, permissions.FACULTY_MANAGE)
    if db.scalar(select(Faculty).where(Faculty.code == payload.code)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Факультет з кодом {payload.code} вже існує",
        )

    faculty = Faculty(**payload.model_dump())
    db.add(faculty)
    db.commit()
    db.refresh(faculty)
    return faculty


@router.patch("/{faculty_id}", response_model=FacultyRead)
def update_faculty(
    faculty_id: int,
    payload: FacultyUpdate,
    db: Session = Depends(get_db),
    actor=Depends(manage),
) -> Faculty:
    faculty = _get_or_404(db, faculty_id)
    ensure_faculty(actor, permissions.FACULTY_MANAGE, faculty_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(faculty, field, value)
    db.commit()
    db.refresh(faculty)
    return faculty


@router.delete("/{faculty_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_faculty(
    faculty_id: int,
    confirm: bool = Query(default=False),
    db: Session = Depends(get_db),
    actor=Depends(manage),
) -> None:
    faculty = _get_or_404(db, faculty_id)
    ensure_global(actor, permissions.FACULTY_MANAGE)

    # Видалення факультету каскадом знищує його кафедри, групи і звʼязки викладачів.
    # Групи, на які посилаються заняття, RESTRICT-зв'язки в БД не дають видалити —
    # тому заняття блокують видалення (409), а решту підтверджує користувач (confirm=true).
    department_ids = _faculty_department_ids(db, faculty_id)
    impact = count_delete_impact(db, department_ids, set(), {faculty_id})
    if impact["lessons"]:
        raise lessons_in_use_conflict(impact["lessons"], "з групами цього факультету")
    if (impact["departments"] or impact["groups"]) and not confirm:
        parts = [f"{impact['departments']} {_plural_departments(impact['departments'])}"]
        if impact["groups"]:
            parts.append(f"{impact['groups']} {_plural_groups(impact['groups'])}")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Видалення факультету також видалить {' і '.join(parts)}. Підтвердіть дію.",
        )
    # Призначення ролей на факультет і його кафедри втрачають сенс: знімаємо їх.
    revoke_role_assignments(db, {faculty_id}, department_ids)
    db.delete(faculty)
    db.commit()
