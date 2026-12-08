import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.core import security
from app.models import Faculty, Role, User, UserRole
from tests.conftest import TEST_PASSWORD, TEST_PASSWORD_HASH


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_login_returns_token(client: TestClient, make_user) -> None:
    user = make_user(perm.DISPATCHER)
    response = client.post(
        "/api/v1/auth/login", json={"email": user.email, "password": TEST_PASSWORD}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]


def test_login_rejects_wrong_password(client: TestClient, make_user) -> None:
    user = make_user(perm.DISPATCHER)
    response = client.post(
        "/api/v1/auth/login", json={"email": user.email, "password": "wrong-password"}
    )
    assert response.status_code == 401


def test_login_rejects_short_password_with_401(client: TestClient, make_user) -> None:
    """Короткий пароль — це 401, а не 422: політика паролів не має просочуватись."""
    user = make_user(perm.DISPATCHER)
    response = client.post("/api/v1/auth/login", json={"email": user.email, "password": "x"})
    assert response.status_code == 401


def test_login_rejects_unknown_email(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/login", json={"email": "nobody@chnu.edu.ua", "password": TEST_PASSWORD}
    )
    assert response.status_code == 401


def test_login_rejects_inactive_user(client: TestClient, make_user) -> None:
    user = make_user(perm.DISPATCHER, is_active=False)
    response = client.post(
        "/api/v1/auth/login", json={"email": user.email, "password": TEST_PASSWORD}
    )
    assert response.status_code == 403


def test_me_exposes_roles_and_permissions(client: TestClient, auth_headers) -> None:
    response = client.get("/api/v1/auth/me", headers=auth_headers(perm.DISPATCHER))
    assert response.status_code == 200
    body = response.json()
    assert body["roles"] == [perm.DISPATCHER]
    assert perm.SCHEDULE_OVERRIDE_CONFLICT in body["permissions"]
    assert perm.USERS_MANAGE not in body["permissions"]


def test_me_requires_token(client: TestClient) -> None:
    assert client.get("/api/v1/auth/me").status_code == 401


def test_me_rejects_garbage_token(client: TestClient) -> None:
    response = client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer not-a-real-token"}
    )
    assert response.status_code == 401


def test_super_admin_has_every_permission(client: TestClient, auth_headers) -> None:
    response = client.get("/api/v1/auth/me", headers=auth_headers(perm.SUPER_ADMIN))
    assert set(response.json()["permissions"]) == set(perm.ALL_PERMISSIONS)


def test_unknown_email_and_wrong_password_give_identical_401(client: TestClient, make_user) -> None:
    user = make_user(perm.DISPATCHER)
    unknown = client.post(
        "/api/v1/auth/login", json={"email": "ghost@chnu.edu.ua", "password": TEST_PASSWORD}
    )
    wrong = client.post(
        "/api/v1/auth/login", json={"email": user.email, "password": "wrong-password"}
    )
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json()


def test_unknown_email_still_runs_bcrypt(client: TestClient, make_user, monkeypatch) -> None:
    """Вирівнювання часу: для неіснуючого email теж виконується перевірка bcrypt."""
    make_user(perm.DISPATCHER)
    calls: list[int] = []
    original = security.bcrypt.checkpw

    def spy(password: bytes, hashed: bytes) -> bool:
        calls.append(1)
        return original(password, hashed)

    monkeypatch.setattr(security.bcrypt, "checkpw", spy)
    client.post("/api/v1/auth/login", json={"email": "ghost@chnu.edu.ua", "password": TEST_PASSWORD})
    assert len(calls) == 1


def test_inactive_user_gets_401_for_wrong_password_and_403_for_right_one(
    client: TestClient, make_user
) -> None:
    user = make_user(perm.DISPATCHER, is_active=False)
    wrong = client.post("/api/v1/auth/login", json={"email": user.email, "password": "wrong-password"})
    right = client.post("/api/v1/auth/login", json={"email": user.email, "password": TEST_PASSWORD})
    assert wrong.status_code == 401
    assert right.status_code == 403


def test_login_with_long_cyrillic_password_is_401_not_500(client: TestClient, make_user) -> None:
    user = make_user(perm.DISPATCHER)
    long_password = "я" * 40  # 80 байтів
    for email in (user.email, "ghost@chnu.edu.ua"):
        response = client.post("/api/v1/auth/login", json={"email": email, "password": long_password})
        assert response.status_code == 401, response.text


def test_login_normalizes_email(client: TestClient, make_user) -> None:
    user = make_user(perm.DISPATCHER, email="mixed.case@chnu.edu.ua")
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "  MIXED.Case@CHNU.edu.ua ", "password": TEST_PASSWORD},
    )
    assert response.status_code == 200, response.text


def test_verify_password_returns_false_for_corrupt_hash() -> None:
    assert security.verify_password("some-password", "not-a-bcrypt-hash") is False


def test_verify_password_returns_false_for_over_72_bytes() -> None:
    assert security.verify_password("я" * 40, security.hash_password("я" * 36)) is False


@pytest.mark.parametrize(
    "password, ok",
    [
        ("короткий", True),  # 8 символів
        ("я" * 36, True),  # 72 байти
        ("я" * 37, False),  # 74 байти
        ("abc", False),
    ],
)
def test_password_policy(password: str, ok: bool) -> None:
    if ok:
        assert security.check_password_policy(password) == password
    else:
        with pytest.raises(ValueError):
            security.check_password_policy(password)


def _scoped_user(db: Session, email: str, *links: tuple[str, str | None, int | None]) -> User:
    user = User(email=email, full_name="Тест", password_hash=TEST_PASSWORD_HASH)
    db.add(user)
    db.flush()
    for code, scope_type, scope_id in links:
        role = db.scalar(select(Role).where(Role.code == code))
        assert role is not None
        db.add(UserRole(user_id=user.id, role_id=role.id, scope_type=scope_type, scope_id=scope_id))
    db.commit()
    return user


def _login_headers(client: TestClient, email: str) -> dict[str, str]:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": TEST_PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_me_exposes_level_and_scoped_assignments(client: TestClient, db: Session) -> None:
    faculty = Faculty(name="Факультет ФМІ", code="FMI")
    db.add(faculty)
    db.flush()
    _scoped_user(db, "dean@chnu.edu.ua", (perm.FACULTY_ADMIN, "faculty", faculty.id))
    headers = _login_headers(client, "dean@chnu.edu.ua")

    body = client.get("/api/v1/auth/me", headers=headers).json()
    assert body["level"] == 60
    assert body["roles"] == [perm.FACULTY_ADMIN]
    assert body["assignments"] == [
        {
            "role": perm.FACULTY_ADMIN,
            "role_name": "Адміністратор факультету",
            "scope_type": "faculty",
            "scope_id": faculty.id,
            "scope_name": "Факультет ФМІ",
        }
    ]


def test_me_global_role_has_null_scope(client: TestClient, db: Session, auth_headers) -> None:
    body = client.get("/api/v1/auth/me", headers=auth_headers(perm.DISPATCHER)).json()
    assert body["level"] == 40
    assert body["assignments"] == [
        {
            "role": perm.DISPATCHER,
            "role_name": "Диспетчер розкладу",
            "scope_type": None,
            "scope_id": None,
            "scope_name": None,
        }
    ]


def test_me_lists_role_once_with_all_its_scopes(client: TestClient, db: Session) -> None:
    f1 = Faculty(name="Факультет 1", code="F1")
    f2 = Faculty(name="Факультет 2", code="F2")
    db.add_all([f1, f2])
    db.flush()
    _scoped_user(
        db,
        "two.scopes@chnu.edu.ua",
        (perm.DISPATCHER, "faculty", f1.id),
        (perm.DISPATCHER, "faculty", f2.id),
    )
    headers = _login_headers(client, "two.scopes@chnu.edu.ua")

    body = client.get("/api/v1/auth/me", headers=headers).json()
    assert body["roles"] == [perm.DISPATCHER]
    assert sorted(a["scope_name"] for a in body["assignments"]) == ["Факультет 1", "Факультет 2"]


def test_me_level_of_super_admin(client: TestClient, auth_headers) -> None:
    body = client.get("/api/v1/auth/me", headers=auth_headers(perm.SUPER_ADMIN)).json()
    assert body["level"] == 100
