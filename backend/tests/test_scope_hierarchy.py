"""Ієрархія і цілісність областей: призначення ролей, видалення, перенос, журнал, запити.

Сценарії з рев'ю безпеки: ролі не комбінуються між призначеннями, призначення на
видалений підрозділ знімаються, журнал не розкриває дій вищого рівня, перенос кафедри
переносить гілку, потік не змінюють через одну групу, GET /users не росте з кількістю запитів.
"""

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.models import AuditLog, Department, Faculty, Group, Stream, User, UserRole
from tests.test_scope_routes import (  # noqa: F401  (фікстури org/scoped/chief)
    API,
    _faculty_admin,
    _login,
    _make_user,
    chief,
    org,
    scoped,
)


def _links_of(db: Session, user_id: int) -> list[tuple[str, str | None, int | None]]:
    db.expire_all()
    user = db.get(User, user_id)
    return sorted((link.role.code, link.scope_type, link.scope_id) for link in user.role_links)


# ---------- 2. Призначення не комбінують рівень і область ----------


def test_faculty_admin_and_department_admin_do_not_combine(client, scoped, org):
    """Рівень адміна факультету (60) з областю кафедри D2 не дає видати роль на D2."""
    headers = scoped(("faculty_admin", "faculty", org["f1"]), ("department_admin", "department", org["d2"]))

    def body(email: str, scope_id: int) -> dict:
        return {
            "email": email,
            "full_name": "Комбінований",
            "password": "Passw0rd!xx",
            "assignments": [{"role": "department_admin", "scope_type": "department", "scope_id": scope_id}],
        }

    denied = client.post(f"{API}/users", json=body("combo-d2@chnu.edu.ua", org["d2"]), headers=headers)
    assert denied.status_code == 403, denied.text

    allowed = client.post(f"{API}/users", json=body("combo-d1@chnu.edu.ua", org["d1"]), headers=headers)
    assert allowed.status_code == 201, allowed.text


def test_faculty_admin_and_department_admin_do_not_manage_each_other_outside_scope(db, client, scoped, org):
    actor_headers = scoped(("faculty_admin", "faculty", org["f1"]), ("department_admin", "department", org["d2"]))
    target = _make_user(db, (("department_admin", "department", org["d2"]),))

    # Чужу роль D2 видати не можна, тож і редагувати такого користувача — теж.
    response = client.patch(f"{API}/users/{target.id}", json={"full_name": "Змінено"}, headers=actor_headers)
    assert response.status_code == 403, response.text


# ---------- 4. Журнал: дії вищого рівня не виходять назовні ----------


def test_audit_hides_actions_of_superior_user_with_inner_role(db, client, scoped, org):
    """Головний адмін, що також викладач D1, — не керований для адміна F1, його дії не видно."""
    boss = _make_user(db, (("chief_admin", None, None), ("teacher", "department", org["d1"])))
    peer = _make_user(db, (("teacher", "department", org["d1"]),))
    db.add_all(
        [
            AuditLog(user_id=boss.id, action="test.hier", entity_type="group", entity_id=101),
            AuditLog(user_id=peer.id, action="test.hier", entity_type="group", entity_id=102),
        ]
    )
    db.commit()

    headers = scoped(("faculty_admin", "faculty", org["f1"]))
    response = client.get(f"{API}/audit", params={"action": "test.hier"}, headers=headers)
    assert response.status_code == 200, response.text
    assert {row["entity_id"] for row in response.json()} == {102}


def test_audit_viewer_sees_own_records_and_manageable_users(db, client, org):
    viewer = _make_user(db, (("faculty_admin", "faculty", org["f1"]),))
    headers = _login(client, viewer)
    db.add_all(
        [
            AuditLog(user_id=viewer.id, action="test.hier", entity_type="group", entity_id=201),
            AuditLog(user_id=None, action="test.hier", entity_type="group", entity_id=202),
        ]
    )
    db.commit()

    response = client.get(f"{API}/audit", params={"action": "test.hier"}, headers=headers)
    assert response.status_code == 200, response.text
    visible = {row["entity_id"] for row in response.json()}
    assert 201 in visible
    assert 202 not in visible  # системні записи бачить лише глобальна область


# ---------- 1. Призначення на видалені підрозділи знімаються ----------


def test_faculty_delete_removes_assignments_on_it_and_its_departments(db, client, chief, scoped, org):
    fa_f2 = _make_user(db, (("faculty_admin", "faculty", org["f2"]),))
    da_d2 = _make_user(db, (("department_admin", "department", org["d2"]),))
    bystander = _make_user(db, (("faculty_admin", "faculty", org["f1"]),))
    stale_headers = _login(client, fa_f2)
    version_before = fa_f2.token_version

    impact = client.get(f"{API}/faculties/{org['f2']}/delete-impact", headers=chief)
    assert impact.status_code == 200, impact.text
    assert impact.json()["role_assignments"] == 2

    deleted = client.delete(f"{API}/faculties/{org['f2']}?confirm=true", headers=chief)
    assert deleted.status_code == 204, deleted.text

    assert _links_of(db, fa_f2.id) == []
    assert _links_of(db, da_d2.id) == []
    assert _links_of(db, bystander.id) == [("faculty_admin", "faculty", org["f1"])]
    assert db.get(User, fa_f2.id).token_version == version_before + 1
    # Старий токен після видалення вже недійсний.
    assert client.get(f"{API}/auth/me", headers=stale_headers).status_code == 401


def test_department_delete_removes_its_assignments_but_keeps_subdepartment_ones(db, client, chief, scoped, org):
    parent = Department(faculty_id=org["f1"], name="Кафедра Z", code="Z")
    db.add(parent)
    db.flush()
    child = Department(faculty_id=org["f1"], parent_id=parent.id, name="Підкафедра Z", code="ZZ")
    db.add(child)
    db.commit()

    on_parent = _make_user(db, (("department_admin", "department", parent.id),))
    on_child = _make_user(db, (("department_admin", "department", child.id),))
    teacher = _make_user(db, (("teacher", "department", parent.id),))

    impact = client.get(f"{API}/departments/{parent.id}/delete-impact", headers=chief)
    assert impact.json()["role_assignments"] == 2

    assert client.delete(f"{API}/departments/{parent.id}", headers=chief).status_code == 204

    assert _links_of(db, on_parent.id) == []
    assert _links_of(db, teacher.id) == []
    assert db.get(User, on_parent.id).token_version == 1
    # Підкафедра лишається, а її адміністратор зберігає свою область.
    assert _links_of(db, on_child.id) == [("department_admin", "department", child.id)]
    assert db.get(User, on_child.id).token_version == 0


# ---------- 5. Перенос кафедри переносить гілку ----------


def test_moving_department_moves_its_subtree_to_new_faculty(db, client, chief, scoped, org):
    assert client.patch(f"{API}/departments/{org['d1']}", json={"faculty_id": org["f2"]}, headers=chief).status_code == 200

    for dept_id in (org["d1"], org["d1a"], org["d1c"]):
        assert db.get(Department, dept_id).faculty_id == org["f2"]

    # Група в підкафедрі більше не належить факультету F1.
    f1_admin = _faculty_admin(scoped, org["f1"])
    assert client.patch(f"{API}/groups/{org['g4']}", json={"name": "131x"}, headers=f1_admin).status_code == 403
    f2_admin = _faculty_admin(scoped, org["f2"])
    assert client.patch(f"{API}/groups/{org['g4']}", json={"name": "131x"}, headers=f2_admin).status_code == 200


def test_moving_department_checks_old_location_of_every_descendant(db, client, scoped, org):
    f3 = Faculty(name="Третій факультет", code="F3")
    db.add(f3)
    db.flush()
    # Суперечлива гілка: підкафедра D1 лежить на F2, поза областю адміна F1+F3.
    foreign_child = Department(faculty_id=org["f2"], parent_id=org["d1"], name="Чужа гілка", code="FOREIGN")
    db.add(foreign_child)
    db.commit()

    actor_headers = scoped(("faculty_admin", "faculty", org["f1"]), ("faculty_admin", "faculty", f3.id))
    response = client.patch(f"{API}/departments/{org['d1']}", json={"faculty_id": f3.id}, headers=actor_headers)
    assert response.status_code == 403, response.text
    assert db.get(Department, org["d1"]).faculty_id == org["f1"]
    assert db.get(Department, org["d1a"]).faculty_id == org["f1"]


# ---------- 6. Групи в потоках із чужими групами ----------


def test_group_of_stream_with_foreign_group_cannot_be_deleted_by_faculty_admin(db, client, scoped, org):
    headers = scoped(("faculty_admin", "faculty", org["f1"]))
    assert client.delete(f"{API}/groups/{org['g1']}", headers=headers).status_code == 403
    assert db.get(Group, org["g1"]) is not None
    stream = db.get(Stream, org["st_mixed"])
    assert {link.group_id for link in stream.group_links} == {org["g1"], org["g3"]}


def test_group_of_stream_with_foreign_group_cannot_be_moved_by_faculty_admin(client, scoped, org):
    headers = scoped(("faculty_admin", "faculty", org["f1"]))
    response = client.patch(f"{API}/groups/{org['g1']}", json={"department_id": org["d1a"]}, headers=headers)
    assert response.status_code == 403, response.text


def test_group_of_stream_inside_scope_is_still_deletable(client, scoped, org):
    headers = scoped(("faculty_admin", "faculty", org["f1"]))
    # g2 лише в st_f1 (обидві групи в F1), тож видалення не чіпає чужого потоку.
    assert client.delete(f"{API}/groups/{org['g2']}", headers=headers).status_code == 204


# ---------- 3. GET /users: кількість запитів не росте з кількістю користувачів ----------


def _count_queries(db: Session, action) -> int:
    engine = db.get_bind()
    counter = {"n": 0}

    def _on_execute(*_args):
        counter["n"] += 1

    event.listen(engine, "before_cursor_execute", _on_execute)
    try:
        action()
    finally:
        event.remove(engine, "before_cursor_execute", _on_execute)
    return counter["n"]


def test_list_users_query_count_is_bounded_for_many_scoped_users(db, client, scoped, org):
    for i in range(50):
        _make_user(db, (("teacher", "department", org["d1a"] if i % 2 else org["d2"]),))
    headers = scoped(("faculty_admin", "faculty", org["f1"]))

    responses = []

    def _get():
        responses.append(client.get(f"{API}/users", headers=headers))

    queries = _count_queries(db, _get)
    response = responses[0]
    assert response.status_code == 200, response.text
    assert queries < 15, f"GET /users зробив {queries} запитів"
    # Адмін факультету бачить себе і 25 викладачів кафедри D1a (підкафедра F1), D2 — ні.
    rows = response.json()
    assert len(rows) == 26
    assert sum(1 for row in rows if row["can_manage"]) == 25
