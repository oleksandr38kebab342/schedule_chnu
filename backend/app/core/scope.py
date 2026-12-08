"""Область дії ролей: університет → факультет → кафедра (ТЗ, розділи 3-4).

Право (permission) відповідає на питання «що можна робити», область — «з чим».
Користувач може мати кілька ролей із різними областями, тому область завжди
рахується для конкретного права: обʼєднання областей усіх ролей, що це право
дають. Роль без scope (super_admin, chief_admin, глобальний диспетчер) діє на
весь університет.

Правила належності ресурсів:
- кафедра належить факультету; область кафедри охоплює й її підкафедри;
- група — своїй кафедрі;
- викладач і дисципліна — кафедрам зі звʼязків (у межах, якщо хоч одна кафедра
  в області; змінювати звʼязки можна лише з кафедрами своєї області);
- заняття — усім групам, яких воно стосується (напряму, через підгрупу, через
  потік); редагувати можна, лише якщо ВСІ ці групи в області;
- аудиторії, корпуси, пари, календар, типи занять — спільні для університету,
  тому їх змінює лише глобальна область.
"""

from dataclasses import dataclass, field

from fastapi import HTTPException, status
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.core import permissions
from app.models import (
    Department,
    Group,
    ScheduleEntry,
    StreamGroup,
    Subgroup,
    User,
)

SCOPE_FACULTY = "faculty"
SCOPE_DEPARTMENT = "department"
SCOPE_TYPES = (SCOPE_FACULTY, SCOPE_DEPARTMENT)

# Рівні ієрархії: роль можна видати лише строго нижчого рівня за власну
# (суперадміністратор — виняток, він видає будь-яку, зокрема й свою).
ROLE_LEVELS: dict[str, int] = {
    permissions.SUPER_ADMIN: 100,
    permissions.CHIEF_ADMIN: 80,
    permissions.FACULTY_ADMIN: 60,
    permissions.DEPARTMENT_ADMIN: 40,
    permissions.DISPATCHER: 40,
    permissions.TEACHER: 10,
    permissions.STUDENT: 0,
}

# Які області допустимі для ролі. None у множині — глобальна роль (без scope).
ROLE_ALLOWED_SCOPES: dict[str, set[str | None]] = {
    permissions.SUPER_ADMIN: {None},
    permissions.CHIEF_ADMIN: {None},
    permissions.FACULTY_ADMIN: {SCOPE_FACULTY},
    permissions.DEPARTMENT_ADMIN: {SCOPE_DEPARTMENT},
    permissions.DISPATCHER: {None, SCOPE_FACULTY},
    permissions.TEACHER: {None, SCOPE_FACULTY, SCOPE_DEPARTMENT},
    permissions.STUDENT: {None},
}

_FORBIDDEN = status.HTTP_403_FORBIDDEN


@dataclass(frozen=True)
class AccessScope:
    """Межі, у яких користувач може застосувати певне право."""

    is_global: bool = False
    faculty_ids: frozenset[int] = field(default_factory=frozenset)
    department_ids: frozenset[int] = field(default_factory=frozenset)

    @property
    def is_empty(self) -> bool:
        return not (self.is_global or self.faculty_ids or self.department_ids)


def scope_for(user: User, permission: str) -> AccessScope:
    """Обʼєднана область усіх ролей користувача, що дають `permission`."""
    is_global = False
    faculties: set[int] = set()
    departments: set[int] = set()
    for link in user.role_links:
        if permission not in {p.code for p in link.role.permissions}:
            continue
        if link.scope_type is None:
            # Глобальна роль — лише без scope_id; рядок із scope_id без типу не дає нічого.
            is_global = is_global or link.scope_id is None
        elif link.scope_type == SCOPE_FACULTY and link.scope_id is not None:
            faculties.add(link.scope_id)
        elif link.scope_type == SCOPE_DEPARTMENT and link.scope_id is not None:
            departments.add(link.scope_id)
    return AccessScope(is_global, frozenset(faculties), frozenset(departments))


_TREE_KEY = "scope.department_tree"


def _department_tree(db: Session) -> dict[int, tuple[int, int | None]]:
    """id кафедри → (faculty_id, parent_id).

    Дерево читаємо один раз на сесію (на запит API): без кешу GET /users робив би
    запит на кожного користувача. Кеш скидається при будь-якому flush, commit чи
    rollback сесії, тож створення, перенесення й видалення кафедр одразу видно.
    """
    tree = db.info.get(_TREE_KEY)
    if tree is None:
        tree = {
            d_id: (faculty_id, parent_id)
            for d_id, faculty_id, parent_id in db.execute(
                select(Department.id, Department.faculty_id, Department.parent_id)
            )
        }
        db.info[_TREE_KEY] = tree
    return tree


def _drop_tree_cache(session: Session, *_args: object) -> None:
    session.info.pop(_TREE_KEY, None)


for _hook in ("after_flush", "after_commit", "after_soft_rollback"):
    event.listen(Session, _hook, _drop_tree_cache)


def department_ids_in_scope(db: Session, scope: AccessScope) -> set[int] | None:
    """Усі кафедри області (з підкафедрами). None — без обмежень (глобально)."""
    if scope.is_global:
        return None
    tree = _department_tree(db)
    result = {d for d, (faculty_id, _) in tree.items() if faculty_id in scope.faculty_ids}
    # Підкафедри: повний обхід вниз від явно заданих кафедр. Не можна відсікати гілку,
    # щойно її вершина потрапила в область через факультет: нижчі рівні могли б випасти.
    seen: set[int] = set()
    frontier = {d for d in scope.department_ids if d in tree}
    while frontier:
        seen |= frontier
        frontier = {d for d, (_, parent) in tree.items() if parent in frontier} - seen
    return result | seen


def faculty_ids_in_scope(scope: AccessScope) -> set[int] | None:
    """Факультети, якими область керує ЦІЛКОМ (кафедральна область — ні)."""
    return None if scope.is_global else set(scope.faculty_ids)


def covers_departments(db: Session, scope: AccessScope, department_ids: set[int]) -> bool:
    allowed = department_ids_in_scope(db, scope)
    return allowed is None or department_ids <= allowed


def group_department_ids(db: Session, group_ids: set[int]) -> set[int]:
    if not group_ids:
        return set()
    return set(db.scalars(select(Group.department_id).where(Group.id.in_(group_ids))))


def entry_group_ids(db: Session, entry: ScheduleEntry) -> set[int]:
    """Групи, яких стосується заняття: напряму, через підгрупи і через потоки."""
    groups = {link.group_id for link in entry.groups}
    subgroup_ids = {link.subgroup_id for link in entry.subgroups}
    if subgroup_ids:
        groups |= set(db.scalars(select(Subgroup.group_id).where(Subgroup.id.in_(subgroup_ids))))
    stream_ids = {link.stream_id for link in entry.streams}
    if stream_ids:
        groups |= set(
            db.scalars(select(StreamGroup.group_id).where(StreamGroup.stream_id.in_(stream_ids)))
        )
    return groups


# ---------- перевірки, що кидають 403 ----------


def _deny(message: str) -> HTTPException:
    return HTTPException(status_code=_FORBIDDEN, detail=message)


def ensure_global(user: User, permission: str) -> None:
    """Ресурси всього університету (аудиторії, календар, пари, факультети)."""
    if not scope_for(user, permission).is_global:
        raise _deny("Дія доступна лише адміністраторам рівня університету")


def ensure_faculty(user: User, permission: str, faculty_id: int) -> None:
    scope = scope_for(user, permission)
    if not (scope.is_global or faculty_id in scope.faculty_ids):
        raise _deny("Факультет поза вашою областю керування")


def ensure_departments(
    db: Session, user: User, permission: str, department_ids: set[int]
) -> None:
    if not covers_departments(db, scope_for(user, permission), department_ids):
        raise _deny("Кафедра поза вашою областю керування")


def ensure_groups(db: Session, user: User, permission: str, group_ids: set[int]) -> None:
    ensure_departments(db, user, permission, group_department_ids(db, group_ids))


def ensure_entry(db: Session, user: User, permission: str, entry: ScheduleEntry) -> None:
    """Заняття можна змінювати, лише якщо ВСІ його групи в області.

    Заняття без груп (рідкісний випадок) — лише для глобальної області.
    """
    scope = scope_for(user, permission)
    if scope.is_global:
        return
    groups = entry_group_ids(db, entry)
    if not groups:
        raise _deny("Заняття без груп змінює лише адміністратор рівня університету")
    if not covers_departments(db, scope, group_department_ids(db, groups)):
        raise _deny("Заняття стосується груп поза вашою областю керування")


# ---------- ієрархія при видачі ролей ----------


def role_level(code: str) -> int:
    return ROLE_LEVELS.get(code, 0)


def user_level(user: User) -> int:
    return max((role_level(link.role.code) for link in user.role_links), default=0)


def _scope_contains(
    db: Session, outer: AccessScope, scope_type: str | None, scope_id: int | None
) -> bool:
    """Чи лежить область (scope_type, scope_id) всередині області `outer`."""
    if outer.is_global:
        return True
    if scope_type is None:
        return False  # глобальну роль видає лише глобальна область
    if scope_type == SCOPE_FACULTY:
        return scope_id in outer.faculty_ids
    if scope_type == SCOPE_DEPARTMENT and scope_id is not None:
        allowed = department_ids_in_scope(db, outer)
        return allowed is not None and scope_id in allowed
    return False


def _manage_links(actor: User) -> list:
    """Призначення actor, чия роль дає users.manage: кожне діє лише у своїй області."""
    return [
        link
        for link in actor.role_links
        if permissions.USERS_MANAGE in {p.code for p in link.role.permissions}
    ]


def _link_scope(link) -> AccessScope:
    """Область одного призначення (не обʼєднана з іншими ролями користувача)."""
    if link.scope_type is None:
        return AccessScope(is_global=link.scope_id is None)
    if link.scope_id is None:
        return AccessScope()
    if link.scope_type == SCOPE_FACULTY:
        return AccessScope(faculty_ids=frozenset({link.scope_id}))
    if link.scope_type == SCOPE_DEPARTMENT:
        return AccessScope(department_ids=frozenset({link.scope_id}))
    return AccessScope()


def can_grant(
    db: Session,
    actor: User,
    role_code: str,
    scope_type: str | None,
    scope_id: int | None,
) -> bool:
    """Чи може `actor` видати (або забрати) роль з цією областю.

    Дозволено, якщо ОДНЕ призначення actor одночасно: дає users.manage, має роль
    строго вищого рівня за видану і його власна область містить цільову. Рівень однієї
    ролі й область іншої не комбінуються.
    """
    if permissions.SUPER_ADMIN in {link.role.code for link in actor.role_links}:
        return True
    target_level = role_level(role_code)
    return any(
        role_level(link.role.code) > target_level
        and _scope_contains(db, _link_scope(link), scope_type, scope_id)
        for link in _manage_links(actor)
    )


def can_manage_user(db: Session, actor: User, target: User) -> bool:
    """Редагувати користувача можна, лише якщо кожну його роль actor міг би видати.

    Користувача без ролей веде лише глобальна область керування користувачами.
    """
    if not target.role_links:
        return scope_for(actor, permissions.USERS_MANAGE).is_global
    return all(
        can_grant(db, actor, link.role.code, link.scope_type, link.scope_id)
        for link in target.role_links
    )


def _link_can_grant_somewhere(link, allowed: set[str | None]) -> bool:
    """Чи дає це призначення змогу видати роль хоча б в одній із областей `allowed`."""
    if link.scope_type is None:
        return link.scope_id is None and bool(allowed)
    if link.scope_id is None:
        return False
    if link.scope_type == SCOPE_FACULTY:
        return bool(allowed & {SCOPE_FACULTY, SCOPE_DEPARTMENT})
    if link.scope_type == SCOPE_DEPARTMENT:
        return SCOPE_DEPARTMENT in allowed
    return False


def grantable_somewhere(actor: User, role_code: str, allowed: set[str | None]) -> bool:
    """Чи може actor видати роль `role_code` хоча б в одній області з `allowed` (для UI)."""
    if permissions.SUPER_ADMIN in {link.role.code for link in actor.role_links}:
        return True
    target_level = role_level(role_code)
    return any(
        role_level(link.role.code) > target_level and _link_can_grant_somewhere(link, allowed)
        for link in _manage_links(actor)
    )
