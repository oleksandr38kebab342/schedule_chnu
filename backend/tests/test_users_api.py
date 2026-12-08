import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.api.routes import users as users_route
from app.core.config import settings
from app.models import Department, Faculty, Permission, Role, User, UserRole
from tests.conftest import TEST_PASSWORD, TEST_PASSWORD_HASH

API = "/api/v1"


def test_super_admin_manages_admins(client: TestClient, auth_headers):
    headers = auth_headers("super_admin")

    roles = client.get("/api/v1/roles", headers=headers)
    assert roles.status_code == 200, roles.text
    codes = {role["code"] for role in roles.json()}
    assert {"super_admin", "dispatcher", "teacher"} <= codes

    created = client.post(
        "/api/v1/users",
        json={
            "email": "new.admin@chnu.edu.ua",
            "full_name": "Нова Адміністраторка",
            "password": "strong-password-123",
            "roles": ["dispatcher"],
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    user_id = created.json()["id"]
    assert created.json()["roles"] == ["dispatcher"]

    updated = client.patch(
        f"/api/v1/users/{user_id}",
        json={"full_name": "Оновлена Адміністраторка", "roles": ["teacher", "dispatcher"]},
        headers=headers,
    )
    assert updated.status_code == 200, updated.text
    assert sorted(updated.json()["roles"]) == ["dispatcher", "teacher"]

    deactivated = client.patch(
        f"/api/v1/users/{user_id}", json={"is_active": False}, headers=headers
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False

    deleted = client.delete(f"/api/v1/users/{user_id}", headers=headers)
    assert deleted.status_code == 204


def test_admin_cannot_delete_self(client: TestClient, auth_headers):
    headers = auth_headers("super_admin")
    me = client.get("/api/v1/auth/me", headers=headers).json()

    response = client.delete(f"/api/v1/users/{me['id']}", headers=headers)
    assert response.status_code == 422
    assert "власний" in response.json()["detail"]


def test_dispatcher_cannot_list_users(client: TestClient, auth_headers):
    headers = auth_headers("dispatcher")
    response = client.get("/api/v1/users", headers=headers)
    assert response.status_code == 403


def test_unknown_role_rejected(client: TestClient, auth_headers):
    headers = auth_headers("super_admin")
    response = client.post(
        "/api/v1/users",
        json={
            "email": "unknown.role@chnu.edu.ua",
            "full_name": "Хтось",
            "password": "strong-password-123",
            "roles": ["no_such_role"],
        },
        headers=headers,
    )
    assert response.status_code == 422


def test_semester_update_regenerates_weeks(client: TestClient, auth_headers, reference):
    headers = auth_headers("super_admin")
    response = client.patch(
        f"/api/v1/semesters/{reference['semester']}",
        json={"start_date": "2025-09-08", "first_week_parity": "EVEN"},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["start_date"] == "2025-09-08"
    assert body["first_week_parity"] == "EVEN"

    weeks = client.get(f"/api/v1/semesters/{reference['semester']}/weeks", headers=headers)
    assert weeks.status_code == 200, weeks.text
    assert weeks.json()
    assert weeks.json()[0]["parity"] == "EVEN"


def test_semester_rejects_inverted_dates(client: TestClient, auth_headers, reference):
    headers = auth_headers("super_admin")
    response = client.patch(
        f"/api/v1/semesters/{reference['semester']}",
        json={"start_date": "2025-12-01", "end_date": "2025-11-01"},
        headers=headers,
    )
    assert response.status_code == 422


def test_create_semester_generates_weeks(client: TestClient, auth_headers, reference):
    headers = auth_headers("super_admin")
    years = client.get("/api/v1/academic-years", headers=headers)
    assert years.status_code == 200, years.text
    year_id = years.json()[0]["id"]

    created = client.post(
        "/api/v1/semesters",
        json={
            "academic_year_id": year_id,
            "ordinal": 2,
            "name": "II семестр",
            "start_date": "2026-02-02",
            "end_date": "2026-06-20",
            "first_week_parity": "EVEN",
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text

    weeks = client.get(
        f"/api/v1/semesters/{created.json()['id']}/weeks", headers=headers
    )
    assert weeks.status_code == 200, weeks.text
    assert weeks.json()
    assert weeks.json()[0]["parity"] == "EVEN"


# ---------- допоміжні функції для нових тестів ----------


def _login(client: TestClient, email: str, password: str = TEST_PASSWORD) -> dict[str, str]:
    response = client.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _custom_user(db: Session, email: str, codes: list[str], is_active: bool = True) -> User:
    """Користувач з власною роллю, у якої рівно вказаний набір прав."""
    perms = list(db.scalars(select(Permission).where(Permission.code.in_(codes))))
    role = Role(code=f"tmp_{email.split('@')[0]}"[:32], name="Тестова роль", permissions=perms)
    db.add(role)
    db.flush()
    user = User(
        email=email,
        full_name="Тестовий користувач",
        password_hash=TEST_PASSWORD_HASH,
        is_active=is_active,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    db.commit()
    return user


def _find_user(db: Session, email: str) -> User:
    user = db.scalar(select(User).where(User.email == email))
    assert user is not None
    return user


# ---------- ескалація прав (пункт 1) ----------


def test_chief_admin_cannot_create_super_admin(client: TestClient, auth_headers) -> None:
    headers = auth_headers(perm.CHIEF_ADMIN)
    response = client.post(
        f"{API}/users",
        json={
            "email": "sneaky@chnu.edu.ua",
            "full_name": "Хитрий",
            "password": "strong-password-123",
            "roles": [perm.SUPER_ADMIN],
        },
        headers=headers,
    )
    assert response.status_code == 403, response.text
    assert "рівня" in response.json()["detail"]


def test_chief_admin_cannot_create_chief_admin(client: TestClient, auth_headers) -> None:
    headers = auth_headers(perm.CHIEF_ADMIN)
    response = client.post(
        f"{API}/users",
        json={
            "email": "second.chief@chnu.edu.ua",
            "full_name": "Другий головний",
            "password": "strong-password-123",
            "roles": [perm.CHIEF_ADMIN],
        },
        headers=headers,
    )
    assert response.status_code == 403, response.text


def test_chief_admin_can_grant_dispatcher(client: TestClient, auth_headers) -> None:
    headers = auth_headers(perm.CHIEF_ADMIN)
    response = client.post(
        f"{API}/users",
        json={
            "email": "ok.dispatcher@chnu.edu.ua",
            "full_name": "Диспетчер",
            "password": "strong-password-123",
            "roles": [perm.DISPATCHER],
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text


def test_chief_admin_cannot_patch_self_to_super_admin(
    client: TestClient, auth_headers, db: Session
) -> None:
    headers = auth_headers(perm.CHIEF_ADMIN)
    me = client.get(f"{API}/auth/me", headers=headers).json()

    response = client.patch(
        f"{API}/users/{me['id']}", json={"roles": [perm.SUPER_ADMIN]}, headers=headers
    )
    assert response.status_code == 403, response.text
    assert "власні ролі" in response.json()["detail"]
    assert _find_user(db, me["email"]).role_codes == [perm.CHIEF_ADMIN]


def test_user_cannot_deactivate_self(client: TestClient, auth_headers) -> None:
    headers = auth_headers(perm.SUPER_ADMIN)
    me = client.get(f"{API}/auth/me", headers=headers).json()

    response = client.patch(f"{API}/users/{me['id']}", json={"is_active": False}, headers=headers)
    assert response.status_code == 403, response.text


def test_role_without_hierarchy_level_grants_nothing(client: TestClient, db: Session) -> None:
    """Роль поза ієрархією (код не з ROLE_LEVELS) має рівень 0 і нічого не видає.

    Раніше видача вимагала набору прав ролі; тепер вирішує рівень (app/core/scope.py).
    """
    _custom_user(db, "limited.admin@chnu.edu.ua", [perm.USERS_MANAGE, perm.SCHEDULE_VIEW])
    headers = _login(client, "limited.admin@chnu.edu.ua")

    for role in (perm.TEACHER, perm.DISPATCHER):
        response = client.post(
            f"{API}/users",
            json={
                "email": f"from.limited.{role}@chnu.edu.ua",
                "full_name": "Викладач",
                "password": "strong-password-123",
                "roles": [role],
            },
            headers=headers,
        )
        assert response.status_code == 403, response.text


def test_chief_admin_cannot_touch_super_admin_account(
    client: TestClient, auth_headers, make_user
) -> None:
    """Скидання пароля або деактивація суперадміністратора — без прав на його ролі."""
    target = make_user(perm.SUPER_ADMIN, email="boss@chnu.edu.ua")
    headers = auth_headers(perm.CHIEF_ADMIN)

    password = client.patch(
        f"{API}/users/{target.id}", json={"password": "takeover-password-1"}, headers=headers
    )
    assert password.status_code == 403, password.text

    deactivate = client.patch(
        f"{API}/users/{target.id}", json={"is_active": False}, headers=headers
    )
    assert deactivate.status_code == 403, deactivate.text

    delete = client.delete(f"{API}/users/{target.id}", headers=headers)
    assert delete.status_code == 403, delete.text


# ---------- останній активний суперадміністратор (пункт 2) ----------


def test_last_active_super_admin_cannot_be_demoted_or_deactivated(
    client: TestClient, db: Session, make_user, auth_headers, monkeypatch
) -> None:
    """Гард останнього активного суперадміністратора.

    Через API лічильник не може впасти до 1 для чужого суперадміністратора: діючий
    суперадмін-актор сам зараховується до нього. Тому лічильник підміняємо на 1,
    імітуючи стан, у якому гард має спрацювати (гонка, пошкоджені дані).
    """
    only = make_user(perm.SUPER_ADMIN, email="only@chnu.edu.ua")
    headers = auth_headers(perm.SUPER_ADMIN)
    monkeypatch.setattr(users_route, "_active_super_admin_count", lambda db: 1)

    deactivate = client.patch(f"{API}/users/{only.id}", json={"is_active": False}, headers=headers)
    assert deactivate.status_code == 409, deactivate.text

    demote = client.patch(f"{API}/users/{only.id}", json={"roles": [perm.DISPATCHER]}, headers=headers)
    assert demote.status_code == 409, demote.text

    db.refresh(only)
    assert only.is_active is True
    assert only.role_codes == [perm.SUPER_ADMIN]


def test_active_super_admin_count_ignores_inactive_users(db: Session, make_user) -> None:
    make_user(perm.SUPER_ADMIN, email="first@chnu.edu.ua")
    make_user(perm.SUPER_ADMIN, email="second@chnu.edu.ua")
    make_user(perm.SUPER_ADMIN, email="inactive@chnu.edu.ua", is_active=False)

    assert users_route._active_super_admin_count(db) == 2


def test_delete_last_active_super_admin_is_blocked(
    client: TestClient, db: Session, make_user, auth_headers, monkeypatch
) -> None:
    only = make_user(perm.SUPER_ADMIN, email="solo@chnu.edu.ua")
    headers = auth_headers(perm.SUPER_ADMIN)
    monkeypatch.setattr(users_route, "_active_super_admin_count", lambda db: 1)

    response = client.delete(f"{API}/users/{only.id}", headers=headers)
    assert response.status_code == 422, response.text
    assert db.get(User, only.id) is not None


# ---------- explicit null у PATCH (пункт 4) ----------


@pytest.mark.parametrize(
    "body",
    [
        {"full_name": None},
        {"is_active": None},
        {"email": None},
        {"roles": None},
        {"password": None},
        {"full_name": "Нормальне імʼя", "is_active": None},
    ],
)
def test_patch_rejects_explicit_null(
    client: TestClient, auth_headers, make_user, db: Session, body: dict
) -> None:
    target = make_user(perm.DISPATCHER, email="nullable@chnu.edu.ua")
    headers = auth_headers(perm.SUPER_ADMIN)

    response = client.patch(f"{API}/users/{target.id}", json=body, headers=headers)
    assert response.status_code == 422, response.text

    db.refresh(target)
    assert target.full_name == "Тест dispatcher"
    assert target.is_active is True
    assert target.email == "nullable@chnu.edu.ua"


def test_patch_without_field_keeps_it(client: TestClient, auth_headers, make_user) -> None:
    target = make_user(perm.DISPATCHER, email="partial@chnu.edu.ua")
    headers = auth_headers(perm.SUPER_ADMIN)

    response = client.patch(f"{API}/users/{target.id}", json={"full_name": "  Нове імʼя  "}, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["full_name"] == "Нове імʼя"
    assert response.json()["is_active"] is True
    assert response.json()["roles"] == [perm.DISPATCHER]


# ---------- політика пароля (пункт 3) ----------


def test_create_accepts_cyrillic_password_of_72_bytes(client: TestClient, auth_headers) -> None:
    headers = auth_headers(perm.SUPER_ADMIN)
    password = "я" * 36  # 72 байти в UTF-8
    response = client.post(
        f"{API}/users",
        json={
            "email": "cyr.ok@chnu.edu.ua",
            "full_name": "Кирилиця",
            "password": password,
            "roles": [perm.TEACHER],
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text


def test_create_rejects_cyrillic_password_over_72_bytes(client: TestClient, auth_headers) -> None:
    headers = auth_headers(perm.SUPER_ADMIN)
    response = client.post(
        f"{API}/users",
        json={
            "email": "cyr.long@chnu.edu.ua",
            "full_name": "Кирилиця",
            "password": "я" * 37,  # 74 байти
            "roles": [perm.TEACHER],
        },
        headers=headers,
    )
    assert response.status_code == 422, response.text
    assert "72 байт" in str(response.json()["detail"])


@pytest.mark.parametrize("password", ["short7!", "я" * 37])
def test_patch_rejects_invalid_password(
    client: TestClient, auth_headers, make_user, password: str
) -> None:
    target = make_user(perm.DISPATCHER, email="pw@chnu.edu.ua")
    headers = auth_headers(perm.SUPER_ADMIN)

    response = client.patch(f"{API}/users/{target.id}", json={"password": password}, headers=headers)
    assert response.status_code == 422, response.text


def test_create_rejects_short_password(client: TestClient, auth_headers) -> None:
    headers = auth_headers(perm.SUPER_ADMIN)
    response = client.post(
        f"{API}/users",
        json={
            "email": "short@chnu.edu.ua",
            "full_name": "Коротка",
            "password": "1234567",
            "roles": [perm.TEACHER],
        },
        headers=headers,
    )
    assert response.status_code == 422, response.text


# ---------- нормалізація email (пункт 7) ----------


def test_create_normalizes_email(client: TestClient, auth_headers) -> None:
    headers = auth_headers(perm.SUPER_ADMIN)
    response = client.post(
        f"{API}/users",
        json={
            "email": "  New.Case@CHNU.edu.ua ",
            "full_name": "Регістр",
            "password": "strong-password-123",
            "roles": [perm.TEACHER],
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    assert response.json()["email"] == "new.case@chnu.edu.ua"


def test_create_duplicate_email_in_other_case_is_409(
    client: TestClient, auth_headers, make_user
) -> None:
    make_user(perm.TEACHER, email="dup@chnu.edu.ua")
    headers = auth_headers(perm.SUPER_ADMIN)
    response = client.post(
        f"{API}/users",
        json={
            "email": "DUP@chnu.edu.ua",
            "full_name": "Дубль",
            "password": "strong-password-123",
            "roles": [perm.TEACHER],
        },
        headers=headers,
    )
    assert response.status_code == 409, response.text


def test_patch_email_conflict_is_409(client: TestClient, auth_headers, make_user) -> None:
    make_user(perm.TEACHER, email="taken@chnu.edu.ua")
    other = make_user(perm.TEACHER, email="other@chnu.edu.ua")
    headers = auth_headers(perm.SUPER_ADMIN)

    response = client.patch(
        f"{API}/users/{other.id}", json={"email": " TAKEN@chnu.edu.ua "}, headers=headers
    )
    assert response.status_code == 409, response.text


# ---------- token_version (пункт 5) ----------


def test_password_change_revokes_existing_tokens(
    client: TestClient, auth_headers, make_user, db: Session
) -> None:
    target = make_user(perm.DISPATCHER, email="pwchange@chnu.edu.ua")
    old_headers = _login(client, target.email)
    admin = auth_headers(perm.SUPER_ADMIN)

    changed = client.patch(
        f"{API}/users/{target.id}", json={"password": "brand-new-password-1"}, headers=admin
    )
    assert changed.status_code == 200, changed.text

    assert client.get(f"{API}/auth/me", headers=old_headers).status_code == 401
    new_headers = _login(client, target.email, "brand-new-password-1")
    assert client.get(f"{API}/auth/me", headers=new_headers).status_code == 200


def test_role_change_revokes_existing_tokens(
    client: TestClient, auth_headers, make_user
) -> None:
    target = make_user(perm.DISPATCHER, email="rolechange@chnu.edu.ua")
    old_headers = _login(client, target.email)
    admin = auth_headers(perm.SUPER_ADMIN)

    changed = client.patch(
        f"{API}/users/{target.id}", json={"roles": [perm.TEACHER]}, headers=admin
    )
    assert changed.status_code == 200, changed.text
    assert client.get(f"{API}/auth/me", headers=old_headers).status_code == 401


def test_deactivation_revokes_existing_tokens(
    client: TestClient, auth_headers, make_user
) -> None:
    target = make_user(perm.DISPATCHER, email="deact@chnu.edu.ua")
    old_headers = _login(client, target.email)
    admin = auth_headers(perm.SUPER_ADMIN)

    changed = client.patch(f"{API}/users/{target.id}", json={"is_active": False}, headers=admin)
    assert changed.status_code == 200, changed.text
    assert client.get(f"{API}/auth/me", headers=old_headers).status_code == 401


def test_full_name_change_keeps_tokens(client: TestClient, auth_headers, make_user, db: Session) -> None:
    target = make_user(perm.DISPATCHER, email="namechange@chnu.edu.ua")
    headers = _login(client, target.email)
    admin = auth_headers(perm.SUPER_ADMIN)

    client.patch(f"{API}/users/{target.id}", json={"full_name": "Інше імʼя"}, headers=admin)
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 200


def test_token_without_ver_claim_is_version_zero(client: TestClient, make_user) -> None:
    """Старі токени без claim "ver" лишаються чинними, поки token_version == 0."""
    user = make_user(perm.DISPATCHER, email="legacy@chnu.edu.ua")
    legacy = jwt.encode(
        {"sub": str(user.id), "exp": 4102444800},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    response = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {legacy}"})
    assert response.status_code == 200, response.text


def test_token_with_wrong_ver_is_rejected(client: TestClient, make_user) -> None:
    user = make_user(perm.DISPATCHER, email="wrongver@chnu.edu.ua")
    stale = jwt.encode(
        {"sub": str(user.id), "ver": 5, "exp": 4102444800},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    response = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {stale}"})
    assert response.status_code == 401


def test_login_token_carries_current_version(
    client: TestClient, auth_headers, make_user, db: Session
) -> None:
    target = make_user(perm.DISPATCHER, email="claim@chnu.edu.ua")
    admin = auth_headers(perm.SUPER_ADMIN)
    client.patch(f"{API}/users/{target.id}", json={"password": "bumped-password-9"}, headers=admin)

    db.refresh(target)
    assert target.token_version == 1
    response = client.post(
        f"{API}/auth/login", json={"email": target.email, "password": "bumped-password-9"}
    )
    claims = jwt.decode(
        response.json()["access_token"], settings.jwt_secret, algorithms=[settings.jwt_algorithm]
    )
    assert claims["ver"] == 1


# ---------- ієрархія й області видачі ролей (app/core/scope.py) ----------

FACULTY = "faculty"
DEPARTMENT = "department"


@pytest.fixture
def org(db: Session) -> dict[str, int]:
    """Два факультети; кафедра D1 з підкафедрами D1A і D1AA; кафедра D2 на F2."""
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
    db.commit()
    return {"f1": f1.id, "f2": f2.id, "d1": d1.id, "d2": d2.id, "d1a": d1a.id, "d1aa": d1aa.id}


def _scoped_user(db: Session, email: str, *links: tuple[str, str | None, int | None]) -> User:
    """Користувач із призначеннями (код ролі, scope_type, scope_id)."""
    user = User(email=email, full_name=f"Тест {email}", password_hash=TEST_PASSWORD_HASH)
    db.add(user)
    db.flush()
    for code, scope_type, scope_id in links:
        role = db.scalar(select(Role).where(Role.code == code))
        assert role is not None
        db.add(UserRole(user_id=user.id, role_id=role.id, scope_type=scope_type, scope_id=scope_id))
    db.commit()
    return user


def _assignment(role: str, scope_type: str | None = None, scope_id: int | None = None) -> dict:
    return {"role": role, "scope_type": scope_type, "scope_id": scope_id}


def _create_body(email: str, *assignments: dict) -> dict:
    return {
        "email": email,
        "full_name": "Нова особа",
        "password": "strong-password-123",
        "assignments": list(assignments),
    }


def _grants(body: dict) -> list[tuple]:
    return [(a["role"], a["scope_type"], a["scope_id"], a["scope_name"]) for a in body["assignments"]]


def test_faculty_admin_grants_department_admin_in_own_faculty(client, db, org) -> None:
    _scoped_user(db, "fac1@chnu.edu.ua", (perm.FACULTY_ADMIN, FACULTY, org["f1"]))
    headers = _login(client, "fac1@chnu.edu.ua")

    response = client.post(
        f"{API}/users",
        json=_create_body(
            "head.d1@chnu.edu.ua", _assignment(perm.DEPARTMENT_ADMIN, DEPARTMENT, org["d1"])
        ),
        headers=headers,
    )
    assert response.status_code == 201, response.text
    assert _grants(response.json()) == [(perm.DEPARTMENT_ADMIN, DEPARTMENT, org["d1"], "Кафедра 1")]
    assert response.json()["can_manage"] is True


def test_faculty_admin_grants_department_admin_of_subdepartment(client, db, org) -> None:
    _scoped_user(db, "fac1s@chnu.edu.ua", (perm.FACULTY_ADMIN, FACULTY, org["f1"]))
    headers = _login(client, "fac1s@chnu.edu.ua")

    response = client.post(
        f"{API}/users",
        json=_create_body(
            "head.d1aa@chnu.edu.ua", _assignment(perm.DEPARTMENT_ADMIN, DEPARTMENT, org["d1aa"])
        ),
        headers=headers,
    )
    assert response.status_code == 201, response.text


def test_faculty_admin_cannot_grant_department_admin_of_other_faculty(client, db, org) -> None:
    _scoped_user(db, "fac1o@chnu.edu.ua", (perm.FACULTY_ADMIN, FACULTY, org["f1"]))
    headers = _login(client, "fac1o@chnu.edu.ua")

    response = client.post(
        f"{API}/users",
        json=_create_body(
            "head.d2@chnu.edu.ua", _assignment(perm.DEPARTMENT_ADMIN, DEPARTMENT, org["d2"])
        ),
        headers=headers,
    )
    assert response.status_code == 403, response.text
    assert client.get(f"{API}/users", headers=headers).status_code == 200
    assert db.scalar(select(User).where(User.email == "head.d2@chnu.edu.ua")) is None


def test_faculty_admin_cannot_grant_faculty_admin(client, db, org) -> None:
    """Рівень фак. адміна (60) не видає роль того самого рівня."""
    _scoped_user(db, "fac1x@chnu.edu.ua", (perm.FACULTY_ADMIN, FACULTY, org["f1"]))
    headers = _login(client, "fac1x@chnu.edu.ua")

    response = client.post(
        f"{API}/users",
        json=_create_body("dean2@chnu.edu.ua", _assignment(perm.FACULTY_ADMIN, FACULTY, org["f1"])),
        headers=headers,
    )
    assert response.status_code == 403, response.text
    assert "рівня" in response.json()["detail"]


def test_faculty_admin_cannot_grant_global_dispatcher(client, db, org) -> None:
    _scoped_user(db, "fac1g@chnu.edu.ua", (perm.FACULTY_ADMIN, FACULTY, org["f1"]))
    headers = _login(client, "fac1g@chnu.edu.ua")

    response = client.post(
        f"{API}/users",
        json=_create_body("disp.global@chnu.edu.ua", _assignment(perm.DISPATCHER)),
        headers=headers,
    )
    assert response.status_code == 403, response.text


def test_faculty_admin_grants_dispatcher_of_own_faculty_only(client, db, org) -> None:
    _scoped_user(db, "fac1d@chnu.edu.ua", (perm.FACULTY_ADMIN, FACULTY, org["f1"]))
    headers = _login(client, "fac1d@chnu.edu.ua")

    own = client.post(
        f"{API}/users",
        json=_create_body("disp.f1@chnu.edu.ua", _assignment(perm.DISPATCHER, FACULTY, org["f1"])),
        headers=headers,
    )
    assert own.status_code == 201, own.text

    other = client.post(
        f"{API}/users",
        json=_create_body("disp.f2@chnu.edu.ua", _assignment(perm.DISPATCHER, FACULTY, org["f2"])),
        headers=headers,
    )
    assert other.status_code == 403, other.text


def test_department_admin_grants_teacher_in_own_department_tree(client, db, org) -> None:
    _scoped_user(db, "dep1@chnu.edu.ua", (perm.DEPARTMENT_ADMIN, DEPARTMENT, org["d1"]))
    headers = _login(client, "dep1@chnu.edu.ua")

    for n, dept in enumerate(("d1", "d1a")):
        response = client.post(
            f"{API}/users",
            json=_create_body(f"teacher{n}@chnu.edu.ua", _assignment(perm.TEACHER, DEPARTMENT, org[dept])),
            headers=headers,
        )
        assert response.status_code == 201, response.text


def test_department_admin_cannot_grant_outside_department_or_higher_roles(client, db, org) -> None:
    _scoped_user(db, "dep1x@chnu.edu.ua", (perm.DEPARTMENT_ADMIN, DEPARTMENT, org["d1"]))
    headers = _login(client, "dep1x@chnu.edu.ua")

    forbidden = [
        _assignment(perm.TEACHER, DEPARTMENT, org["d2"]),  # чужа кафедра
        _assignment(perm.TEACHER, FACULTY, org["f1"]),  # уся факультетська область
        _assignment(perm.TEACHER),  # глобальна роль
        _assignment(perm.DISPATCHER, FACULTY, org["f1"]),  # той самий рівень
        _assignment(perm.DEPARTMENT_ADMIN, DEPARTMENT, org["d1a"]),  # той самий рівень
    ]
    for n, assignment in enumerate(forbidden):
        response = client.post(
            f"{API}/users",
            json=_create_body(f"nope{n}@chnu.edu.ua", assignment),
            headers=headers,
        )
        assert response.status_code == 403, (assignment, response.text)


def test_faculty_admin_cannot_touch_chief_admin(client, db, org) -> None:
    chief = _scoped_user(db, "chief.x@chnu.edu.ua", (perm.CHIEF_ADMIN, None, None))
    _scoped_user(db, "fac1c@chnu.edu.ua", (perm.FACULTY_ADMIN, FACULTY, org["f1"]))
    headers = _login(client, "fac1c@chnu.edu.ua")

    # Навіть зміна імені чи пошти: інакше адмін факультету переназве головного адміна.
    assert client.patch(f"{API}/users/{chief.id}", json={"full_name": "Інше"}, headers=headers).status_code == 403
    assert client.patch(f"{API}/users/{chief.id}", json={"email": "hijack@chnu.edu.ua"}, headers=headers).status_code == 403
    assert client.patch(f"{API}/users/{chief.id}", json={"password": "takeover-password-1"}, headers=headers).status_code == 403
    assert client.delete(f"{API}/users/{chief.id}", headers=headers).status_code == 403

    db.refresh(chief)
    assert chief.full_name == "Тест chief.x@chnu.edu.ua"
    assert chief.email == "chief.x@chnu.edu.ua"


def test_faculty_admin_cannot_touch_user_of_other_faculty(client, db, org) -> None:
    other = _scoped_user(db, "dep2.x@chnu.edu.ua", (perm.DEPARTMENT_ADMIN, DEPARTMENT, org["d2"]))
    _scoped_user(db, "fac1t@chnu.edu.ua", (perm.FACULTY_ADMIN, FACULTY, org["f1"]))
    headers = _login(client, "fac1t@chnu.edu.ua")

    assert client.patch(f"{API}/users/{other.id}", json={"full_name": "Інше"}, headers=headers).status_code == 403
    assert client.delete(f"{API}/users/{other.id}", headers=headers).status_code == 403


def test_department_admin_cannot_touch_global_teacher(client, db, org) -> None:
    teacher = _scoped_user(db, "glob.teacher@chnu.edu.ua", (perm.TEACHER, None, None))
    _scoped_user(db, "dep1t@chnu.edu.ua", (perm.DEPARTMENT_ADMIN, DEPARTMENT, org["d1"]))
    headers = _login(client, "dep1t@chnu.edu.ua")

    assert client.patch(f"{API}/users/{teacher.id}", json={"is_active": False}, headers=headers).status_code == 403
    assert client.delete(f"{API}/users/{teacher.id}", headers=headers).status_code == 403


def test_faculty_admin_edits_and_reassigns_user_of_own_faculty(client, db, org) -> None:
    own = _scoped_user(db, "disp.own@chnu.edu.ua", (perm.DISPATCHER, FACULTY, org["f1"]))
    _scoped_user(db, "fac1e@chnu.edu.ua", (perm.FACULTY_ADMIN, FACULTY, org["f1"]))
    headers = _login(client, "fac1e@chnu.edu.ua")

    renamed = client.patch(f"{API}/users/{own.id}", json={"full_name": "Оновлена"}, headers=headers)
    assert renamed.status_code == 200, renamed.text

    reassigned = client.patch(
        f"{API}/users/{own.id}",
        json={"assignments": [_assignment(perm.TEACHER, DEPARTMENT, org["d1"])]},
        headers=headers,
    )
    assert reassigned.status_code == 200, reassigned.text
    assert _grants(reassigned.json()) == [(perm.TEACHER, DEPARTMENT, org["d1"], "Кафедра 1")]


def test_faculty_admin_downgrades_department_admin_of_own_faculty(client, db, org) -> None:
    _scoped_user(db, "dep1d@chnu.edu.ua", (perm.DEPARTMENT_ADMIN, DEPARTMENT, org["d1"]))
    target = db.scalar(select(User).where(User.email == "dep1d@chnu.edu.ua"))
    _scoped_user(db, "fac1d2@chnu.edu.ua", (perm.FACULTY_ADMIN, FACULTY, org["f1"]))
    headers = _login(client, "fac1d2@chnu.edu.ua")

    response = client.patch(
        f"{API}/users/{target.id}",
        json={"assignments": [_assignment(perm.TEACHER, DEPARTMENT, org["d1"])]},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["roles"] == [perm.TEACHER]


def test_faculty_admin_cannot_reassign_outside_own_faculty(client, db, org) -> None:
    own = _scoped_user(db, "disp.keep@chnu.edu.ua", (perm.DISPATCHER, FACULTY, org["f1"]))
    _scoped_user(db, "fac1k@chnu.edu.ua", (perm.FACULTY_ADMIN, FACULTY, org["f1"]))
    headers = _login(client, "fac1k@chnu.edu.ua")

    response = client.patch(
        f"{API}/users/{own.id}",
        json={"assignments": [_assignment(perm.DISPATCHER, FACULTY, org["f2"])]},
        headers=headers,
    )
    assert response.status_code == 403, response.text
    db.refresh(own)
    assert [(link.scope_type, link.scope_id) for link in own.role_links] == [(FACULTY, org["f1"])]


def test_self_assignment_change_is_forbidden(client, db, org) -> None:
    _scoped_user(db, "fac1self@chnu.edu.ua", (perm.FACULTY_ADMIN, FACULTY, org["f1"]))
    headers = _login(client, "fac1self@chnu.edu.ua")
    me = client.get(f"{API}/auth/me", headers=headers).json()

    response = client.patch(
        f"{API}/users/{me['id']}",
        json={"assignments": [_assignment(perm.FACULTY_ADMIN, FACULTY, org["f1"]), _assignment(perm.DISPATCHER)]},
        headers=headers,
    )
    assert response.status_code == 403, response.text
    assert "власні ролі" in response.json()["detail"]


def test_list_users_shows_only_manageable_users_and_self(client, db, org) -> None:
    _scoped_user(db, "fac1l@chnu.edu.ua", (perm.FACULTY_ADMIN, FACULTY, org["f1"]))
    _scoped_user(db, "dep1l@chnu.edu.ua", (perm.DEPARTMENT_ADMIN, DEPARTMENT, org["d1"]))
    _scoped_user(db, "disp1l@chnu.edu.ua", (perm.DISPATCHER, FACULTY, org["f1"]))
    _scoped_user(db, "teach1l@chnu.edu.ua", (perm.TEACHER, DEPARTMENT, org["d1a"]))
    _scoped_user(db, "dep2l@chnu.edu.ua", (perm.DEPARTMENT_ADMIN, DEPARTMENT, org["d2"]))
    _scoped_user(db, "disp.globall@chnu.edu.ua", (perm.DISPATCHER, None, None))
    _scoped_user(db, "chiefl@chnu.edu.ua", (perm.CHIEF_ADMIN, None, None))
    _scoped_user(db, "fac2l@chnu.edu.ua", (perm.FACULTY_ADMIN, FACULTY, org["f2"]))
    headers = _login(client, "fac1l@chnu.edu.ua")

    listed = {row["email"]: row for row in client.get(f"{API}/users", headers=headers).json()}
    assert set(listed) == {
        "fac1l@chnu.edu.ua",
        "dep1l@chnu.edu.ua",
        "disp1l@chnu.edu.ua",
        "teach1l@chnu.edu.ua",
    }
    assert listed["fac1l@chnu.edu.ua"]["can_manage"] is False
    assert all(listed[e]["can_manage"] for e in listed if e != "fac1l@chnu.edu.ua")


def test_super_admin_lists_everyone_and_can_manage_all_but_self(client, auth_headers, db, org) -> None:
    _scoped_user(db, "chief.list@chnu.edu.ua", (perm.CHIEF_ADMIN, None, None))
    headers = auth_headers(perm.SUPER_ADMIN)
    me = client.get(f"{API}/auth/me", headers=headers).json()

    rows = client.get(f"{API}/users", headers=headers).json()
    assert len(rows) == 2  # суперадмін з auth_headers і головний адмін
    for row in rows:
        assert row["can_manage"] is (row["id"] != me["id"])


def test_roles_report_level_allowed_scopes_and_grantable(client, db, org) -> None:
    _scoped_user(db, "facroles@chnu.edu.ua", (perm.FACULTY_ADMIN, FACULTY, org["f1"]))
    headers = _login(client, "facroles@chnu.edu.ua")

    roles = {row["code"]: row for row in client.get(f"{API}/roles", headers=headers).json()}
    assert roles[perm.SUPER_ADMIN]["level"] == 100
    assert roles[perm.CHIEF_ADMIN]["level"] == 80
    assert roles[perm.FACULTY_ADMIN]["level"] == 60
    assert roles[perm.DEPARTMENT_ADMIN]["level"] == 40
    assert roles[perm.DISPATCHER]["level"] == 40
    assert roles[perm.TEACHER]["level"] == 10

    assert roles[perm.DISPATCHER]["allowed_scopes"] == ["faculty", None]
    assert roles[perm.TEACHER]["allowed_scopes"] == ["faculty", "department", None]
    assert roles[perm.DEPARTMENT_ADMIN]["allowed_scopes"] == ["department"]
    assert roles[perm.SUPER_ADMIN]["allowed_scopes"] == [None]

    assert roles[perm.SUPER_ADMIN]["grantable"] is False
    assert roles[perm.CHIEF_ADMIN]["grantable"] is False
    assert roles[perm.FACULTY_ADMIN]["grantable"] is False
    assert roles[perm.DEPARTMENT_ADMIN]["grantable"] is True
    assert roles[perm.DISPATCHER]["grantable"] is True
    assert roles[perm.TEACHER]["grantable"] is True
    assert roles[perm.STUDENT]["grantable"] is False  # лише глобальна, а фак. адмін глобальних не видає


def test_roles_for_department_admin_exclude_dispatcher(client, db, org) -> None:
    _scoped_user(db, "deprole@chnu.edu.ua", (perm.DEPARTMENT_ADMIN, DEPARTMENT, org["d1"]))
    headers = _login(client, "deprole@chnu.edu.ua")

    roles = {row["code"]: row for row in client.get(f"{API}/roles", headers=headers).json()}
    assert roles[perm.DISPATCHER]["grantable"] is False
    assert roles[perm.TEACHER]["grantable"] is True


def test_roles_for_super_admin_are_all_grantable(client, auth_headers) -> None:
    rows = client.get(f"{API}/roles", headers=auth_headers(perm.SUPER_ADMIN)).json()
    assert all(row["grantable"] for row in rows)


def test_chief_cannot_grant_chief_via_assignments(client, db, org, auth_headers) -> None:
    headers = auth_headers(perm.CHIEF_ADMIN)
    denied = client.post(
        f"{API}/users",
        json=_create_body("chief2@chnu.edu.ua", _assignment(perm.CHIEF_ADMIN)),
        headers=headers,
    )
    assert denied.status_code == 403, denied.text

    allowed = client.post(
        f"{API}/users",
        json=_create_body("fac.by.chief@chnu.edu.ua", _assignment(perm.FACULTY_ADMIN, FACULTY, org["f2"])),
        headers=headers,
    )
    assert allowed.status_code == 201, allowed.text


def test_super_admin_grants_several_scopes_and_dedupes(client, org, auth_headers) -> None:
    headers = auth_headers(perm.SUPER_ADMIN)
    response = client.post(
        f"{API}/users",
        json=_create_body(
            "two.faculties@chnu.edu.ua",
            _assignment(perm.DISPATCHER, FACULTY, org["f1"]),
            _assignment(perm.DISPATCHER, FACULTY, org["f2"]),
            _assignment(perm.DISPATCHER, FACULTY, org["f1"]),  # дубль
        ),
        headers=headers,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["roles"] == [perm.DISPATCHER]
    assert sorted(_grants(body)) == sorted(
        [
            (perm.DISPATCHER, FACULTY, org["f1"], "Факультет 1"),
            (perm.DISPATCHER, FACULTY, org["f2"], "Факультет 2"),
        ]
    )


def test_legacy_roles_payload_creates_global_assignments(client, auth_headers) -> None:
    headers = auth_headers(perm.SUPER_ADMIN)
    response = client.post(
        f"{API}/users",
        json={
            "email": "legacy.global@chnu.edu.ua",
            "full_name": "Застаріла форма",
            "password": "strong-password-123",
            "roles": [perm.DISPATCHER, perm.TEACHER],
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    assert sorted(response.json()["roles"]) == [perm.DISPATCHER, perm.TEACHER]
    assert all(a["scope_type"] is None and a["scope_id"] is None for a in response.json()["assignments"])


def test_legacy_roles_update_replaces_roles_as_global(client, make_user, auth_headers) -> None:
    target = make_user(perm.DISPATCHER, email="legacy.patch@chnu.edu.ua")
    headers = auth_headers(perm.SUPER_ADMIN)

    response = client.patch(f"{API}/users/{target.id}", json={"roles": [perm.TEACHER]}, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["roles"] == [perm.TEACHER]
    assert response.json()["assignments"][0]["scope_type"] is None


@pytest.mark.parametrize(
    "body_patch",
    [
        {"assignments": [_assignment(perm.FACULTY_ADMIN, FACULTY, 1)], "roles": [perm.TEACHER]},
        {"assignments": []},
        {"roles": []},
        {"assignments": None},
    ],
)
def test_create_rejects_ambiguous_or_empty_role_input(client, auth_headers, body_patch) -> None:
    headers = auth_headers(perm.SUPER_ADMIN)
    body = {"email": "ambiguous@chnu.edu.ua", "full_name": "Двозначна", "password": "strong-password-123"}
    body.update(body_patch)
    response = client.post(f"{API}/users", json=body, headers=headers)
    assert response.status_code == 422, response.text


def test_create_requires_some_role_input(client, auth_headers) -> None:
    headers = auth_headers(perm.SUPER_ADMIN)
    response = client.post(
        f"{API}/users",
        json={"email": "norole@chnu.edu.ua", "full_name": "Без ролі", "password": "strong-password-123"},
        headers=headers,
    )
    assert response.status_code == 422, response.text


@pytest.mark.parametrize(
    "assignment",
    [
        {"role": perm.DISPATCHER, "scope_type": FACULTY, "scope_id": None},  # тип без id
        {"role": perm.DISPATCHER, "scope_type": None, "scope_id": 1},  # id без типу
        {"role": perm.DISPATCHER, "scope_type": "university", "scope_id": 1},  # невідомий тип
    ],
)
def test_assignment_scope_pair_is_validated(client, auth_headers, assignment) -> None:
    headers = auth_headers(perm.SUPER_ADMIN)
    response = client.post(
        f"{API}/users",
        json=_create_body("pair@chnu.edu.ua", assignment),
        headers=headers,
    )
    assert response.status_code == 422, response.text


def test_assignment_scope_must_be_allowed_for_role(client, org, auth_headers) -> None:
    headers = auth_headers(perm.SUPER_ADMIN)
    # faculty_admin без області — глобальна роль не існує.
    global_faculty_admin = client.post(
        f"{API}/users",
        json=_create_body("gfa@chnu.edu.ua", _assignment(perm.FACULTY_ADMIN)),
        headers=headers,
    )
    assert global_faculty_admin.status_code == 422, global_faculty_admin.text

    # department_admin лише з кафедрою, факультет не підходить.
    wrong_scope = client.post(
        f"{API}/users",
        json=_create_body("wrong.scope@chnu.edu.ua", _assignment(perm.DEPARTMENT_ADMIN, FACULTY, org["f1"])),
        headers=headers,
    )
    assert wrong_scope.status_code == 422, wrong_scope.text


def test_assignment_must_reference_existing_faculty_or_department(client, auth_headers) -> None:
    headers = auth_headers(perm.SUPER_ADMIN)
    no_faculty = client.post(
        f"{API}/users",
        json=_create_body("nofac@chnu.edu.ua", _assignment(perm.DISPATCHER, FACULTY, 99999)),
        headers=headers,
    )
    assert no_faculty.status_code == 422, no_faculty.text

    no_department = client.post(
        f"{API}/users",
        json=_create_body("nodep@chnu.edu.ua", _assignment(perm.TEACHER, DEPARTMENT, 99999)),
        headers=headers,
    )
    assert no_department.status_code == 422, no_department.text


def test_update_rejects_explicit_null_assignments(client, make_user, auth_headers) -> None:
    target = make_user(perm.TEACHER, email="nullassign@chnu.edu.ua")
    headers = auth_headers(perm.SUPER_ADMIN)
    response = client.patch(f"{API}/users/{target.id}", json={"assignments": None}, headers=headers)
    assert response.status_code == 422, response.text


def test_update_with_unknown_role_is_422(client, make_user, auth_headers) -> None:
    target = make_user(perm.TEACHER, email="unknownrole@chnu.edu.ua")
    headers = auth_headers(perm.SUPER_ADMIN)
    response = client.patch(
        f"{API}/users/{target.id}",
        json={"assignments": [_assignment("no_such_role")]},
        headers=headers,
    )
    assert response.status_code == 422, response.text


def test_scoped_role_change_revokes_tokens(client, db, org, auth_headers) -> None:
    target = _scoped_user(db, "revoke.scope@chnu.edu.ua", (perm.DISPATCHER, FACULTY, org["f1"]))
    old = _login(client, target.email)
    headers = auth_headers(perm.SUPER_ADMIN)

    response = client.patch(
        f"{API}/users/{target.id}",
        json={"assignments": [_assignment(perm.DISPATCHER, FACULTY, org["f2"])]},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert client.get(f"{API}/auth/me", headers=old).status_code == 401
