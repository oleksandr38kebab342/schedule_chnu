"""Юніт-тести app/core/scope.py: області, підкафедри, матриця видачі ролей."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.core.scope import (
    AccessScope,
    can_grant,
    can_manage_user,
    department_ids_in_scope,
    role_level,
    scope_for,
    user_level,
)
from app.models import Department, Faculty, Role, User, UserRole
from tests.conftest import TEST_PASSWORD_HASH

FACULTY = "faculty"
DEPARTMENT = "department"


@pytest.fixture
def org(db: Session) -> dict[str, int]:
    """F1: D1 → D1A → D1AA (підкафедри); F2: D2, а також D2X, підпорядкована D1 через факультет F2."""
    f1 = Faculty(name="Факультет 1", code="F1")
    f2 = Faculty(name="Факультет 2", code="F2")
    db.add_all([f1, f2])
    db.flush()
    d1 = Department(faculty_id=f1.id, name="Кафедра 1", code="D1")
    d2 = Department(faculty_id=f2.id, name="Кафедра 2", code="D2")
    db.add_all([d1, d2])
    db.flush()
    d1a = Department(faculty_id=f1.id, parent_id=d1.id, name="Підкафедра 1A", code="D1A")
    db.add(d1a)
    db.flush()
    d1aa = Department(faculty_id=f1.id, parent_id=d1a.id, name="Підкафедра 1AA", code="D1AA")
    db.add(d1aa)
    db.flush()
    # Суперечливі дані: підкафедра з іншого факультету під D1AA (перевірка обходу вниз).
    d1aax = Department(faculty_id=f2.id, parent_id=d1aa.id, name="Гілка F2", code="D1AAX")
    db.add(d1aax)
    db.commit()
    return {
        "f1": f1.id,
        "f2": f2.id,
        "d1": d1.id,
        "d2": d2.id,
        "d1a": d1a.id,
        "d1aa": d1aa.id,
        "d1aax": d1aax.id,
    }


def _user(db: Session, email: str, *links: tuple[str, str | None, int | None]) -> User:
    user = User(email=email, full_name=email, password_hash=TEST_PASSWORD_HASH)
    db.add(user)
    db.flush()
    for code, scope_type, scope_id in links:
        role = db.scalar(select(Role).where(Role.code == code))
        assert role is not None
        db.add(UserRole(user_id=user.id, role_id=role.id, scope_type=scope_type, scope_id=scope_id))
    db.commit()
    db.expire_all()
    return user


# ---------- scope_for ----------


def test_scope_for_unions_scopes_of_roles_with_the_permission(db: Session, org) -> None:
    user = _user(
        db,
        "union@chnu.edu.ua",
        (perm.FACULTY_ADMIN, FACULTY, org["f1"]),
        (perm.DEPARTMENT_ADMIN, DEPARTMENT, org["d2"]),
    )
    scope = scope_for(user, perm.USERS_MANAGE)
    assert scope.is_global is False
    assert scope.faculty_ids == frozenset({org["f1"]})
    assert scope.department_ids == frozenset({org["d2"]})


def test_scope_for_ignores_roles_without_the_permission(db: Session, org) -> None:
    user = _user(db, "nousers@chnu.edu.ua", (perm.DISPATCHER, FACULTY, org["f1"]))
    assert scope_for(user, perm.USERS_MANAGE).is_empty
    assert scope_for(user, perm.SCHEDULE_EDIT).faculty_ids == frozenset({org["f1"]})


def test_global_role_gives_global_scope(db: Session, org) -> None:
    chief = _user(db, "chief@chnu.edu.ua", (perm.CHIEF_ADMIN, None, None))
    assert scope_for(chief, perm.USERS_MANAGE).is_global is True

    dispatcher = _user(
        db,
        "disp@chnu.edu.ua",
        (perm.DISPATCHER, None, None),
        (perm.DEPARTMENT_ADMIN, DEPARTMENT, org["d1"]),
    )
    assert scope_for(dispatcher, perm.SCHEDULE_EDIT).is_global is True
    users_scope = scope_for(dispatcher, perm.USERS_MANAGE)
    assert users_scope.is_global is False
    assert users_scope.department_ids == frozenset({org["d1"]})


def test_global_flag_requires_no_scope_id(db: Session, org) -> None:
    """Рядок без типу, але з id — не глобальна роль (fail-closed)."""
    user = _user(db, "broken@chnu.edu.ua", (perm.CHIEF_ADMIN, None, org["f1"]))
    assert scope_for(user, perm.USERS_MANAGE).is_global is False


def test_teacher_without_scope_has_empty_admin_scope(db: Session) -> None:
    user = _user(db, "teach@chnu.edu.ua", (perm.TEACHER, None, None))
    assert scope_for(user, perm.USERS_MANAGE).is_empty


# ---------- department_ids_in_scope ----------


def test_faculty_scope_covers_all_departments_of_the_faculty_and_subdepartments(db: Session, org) -> None:
    scope = AccessScope(faculty_ids=frozenset({org["f1"]}))
    assert department_ids_in_scope(db, scope) == {org["d1"], org["d1a"], org["d1aa"]}


def test_department_scope_covers_itself_and_subdepartments_only(db: Session, org) -> None:
    scope = AccessScope(department_ids=frozenset({org["d1"]}))
    assert department_ids_in_scope(db, scope) == {org["d1"], org["d1a"], org["d1aa"], org["d1aax"]}


def test_subdepartment_scope_does_not_reach_parent(db: Session, org) -> None:
    scope = AccessScope(department_ids=frozenset({org["d1a"]}))
    assert department_ids_in_scope(db, scope) == {org["d1a"], org["d1aa"], org["d1aax"]}


def test_faculty_and_department_scopes_combine(db: Session, org) -> None:
    scope = AccessScope(faculty_ids=frozenset({org["f2"]}), department_ids=frozenset({org["d1a"]}))
    assert department_ids_in_scope(db, scope) == {
        org["d2"],
        org["d1a"],
        org["d1aa"],
        org["d1aax"],
    }


def test_department_scope_walks_past_a_child_already_inside_faculty(db: Session, org) -> None:
    """Гілка від D1 через D1AA (уже в області факультету F1) має дійти до D1AAX з F2."""
    scope = AccessScope(faculty_ids=frozenset({org["f1"]}), department_ids=frozenset({org["d1"]}))
    assert org["d1aax"] in department_ids_in_scope(db, scope)


def test_global_scope_has_no_department_restriction(db: Session, org) -> None:
    assert department_ids_in_scope(db, AccessScope(is_global=True)) is None


def test_empty_scope_has_no_departments(db: Session, org) -> None:
    assert department_ids_in_scope(db, AccessScope()) == set()


# ---------- can_grant: матриця рівнів і областей ----------

# Імена акторів → призначення (код ролі, тип області, ключ org або None).
ACTOR_LINKS: dict[str, list[tuple[str, str | None, str | None]]] = {
    "super": [(perm.SUPER_ADMIN, None, None)],
    "chief": [(perm.CHIEF_ADMIN, None, None)],
    "faculty_f1": [(perm.FACULTY_ADMIN, FACULTY, "f1")],
    "dept_d1": [(perm.DEPARTMENT_ADMIN, DEPARTMENT, "d1")],
    "dispatcher_global": [(perm.DISPATCHER, None, None)],
    "dispatcher_f1": [(perm.DISPATCHER, FACULTY, "f1")],
    "teacher_global": [(perm.TEACHER, None, None)],
    # Два призначення: рівень адміна факультету F1 і область кафедри D2. Не комбінуються.
    "faculty_f1_dept_d2": [(perm.FACULTY_ADMIN, FACULTY, "f1"), (perm.DEPARTMENT_ADMIN, DEPARTMENT, "d2")],
}

# Цілі видачі: імена → призначення.
TARGETS: dict[str, tuple[str, str | None, str | None]] = {
    "chief": (perm.CHIEF_ADMIN, None, None),
    "super": (perm.SUPER_ADMIN, None, None),
    "faculty_f1": (perm.FACULTY_ADMIN, FACULTY, "f1"),
    "faculty_f2": (perm.FACULTY_ADMIN, FACULTY, "f2"),
    "dept_d1": (perm.DEPARTMENT_ADMIN, DEPARTMENT, "d1"),
    "dept_d1a": (perm.DEPARTMENT_ADMIN, DEPARTMENT, "d1a"),
    "dept_d2": (perm.DEPARTMENT_ADMIN, DEPARTMENT, "d2"),
    "dispatcher_global": (perm.DISPATCHER, None, None),
    "dispatcher_f1": (perm.DISPATCHER, FACULTY, "f1"),
    "dispatcher_f2": (perm.DISPATCHER, FACULTY, "f2"),
    "teacher_global": (perm.TEACHER, None, None),
    "teacher_f1": (perm.TEACHER, FACULTY, "f1"),
    "teacher_d1": (perm.TEACHER, DEPARTMENT, "d1"),
    "teacher_d1a": (perm.TEACHER, DEPARTMENT, "d1a"),
    "teacher_d2": (perm.TEACHER, DEPARTMENT, "d2"),
}

ALL_TARGETS = set(TARGETS)

GRANT_MATRIX = [
    ("super", ALL_TARGETS),
    # Головний (80): усе нижче себе, без головного і суперадміна; будь-яка область.
    ("chief", ALL_TARGETS - {"chief", "super"}),
    # Адмін факультету (60): ролі нижче (40, 10) лише в межах F1 і його кафедр.
    (
        "faculty_f1",
        {"dept_d1", "dept_d1a", "dispatcher_f1", "teacher_f1", "teacher_d1", "teacher_d1a"},
    ),
    # Адмін кафедри (40): викладачі лише в межах D1 з підкафедрами.
    ("dept_d1", {"teacher_d1", "teacher_d1a"}),
    # Диспетчер і викладач не мають users.manage, тож не видають нічого.
    ("dispatcher_global", set()),
    ("dispatcher_f1", set()),
    ("teacher_global", set()),
    # F1 (60) дає все нижче в межах F1; D2 (40) дає лише викладачів D2. Адміна кафедри D2
    # видати не можна: рівень з F1 не переноситься на область D2 і навпаки.
    (
        "faculty_f1_dept_d2",
        {"dept_d1", "dept_d1a", "dispatcher_f1", "teacher_f1", "teacher_d1", "teacher_d1a", "teacher_d2"},
    ),
]


def _resolve(org: dict[str, int], spec: tuple[str, str | None, str | None]) -> tuple[str, str | None, int | None]:
    code, scope_type, key = spec
    return code, scope_type, None if key is None else org[key]


@pytest.mark.parametrize("actor_name, granted", GRANT_MATRIX, ids=[name for name, _ in GRANT_MATRIX])
def test_can_grant_matrix(db: Session, org, actor_name: str, granted: set[str]) -> None:
    actor = _user(db, f"{actor_name}@chnu.edu.ua", *(_resolve(org, s) for s in ACTOR_LINKS[actor_name]))
    for target_name, spec in TARGETS.items():
        code, scope_type, scope_id = _resolve(org, spec)
        expected = target_name in granted
        assert can_grant(db, actor, code, scope_type, scope_id) is expected, (
            f"{actor_name} → {target_name}"
        )


def test_custom_role_with_users_manage_grants_nothing(db: Session, org) -> None:
    from app.models import Permission

    manage = db.scalar(select(Permission).where(Permission.code == perm.USERS_MANAGE))
    role = Role(code="tmp_custom", name="Нестандартна", permissions=[manage])
    db.add(role)
    db.flush()
    actor = User(email="custom@chnu.edu.ua", full_name="Кастом", password_hash=TEST_PASSWORD_HASH)
    db.add(actor)
    db.flush()
    db.add(UserRole(user_id=actor.id, role_id=role.id))
    db.commit()
    db.expire_all()

    assert user_level(actor) == 0
    assert can_grant(db, actor, perm.TEACHER, None, None) is False
    assert can_grant(db, actor, perm.TEACHER, FACULTY, org["f1"]) is False


def test_levels_follow_the_hierarchy(db: Session) -> None:
    assert role_level(perm.SUPER_ADMIN) > role_level(perm.CHIEF_ADMIN) > role_level(perm.FACULTY_ADMIN)
    assert role_level(perm.FACULTY_ADMIN) > role_level(perm.DEPARTMENT_ADMIN) == role_level(perm.DISPATCHER)
    assert role_level(perm.DISPATCHER) > role_level(perm.TEACHER) > role_level(perm.STUDENT)


# ---------- can_manage_user ----------


def test_faculty_admin_manages_only_users_whose_roles_it_could_grant(db: Session, org) -> None:
    actor = _user(db, "fac.manage@chnu.edu.ua", (perm.FACULTY_ADMIN, FACULTY, org["f1"]))

    assert can_manage_user(db, actor, _user(db, "m.dept@x", (perm.DEPARTMENT_ADMIN, DEPARTMENT, org["d1a"])))
    assert can_manage_user(
        db,
        actor,
        _user(db, "m.mixed.ok@x", (perm.TEACHER, DEPARTMENT, org["d1"]), (perm.DISPATCHER, FACULTY, org["f1"])),
    )
    # Одна неприпустима роль — весь користувач поза межами.
    assert not can_manage_user(
        db,
        actor,
        _user(db, "m.mixed.bad@x", (perm.TEACHER, DEPARTMENT, org["d1"]), (perm.DISPATCHER, None, None)),
    )
    assert not can_manage_user(db, actor, _user(db, "m.f2@x", (perm.DEPARTMENT_ADMIN, DEPARTMENT, org["d2"])))
    assert not can_manage_user(db, actor, _user(db, "m.chief@x", (perm.CHIEF_ADMIN, None, None)))
    assert not can_manage_user(db, actor, _user(db, "m.peer@x", (perm.FACULTY_ADMIN, FACULTY, org["f1"])))


def test_user_without_roles_is_managed_only_globally(db: Session, org) -> None:
    faculty = _user(db, "fac.empty@chnu.edu.ua", (perm.FACULTY_ADMIN, FACULTY, org["f1"]))
    chief = _user(db, "chief.empty@chnu.edu.ua", (perm.CHIEF_ADMIN, None, None))
    orphan = _user(db, "orphan@chnu.edu.ua")

    assert not can_manage_user(db, faculty, orphan)
    assert can_manage_user(db, chief, orphan)


@pytest.mark.parametrize("actor_name", list(ACTOR_LINKS))
def test_grantable_somewhere_agrees_with_can_grant(db: Session, org, actor_name: str) -> None:
    """Підказка «можна видати» (для списку ролей) узгоджена з can_grant за всіма областями."""
    from app.core.scope import ROLE_ALLOWED_SCOPES, grantable_somewhere

    actor = _user(db, f"{actor_name}.gs@chnu.edu.ua", *(_resolve(org, s) for s in ACTOR_LINKS[actor_name]))
    ids_by_type = {
        None: [None],
        FACULTY: [org["f1"], org["f2"]],
        DEPARTMENT: [org["d1"], org["d1a"], org["d1aa"], org["d1aax"], org["d2"]],
    }
    for role_code, allowed in ROLE_ALLOWED_SCOPES.items():
        expected = any(
            can_grant(db, actor, role_code, scope_type, scope_id)
            for scope_type in allowed
            for scope_id in ids_by_type[scope_type]
        )
        assert grantable_somewhere(actor, role_code, allowed) is expected, f"{actor_name} → {role_code}"
