"""Область дії адміністраторів у довідниках, календарі й аудиті (app/core/scope.py).

Кожен ресурс: що дозволено в області, що заборонено поза нею, і як поводяться
звʼязки, що лежать поза областю (вони мають лишатися недоторканими).
"""

import itertools
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.models import (
    AuditLog,
    Department,
    Faculty,
    Group,
    Parity,
    Role,
    ScheduleEntry,
    ScheduleGroup,
    Stream,
    StreamGroup,
    Subgroup,
    Subject,
    SubjectDepartment,
    Teacher,
    TeacherDepartment,
    User,
    UserRole,
)
from tests.conftest import TEST_PASSWORD, TEST_PASSWORD_HASH

API = "/api/v1"
Grant = tuple[str, str | None, int | None]
_seq = itertools.count(1)


def _make_user(db: Session, grants: tuple[Grant, ...]) -> User:
    n = next(_seq)
    user = User(
        email=f"scope-{n}@chnu.edu.ua",
        full_name=f"Тест області {n}",
        password_hash=TEST_PASSWORD_HASH,
        is_active=True,
    )
    db.add(user)
    db.flush()
    for role_code, scope_type, scope_id in grants:
        role = db.scalar(select(Role).where(Role.code == role_code))
        assert role is not None
        db.add(UserRole(user_id=user.id, role_id=role.id, scope_type=scope_type, scope_id=scope_id))
    db.commit()
    return user


def _login(client: TestClient, user: User) -> dict[str, str]:
    response = client.post(
        f"{API}/auth/login", json={"email": user.email, "password": TEST_PASSWORD}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def scoped(client: TestClient, db: Session) -> Callable[..., dict[str, str]]:
    """Заголовки користувача з однією або кількома ролями: scoped((role, type, id), ...)."""

    def factory(*grants: Grant) -> dict[str, str]:
        return _login(client, _make_user(db, grants))

    return factory


@pytest.fixture
def org(db: Session, reference: dict) -> dict:
    """Два факультети. F1 (з reference: кафедра PZ з групами 121/122) і F2.

    F1: D1 (PZ) → підкафедри D1a (група 131) і D1c (порожня).
    F2: D2 з групою 231.
    Викладачі: t_d1 (лише D1), t_both (D1 основна + D2), t_d2 (лише D2), t_orphan (без кафедр).
    Дисципліни: subj_d1 (D1), subj_d2 (D2), subj_none (без кафедр).
    Потоки: st_f1 (121+122, лише F1), st_mixed (121+231, F1 і F2).
    """
    f1 = reference["faculty"]
    d1 = reference["department"]

    f2 = Faculty(name="Фізичний факультет", code="PHYS")
    db.add(f2)
    db.flush()
    d2 = Department(faculty_id=f2.id, name="Кафедра фізики", code="PHYS-D")
    db.add(d2)
    db.flush()
    d1a = Department(faculty_id=f1, name="Підкафедра ПЗ", code="PZ-SUB", parent_id=d1)
    d1c = Department(faculty_id=f1, name="Порожня підкафедра", code="PZ-EMPTY", parent_id=d1)
    db.add_all([d1a, d1c])
    db.flush()

    g3 = Group(department_id=d2.id, name="231")
    g4 = Group(department_id=d1a.id, name="131")
    db.add_all([g3, g4])
    db.flush()

    subj_d1 = Subject(name="Алгебра", code="ALG")
    subj_d1.department_links = [SubjectDepartment(department_id=d1)]
    subj_d2 = Subject(name="Фізика", code="PH")
    subj_d2.department_links = [SubjectDepartment(department_id=d2.id)]
    subj_none = Subject(name="Загальний курс", code="GEN")
    db.add_all([subj_d1, subj_d2, subj_none])

    t_d1 = Teacher(first_name="Петро", last_name="Петренко")
    t_d1.department_links = [TeacherDepartment(department_id=d1, is_primary=True)]
    t_both = Teacher(first_name="Олена", last_name="Олійник")
    t_both.department_links = [
        TeacherDepartment(department_id=d1, is_primary=True),
        TeacherDepartment(department_id=d2.id, is_primary=False),
    ]
    t_d2 = Teacher(first_name="Марія", last_name="Мельник")
    t_d2.department_links = [TeacherDepartment(department_id=d2.id, is_primary=True)]
    t_orphan = Teacher(first_name="Без", last_name="Кафедри")
    db.add_all([t_d1, t_both, t_d2, t_orphan])

    st_f1 = Stream(name="Потік 121+122")
    st_f1.group_links = [StreamGroup(group_id=reference["group1"]), StreamGroup(group_id=reference["group2"])]
    st_mixed = Stream(name="Потік 121+231")
    st_mixed.group_links = [StreamGroup(group_id=reference["group1"]), StreamGroup(group_id=g3.id)]
    db.add_all([st_f1, st_mixed])
    db.commit()

    return {
        **reference,
        "f1": f1,
        "f2": f2.id,
        "d1": d1,
        "d2": d2.id,
        "d1a": d1a.id,
        "d1c": d1c.id,
        "g1": reference["group1"],
        "g2": reference["group2"],
        "g3": g3.id,
        "g4": g4.id,
        "subj_d1": subj_d1.id,
        "subj_d2": subj_d2.id,
        "subj_none": subj_none.id,
        "t_d1": t_d1.id,
        "t_both": t_both.id,
        "t_d2": t_d2.id,
        "t_orphan": t_orphan.id,
        "st_f1": st_f1.id,
        "st_mixed": st_mixed.id,
    }


@pytest.fixture
def chief(auth_headers) -> dict[str, str]:
    return auth_headers(perm.CHIEF_ADMIN)


def _faculty_admin(scoped, faculty_id: int) -> dict[str, str]:
    return scoped(("faculty_admin", "faculty", faculty_id))


def _department_admin(scoped, department_id: int) -> dict[str, str]:
    return scoped(("department_admin", "department", department_id))


# ---------- Факультети ----------


def test_faculty_admin_can_patch_own_faculty_only(client, scoped, org):
    headers = _faculty_admin(scoped, org["f1"])
    assert client.patch(f"{API}/faculties/{org['f1']}", json={"short_name": "ФМІ"}, headers=headers).status_code == 200
    assert client.patch(f"{API}/faculties/{org['f2']}", json={"short_name": "X"}, headers=headers).status_code == 403


def test_faculty_admin_cannot_create_or_delete_faculties(client, scoped, org):
    headers = _faculty_admin(scoped, org["f1"])
    created = client.post(
        f"{API}/faculties", json={"name": "Новий", "code": "NEW"}, headers=headers
    )
    assert created.status_code == 403
    assert client.delete(f"{API}/faculties/{org['f2']}", headers=headers).status_code == 403
    assert client.delete(f"{API}/faculties/{org['f1']}", headers=headers).status_code == 403


# ---------- Кафедри ----------


def test_faculty_admin_creates_departments_only_in_own_faculty(client, scoped, org):
    headers = _faculty_admin(scoped, org["f1"])
    own = client.post(
        f"{API}/departments", json={"faculty_id": org["f1"], "name": "Нова", "code": "NEW1"}, headers=headers
    )
    assert own.status_code == 201, own.text
    other = client.post(
        f"{API}/departments", json={"faculty_id": org["f2"], "name": "Чужа", "code": "NEW2"}, headers=headers
    )
    assert other.status_code == 403


def test_faculty_admin_edits_departments_of_own_faculty_only(client, scoped, org):
    headers = _faculty_admin(scoped, org["f1"])
    assert client.patch(f"{API}/departments/{org['d1a']}", json={"name": "Перейменована"}, headers=headers).status_code == 200
    assert client.patch(f"{API}/departments/{org['d2']}", json={"name": "Чужа"}, headers=headers).status_code == 403
    # Переносити свою кафедру на чужий факультет не можна (нове місце поза областю).
    moved = client.patch(f"{API}/departments/{org['d1']}", json={"faculty_id": org["f2"]}, headers=headers)
    assert moved.status_code == 403


def test_department_admin_patches_own_subtree_only(client, scoped, org):
    headers = _department_admin(scoped, org["d1"])
    assert client.patch(f"{API}/departments/{org['d1']}", json={"name": "ПЗ оновлено"}, headers=headers).status_code == 200
    assert client.patch(f"{API}/departments/{org['d1a']}", json={"name": "Підкафедра"}, headers=headers).status_code == 200
    assert client.patch(f"{API}/departments/{org['d2']}", json={"name": "Чужа"}, headers=headers).status_code == 403


def test_department_admin_cannot_move_subdepartment_out_of_subtree(client, scoped, org):
    headers = _department_admin(scoped, org["d1"])
    to_top = client.patch(f"{API}/departments/{org['d1a']}", json={"parent_id": None}, headers=headers)
    assert to_top.status_code == 403
    to_other_faculty = client.patch(
        f"{API}/departments/{org['d1a']}", json={"faculty_id": org["f2"]}, headers=headers
    )
    assert to_other_faculty.status_code == 403
    to_foreign = client.patch(f"{API}/departments/{org['d1a']}", json={"parent_id": org["d2"]}, headers=headers)
    assert to_foreign.status_code == 403


def test_department_admin_creates_only_subdepartments_in_subtree(client, scoped, org):
    headers = _department_admin(scoped, org["d1"])
    top_level = client.post(
        f"{API}/departments", json={"faculty_id": org["f1"], "name": "Корінь", "code": "ROOT"}, headers=headers
    )
    assert top_level.status_code == 403
    sub = client.post(
        f"{API}/departments",
        json={"faculty_id": org["f1"], "name": "Нова підкафедра", "code": "SUB-NEW", "parent_id": org["d1"]},
        headers=headers,
    )
    assert sub.status_code == 201, sub.text
    under_foreign = client.post(
        f"{API}/departments",
        json={"faculty_id": org["f2"], "name": "Чужа", "code": "FOREIGN", "parent_id": org["d2"]},
        headers=headers,
    )
    assert under_foreign.status_code == 403


def test_department_admin_cannot_delete_own_root_department(client, scoped, org):
    headers = _department_admin(scoped, org["d1"])
    assert client.delete(f"{API}/departments/{org['d1']}", headers=headers).status_code == 403
    # Порожню підкафедру в межах піддерева видаляти можна.
    assert client.delete(f"{API}/departments/{org['d1c']}", headers=headers).status_code == 204
    # Підкафедра з групою в області, але заблокована бізнес-правилом (не scope).
    assert client.delete(f"{API}/departments/{org['d1a']}", headers=headers).status_code == 409
    assert client.delete(f"{API}/departments/{org['d2']}", headers=headers).status_code == 403


def test_department_cannot_become_its_own_descendant(client, chief, org):
    response = client.patch(
        f"{API}/departments/{org['d1']}", json={"parent_id": org["d1a"]}, headers=chief
    )
    assert response.status_code == 422
    assert "підкафедр" in response.json()["detail"]


def test_department_delete_impact_counts_and_scope(client, scoped, chief, org, db):
    db.add(Subgroup(group_id=org["g1"], name="121-1"))
    db.commit()

    faculty_admin = _faculty_admin(scoped, org["f1"])
    impact = client.get(f"{API}/departments/{org['d1']}/delete-impact", headers=faculty_admin)
    assert impact.status_code == 200, impact.text
    # D1 + прямі підкафедри D1a, D1c; групи 121, 122; підгрупа 121-1; викладачі t_d1, t_both.
    assert impact.json() == {
        "departments": 3, "groups": 2, "subgroups": 1, "teachers": 2, "lessons": 0, "role_assignments": 0,
    }

    leaf = client.get(f"{API}/departments/{org['d1a']}/delete-impact", headers=faculty_admin)
    assert leaf.json() == {
        "departments": 1, "groups": 1, "subgroups": 0, "teachers": 0, "lessons": 0, "role_assignments": 0,
    }

    dept_admin = _department_admin(scoped, org["d1"])
    assert client.get(f"{API}/departments/{org['d1']}/delete-impact", headers=dept_admin).status_code == 403
    assert client.get(f"{API}/departments/{org['d1a']}/delete-impact", headers=dept_admin).status_code == 200
    assert client.get(f"{API}/departments/{org['d2']}/delete-impact", headers=faculty_admin).status_code == 403


# ---------- Групи і підгрупи ----------


def test_faculty_admin_creates_groups_only_in_own_faculty(client, scoped, org):
    headers = _faculty_admin(scoped, org["f1"])
    own = client.post(f"{API}/groups", json={"department_id": org["d1"], "name": "141"}, headers=headers)
    assert own.status_code == 201, own.text
    foreign = client.post(f"{API}/groups", json={"department_id": org["d2"], "name": "241"}, headers=headers)
    assert foreign.status_code == 403


def test_group_update_checks_old_and_new_department(client, scoped, org):
    headers = _faculty_admin(scoped, org["f1"])
    assert client.patch(f"{API}/groups/{org['g3']}", json={"course": 2}, headers=headers).status_code == 403
    move_out = client.patch(f"{API}/groups/{org['g1']}", json={"department_id": org["d2"]}, headers=headers)
    assert move_out.status_code == 403
    # g1 входить до st_mixed разом із групою F2: перенос зміщує чужий потік, тож заборонено.
    move_mixed = client.patch(f"{API}/groups/{org['g1']}", json={"department_id": org["d1a"]}, headers=headers)
    assert move_mixed.status_code == 403
    move_inside = client.patch(f"{API}/groups/{org['g2']}", json={"department_id": org["d1a"]}, headers=headers)
    assert move_inside.status_code == 200, move_inside.text


def test_group_delete_and_subgroup_follow_group_department(client, scoped, org):
    headers = _faculty_admin(scoped, org["f1"])
    assert client.delete(f"{API}/groups/{org['g3']}", headers=headers).status_code == 403
    assert client.post(
        f"{API}/groups/{org['g3']}/subgroups", json={"name": "231-1"}, headers=headers
    ).status_code == 403
    assert client.delete(f"{API}/groups/{org['g2']}", headers=headers).status_code == 204


def test_department_admin_adds_subgroup_only_to_own_groups(client, scoped, org):
    headers = _department_admin(scoped, org["d1"])
    own = client.post(f"{API}/groups/{org['g1']}/subgroups", json={"name": "121-1"}, headers=headers)
    assert own.status_code == 201, own.text
    foreign = client.post(f"{API}/groups/{org['g3']}/subgroups", json={"name": "231-1"}, headers=headers)
    assert foreign.status_code == 403


# ---------- Викладачі ----------


def test_department_admin_edits_teacher_of_own_department_only(client, scoped, org):
    headers = _department_admin(scoped, org["d1"])
    assert client.patch(f"{API}/teachers/{org['t_d1']}", json={"position": "доцент"}, headers=headers).status_code == 200
    assert client.patch(f"{API}/teachers/{org['t_d2']}", json={"position": "доцент"}, headers=headers).status_code == 403


def test_teacher_update_keeps_link_outside_scope(client, scoped, org):
    headers = _department_admin(scoped, org["d1"])
    # Payload без D2 і з основною D1: звʼязок із D2 має лишитися недоторканим.
    response = client.patch(
        f"{API}/teachers/{org['t_both']}",
        json={"department_ids": [org["d1"]], "primary_department_id": org["d1"]},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert sorted(body["department_ids"]) == sorted([org["d1"], org["d2"]])
    assert body["primary_department_id"] == org["d1"]


def test_teacher_update_moves_primary_into_scope_and_clears_outside_flag(client, scoped, org, db):
    headers = _department_admin(scoped, org["d1"])
    # Основна була на D2 (поза областю); актор робить основною D1 — прапорець D2 знімається.
    teacher = db.get(Teacher, org["t_both"])
    for link in teacher.department_links:
        link.is_primary = link.department_id == org["d2"]
    db.commit()
    response = client.patch(
        f"{API}/teachers/{org['t_both']}",
        json={"department_ids": [org["d1"]], "primary_department_id": org["d1"]},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["primary_department_id"] == org["d1"]
    assert sorted(response.json()["department_ids"]) == sorted([org["d1"], org["d2"]])


def test_department_admin_cannot_add_department_outside_scope(client, scoped, org):
    headers = _department_admin(scoped, org["d1"])
    add_foreign = client.patch(
        f"{API}/teachers/{org['t_d1']}",
        json={"department_ids": [org["d1"], org["d2"]], "primary_department_id": org["d1"]},
        headers=headers,
    )
    assert add_foreign.status_code == 403
    # Звʼязок не змінився.
    assert client.get(f"{API}/teachers/{org['t_d1']}", headers=headers).json()["department_ids"] == [org["d1"]]


def test_teacher_cannot_be_left_without_department_by_scoped_admin(client, scoped, org):
    headers = _department_admin(scoped, org["d1"])
    response = client.patch(f"{API}/teachers/{org['t_d1']}", json={"department_ids": []}, headers=headers)
    assert response.status_code == 403


def test_department_admin_creates_teacher_only_in_own_departments(client, scoped, org):
    headers = _department_admin(scoped, org["d1"])
    own = client.post(
        f"{API}/teachers",
        json={"first_name": "Іван", "last_name": "Новий", "department_ids": [org["d1"]]},
        headers=headers,
    )
    assert own.status_code == 201, own.text
    foreign = client.post(
        f"{API}/teachers",
        json={"first_name": "Іван", "last_name": "Чужий", "department_ids": [org["d2"]]},
        headers=headers,
    )
    assert foreign.status_code == 403
    no_department = client.post(
        f"{API}/teachers", json={"first_name": "Іван", "last_name": "Нічийний"}, headers=headers
    )
    assert no_department.status_code == 403


def test_teacher_delete_needs_all_departments_in_scope(client, scoped, chief, org):
    headers = _department_admin(scoped, org["d1"])
    assert client.delete(f"{API}/teachers/{org['t_both']}", headers=headers).status_code == 403
    assert client.delete(f"{API}/teachers/{org['t_d2']}", headers=headers).status_code == 403
    assert client.delete(f"{API}/teachers/{org['t_orphan']}", headers=headers).status_code == 403
    assert client.delete(f"{API}/teachers/{org['t_d1']}", headers=headers).status_code == 204
    assert client.delete(f"{API}/teachers/{org['t_orphan']}", headers=chief).status_code == 204


# ---------- Дисципліни і типи занять ----------


def test_department_admin_creates_subjects_in_own_departments_only(client, scoped, org):
    headers = _department_admin(scoped, org["d1"])
    own = client.post(
        f"{API}/subjects",
        json={"name": "Лінійна алгебра", "code": "LA", "department_ids": [org["d1"]]},
        headers=headers,
    )
    assert own.status_code == 201, own.text
    foreign = client.post(
        f"{API}/subjects",
        json={"name": "Оптика", "code": "OPT", "department_ids": [org["d2"]]},
        headers=headers,
    )
    assert foreign.status_code == 403
    assert client.post(
        f"{API}/subjects", json={"name": "Без кафедри", "code": "NODEP"}, headers=headers
    ).status_code == 403


def test_subject_delete_needs_all_departments_in_scope(client, scoped, chief, org):
    headers = _department_admin(scoped, org["d1"])
    assert client.delete(f"{API}/subjects/{org['subj_d2']}", headers=headers).status_code == 403
    assert client.delete(f"{API}/subjects/{org['subj_none']}", headers=headers).status_code == 403
    assert client.delete(f"{API}/subjects/{org['subj_d1']}", headers=headers).status_code == 204
    assert client.delete(f"{API}/subjects/{org['subj_none']}", headers=chief).status_code == 204


def test_lesson_type_is_global_only(client, scoped, chief, org):
    payload = {"code": "SEM", "name": "Семінар", "short_name": "Сем"}
    assert client.post(f"{API}/lesson-types", json=payload, headers=_department_admin(scoped, org["d1"])).status_code == 403
    assert client.post(f"{API}/lesson-types", json=payload, headers=_faculty_admin(scoped, org["f1"])).status_code == 403
    assert client.post(f"{API}/lesson-types", json=payload, headers=chief).status_code == 201


# ---------- Потоки ----------


def test_faculty_admin_creates_streams_inside_faculty_only(client, scoped, org):
    headers = _faculty_admin(scoped, org["f1"])
    own = client.post(
        f"{API}/streams", json={"name": "Потік 131", "group_ids": [org["g4"]]}, headers=headers
    )
    assert own.status_code == 201, own.text
    cross = client.post(
        f"{API}/streams", json={"name": "Змішаний", "group_ids": [org["g1"], org["g3"]]}, headers=headers
    )
    assert cross.status_code == 403
    assert client.post(f"{API}/streams", json={"name": "Порожній", "group_ids": []}, headers=headers).status_code == 403


def test_stream_delete_needs_all_groups_in_scope(client, scoped, org):
    headers = _faculty_admin(scoped, org["f1"])
    assert client.delete(f"{API}/streams/{org['st_mixed']}", headers=headers).status_code == 403
    assert client.delete(f"{API}/streams/{org['st_f1']}", headers=headers).status_code == 204


# ---------- Аудиторії, пари, календар (лише глобальна область) ----------


def test_faculty_admin_cannot_change_rooms_or_pair_times(client, scoped, chief, org):
    headers = _faculty_admin(scoped, org["f1"])
    assert client.post(
        f"{API}/buildings", json={"name": "Другий", "code": "B"}, headers=headers
    ).status_code == 403
    assert client.post(
        f"{API}/rooms", json={"building_id": org["building"], "number": "Б.101"}, headers=headers
    ).status_code == 403
    assert client.delete(f"{API}/rooms/{org['room']}", headers=headers).status_code == 403
    assert client.post(
        f"{API}/times", json={"number": 9, "starts_at": "18:00", "ends_at": "19:20"}, headers=headers
    ).status_code == 403
    assert client.patch(
        f"{API}/times/{org['pair1']}", json={"ends_at": "09:30"}, headers=headers
    ).status_code == 403


def test_chief_admin_changes_rooms_and_pair_times(client, chief, org):
    assert client.post(
        f"{API}/rooms", json={"building_id": org["building"], "number": "А.110"}, headers=chief
    ).status_code == 201
    assert client.patch(
        f"{API}/times/{org['pair1']}", json={"ends_at": "09:30"}, headers=chief
    ).status_code == 200


def test_faculty_admin_cannot_change_calendar(client, scoped, chief, org):
    headers = _faculty_admin(scoped, org["f1"])
    assert client.post(
        f"{API}/academic-years",
        json={"name": "2030/2031", "starts_on": "2030-09-01", "ends_on": "2031-06-30"},
        headers=headers,
    ).status_code == 403
    assert client.patch(
        f"{API}/semesters/{org['semester']}", json={"end_date": "2025-12-20"}, headers=headers
    ).status_code == 403
    assert client.post(f"{API}/semesters/{org['semester']}/generate-weeks", headers=headers).status_code == 403
    exception = {"date_from": "2025-10-14", "date_to": "2025-10-14", "kind": "HOLIDAY", "description": "Свято"}
    assert client.post(
        f"{API}/semesters/{org['semester']}/exceptions", json=exception, headers=headers
    ).status_code == 403
    # Читання календаря лишається відкритим для будь-якого авторизованого.
    assert client.get(f"{API}/semesters/{org['semester']}/weeks", headers=headers).status_code == 200


def test_chief_admin_changes_calendar(client, chief, org):
    exception = {"date_from": "2025-10-14", "date_to": "2025-10-14", "kind": "HOLIDAY", "description": "Свято"}
    assert client.post(
        f"{API}/semesters/{org['semester']}/exceptions", json=exception, headers=chief
    ).status_code == 201


# ---------- Видалення факультету: попередження і підтвердження ----------


def test_faculty_delete_impact_counts_everything_it_removes(client, chief, org, db):
    db.add(Subgroup(group_id=org["g1"], name="121-1"))
    db.commit()
    response = client.get(f"{API}/faculties/{org['f1']}/delete-impact", headers=chief)
    assert response.status_code == 200, response.text
    # Кафедри D1, D1a, D1c; групи 121, 122, 131; підгрупа 121-1; звʼязки t_d1, t_both.
    assert response.json() == {
        "departments": 3, "groups": 3, "subgroups": 1, "teachers": 2, "lessons": 0, "role_assignments": 0,
    }


def test_faculty_delete_without_confirm_returns_409_with_counts(client, chief, org):
    response = client.delete(f"{API}/faculties/{org['f1']}", headers=chief)
    assert response.status_code == 409, response.text
    assert response.json()["detail"] == (
        "Видалення факультету також видалить 3 кафедри і 3 групи. Підтвердіть дію."
    )
    # Без підтвердження факультет і його кафедри лишаються.
    assert client.get(f"{API}/faculties/{org['f1']}", headers=chief).status_code == 200


def test_faculty_delete_with_confirm_removes_faculty(client, chief, org):
    response = client.delete(f"{API}/faculties/{org['f1']}?confirm=true", headers=chief)
    assert response.status_code == 204, response.text
    assert client.get(f"{API}/faculties/{org['f1']}", headers=chief).status_code == 404


def test_faculty_delete_with_lessons_is_blocked_even_with_confirm(client, chief, org, db):
    entry = ScheduleEntry(
        semester_id=org["semester"],
        subject_id=org["subject"],
        lesson_type_id=org["lesson_type"],
        pair_time_id=org["pair1"],
        day_of_week=1,
        week_parity=Parity.ODD,
    )
    db.add(entry)
    db.flush()
    db.add(ScheduleGroup(entry_id=entry.id, group_id=org["g2"]))
    db.commit()

    impact = client.get(f"{API}/faculties/{org['f1']}/delete-impact", headers=chief).json()
    assert impact["lessons"] == 1
    response = client.delete(f"{API}/faculties/{org['f1']}?confirm=true", headers=chief)
    assert response.status_code == 409
    assert "пов'язано 1 заняття розкладу" in response.json()["detail"]


def test_faculty_without_departments_deletes_without_confirm(client, chief, org):
    response = client.post(f"{API}/faculties", json={"name": "Порожній", "code": "EMPTY"}, headers=chief)
    assert response.status_code == 201
    faculty_id = response.json()["id"]
    assert client.delete(f"{API}/faculties/{faculty_id}", headers=chief).status_code == 204


# ---------- Журнал аудиту ----------


@pytest.fixture
def audit_world(db: Session, org: dict) -> dict:
    """Користувачі з різними областями і записи журналу від їхнього імені."""
    users = {
        "f1_admin": _make_user(db, (("faculty_admin", "faculty", org["f1"]),)),
        "d1_admin": _make_user(db, (("department_admin", "department", org["d1"]),)),
        "d1a_admin": _make_user(db, (("department_admin", "department", org["d1a"]),)),
        "f1_dispatcher": _make_user(db, (("dispatcher", "faculty", org["f1"]),)),
        "f2_admin": _make_user(db, (("faculty_admin", "faculty", org["f2"]),)),
        "d2_admin": _make_user(db, (("department_admin", "department", org["d2"]),)),
        "chief": _make_user(db, (("chief_admin", None, None),)),
    }
    entries = {name: user.id for name, user in users.items()}
    entries["system"] = None
    for idx, (name, user_id) in enumerate(entries.items(), start=1):
        db.add(
            AuditLog(
                user_id=user_id,
                action="test.scope",
                entity_type="group",
                entity_id=idx,
                new_value={"who": name},
            )
        )
    db.commit()
    return {"users": users, "entity": {name: idx for idx, name in enumerate(entries, start=1)}}


def _visible_entities(client: TestClient, headers: dict[str, str]) -> set[int]:
    response = client.get(f"{API}/audit", params={"action": "test.scope", "limit": 100}, headers=headers)
    assert response.status_code == 200, response.text
    return {row["entity_id"] for row in response.json()}


def test_faculty_admin_sees_audit_of_own_faculty_users_only(client, scoped, audit_world, org):
    visible = _visible_entities(client, _login(client, audit_world["users"]["f1_admin"]))
    expected = {
        "f1_admin",  # сам актор
        "d1_admin",  # кафедра D1 належить факультету F1
        "d1a_admin",  # підкафедра D1a
        "f1_dispatcher",  # роль факультету F1
    }
    assert visible == {audit_world["entity"][name] for name in expected}


def test_global_admin_sees_everything_including_system(client, audit_world):
    visible = _visible_entities(client, _login(client, audit_world["users"]["chief"]))
    assert visible == set(audit_world["entity"].values())


def test_audit_list_requires_audit_permission(client, scoped, org):
    headers = _department_admin(scoped, org["d1"])
    assert client.get(f"{API}/audit", headers=headers).status_code == 403


def test_audit_filter_by_entity_still_scoped(db, client, audit_world, org):
    headers = _login(client, audit_world["users"]["f1_admin"])
    response = client.get(
        f"{API}/audit", params={"entity_type": "group", "entity_id": audit_world["entity"]["f2_admin"]}, headers=headers
    )
    assert response.status_code == 200
    assert response.json() == []
