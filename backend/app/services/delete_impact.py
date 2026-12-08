"""Підрахунок наслідків видалення факультету чи кафедри (для попередження в UI).

Використовується і в ендпоінтах `/delete-impact`, і в самому видаленні факультету,
тож цифри в попередженні й перевірка при видаленні спираються на одну логіку.

Призначення ролей (user_roles) посилаються на факультет чи кафедру через scope_id
без зовнішнього ключа, тому при видаленні їх треба прибрати явно: `revoke_role_assignments`.
"""

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.scope import SCOPE_DEPARTMENT, SCOPE_FACULTY
from app.models import (
    Group,
    ScheduleGroup,
    ScheduleSubgroup,
    Subgroup,
    TeacherDepartment,
    User,
    UserRole,
)


def _assignments_in_scope(faculty_ids: set[int], department_ids: set[int]):
    """Умова на user_roles: призначення на факультети або кафедри з наборів."""
    clauses = []
    if faculty_ids:
        clauses.append(and_(UserRole.scope_type == SCOPE_FACULTY, UserRole.scope_id.in_(faculty_ids)))
    if department_ids:
        clauses.append(
            and_(UserRole.scope_type == SCOPE_DEPARTMENT, UserRole.scope_id.in_(department_ids))
        )
    return or_(*clauses) if clauses else None


def count_role_assignments(
    db: Session, faculty_ids: set[int], department_ids: set[int]
) -> int:
    condition = _assignments_in_scope(faculty_ids, department_ids)
    if condition is None:
        return 0
    return db.scalar(select(func.count(UserRole.id)).where(condition)) or 0


def revoke_role_assignments(
    db: Session, faculty_ids: set[int], department_ids: set[int]
) -> int:
    """Знімає призначення на видалені факультети й кафедри; власникам піднімає token_version.

    Звʼязки знімаються через колекцію User.role_links (delete-orphan), тож і сесія,
    і БД бачать однаковий стан. Повертає кількість знятих призначень.
    """
    condition = _assignments_in_scope(faculty_ids, department_ids)
    if condition is None:
        return 0
    user_ids = set(db.scalars(select(UserRole.user_id).where(condition)))
    removed = 0
    for user in db.scalars(select(User).where(User.id.in_(user_ids))):
        stale = [
            link
            for link in user.role_links
            if (link.scope_type == SCOPE_FACULTY and link.scope_id in faculty_ids)
            or (link.scope_type == SCOPE_DEPARTMENT and link.scope_id in department_ids)
        ]
        if not stale:
            continue
        user.role_links = [link for link in user.role_links if link not in stale]
        user.token_version += 1
        removed += len(stale)
    return removed


def count_delete_impact(
    db: Session,
    department_ids: set[int],
    detached_department_ids: set[int],
    faculty_ids: set[int] | None = None,
) -> dict[str, int]:
    """Рахує наслідки видалення кафедр `department_ids` разом із їхніми групами.

    detached_department_ids — кафедри, що не видаляються, а лише втрачають батька
    (прямі підкафедри видаленої кафедри); вони додаються до лічильника departments.
    faculty_ids — факультети, що видаляються (лише для призначень ролей).
    """
    dept_list = list(department_ids)
    group_ids: list[int] = []
    subgroups = 0
    teachers = 0
    lessons = 0

    if dept_list:
        group_ids = list(db.scalars(select(Group.id).where(Group.department_id.in_(dept_list))))
        teachers = db.scalar(
            select(func.count(TeacherDepartment.id)).where(
                TeacherDepartment.department_id.in_(dept_list)
            )
        ) or 0

    if group_ids:
        subgroups = db.scalar(
            select(func.count(Subgroup.id)).where(Subgroup.group_id.in_(group_ids))
        ) or 0
        direct = select(ScheduleGroup.entry_id).where(ScheduleGroup.group_id.in_(group_ids))
        via_subgroup = (
            select(ScheduleSubgroup.entry_id)
            .join(Subgroup, Subgroup.id == ScheduleSubgroup.subgroup_id)
            .where(Subgroup.group_id.in_(group_ids))
        )
        lessons = len(set(db.scalars(direct.union(via_subgroup)).all()))

    return {
        "departments": len(dept_list) + len(detached_department_ids),
        "groups": len(group_ids),
        "subgroups": subgroups,
        "teachers": teachers,
        "lessons": lessons,
        "role_assignments": count_role_assignments(db, faculty_ids or set(), set(dept_list)),
    }
