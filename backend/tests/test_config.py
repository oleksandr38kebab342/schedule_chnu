"""Захист production: відмова стартувати з небезпечними значеннями, гейт демо-даних, адмін не скидається."""

import pytest
from sqlalchemy import select

from app.core.config import (
    DEFAULT_JWT_SECRET,
    DEFAULT_SEED_ADMIN_PASSWORD,
    Settings,
    production_config_errors,
    validate_production_settings,
)
from app.core.config import settings as global_settings
from app.models import Role
from scripts import bootstrap, seed

STRONG_SECRET = "x" * 40


def _prod(**over) -> Settings:
    values = {
        "environment": "production",
        "jwt_secret": STRONG_SECRET,
        "seed_admin_password": "Strong-admin-pass-42",
        "seed_demo": False,
    }
    values.update(over)
    return Settings(**values)


def test_production_with_default_jwt_secret_refuses_to_start() -> None:
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        validate_production_settings(_prod(jwt_secret=DEFAULT_JWT_SECRET))


def test_production_with_short_jwt_secret_refuses_to_start() -> None:
    with pytest.raises(RuntimeError, match="32"):
        validate_production_settings(_prod(jwt_secret="short-secret"))


def test_production_with_default_admin_password_refuses_to_start() -> None:
    with pytest.raises(RuntimeError, match="SEED_ADMIN_PASSWORD"):
        validate_production_settings(_prod(seed_admin_password=DEFAULT_SEED_ADMIN_PASSWORD))


def test_production_with_demo_seed_refuses_to_start() -> None:
    with pytest.raises(RuntimeError, match="SEED_DEMO"):
        validate_production_settings(_prod(seed_demo=True))


def test_production_reports_all_problems_at_once() -> None:
    errors = production_config_errors(
        _prod(jwt_secret=DEFAULT_JWT_SECRET, seed_admin_password=DEFAULT_SEED_ADMIN_PASSWORD)
    )
    assert len(errors) == 2


def test_production_with_strong_settings_starts() -> None:
    validate_production_settings(_prod())


def test_development_keeps_defaults_working() -> None:
    dev = Settings(environment="development", seed_demo=True)
    assert production_config_errors(dev) == []
    validate_production_settings(dev)


def test_jwt_length_is_checked_in_bytes() -> None:
    # 32 символи кирилиці — це 64 байти, тож формально достатньо.
    validate_production_settings(_prod(jwt_secret="я" * 32))


def test_demo_seed_is_off_by_default() -> None:
    assert Settings().seed_demo is False


def test_bootstrap_skips_demo_when_seed_demo_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[str] = []
    monkeypatch.setattr(bootstrap.seed, "main", lambda: None)
    monkeypatch.setattr(bootstrap.seed_demo, "main", lambda: called.append("demo"))
    monkeypatch.setattr(global_settings, "seed_demo", False)

    bootstrap.main()
    assert called == []


def test_bootstrap_seeds_demo_only_into_empty_database(
    db, monkeypatch: pytest.MonkeyPatch, reference
) -> None:
    called: list[str] = []
    monkeypatch.setattr(bootstrap.seed, "main", lambda: None)
    monkeypatch.setattr(bootstrap.seed_demo, "main", lambda: called.append("demo"))
    monkeypatch.setattr(global_settings, "seed_demo", True)

    class _Session:
        def __enter__(self):
            return db

        def __exit__(self, *_exc) -> bool:
            return False

    monkeypatch.setattr(bootstrap, "SessionLocal", lambda: _Session())

    # У фікстурі reference вже є група — демо не перезаписуємо.
    bootstrap.main()
    assert called == []

    db.query(bootstrap.Group).delete()
    db.commit()
    bootstrap.main()
    assert called == ["demo"]


def test_bootstrap_refreshes_demo_when_requested(
    db, monkeypatch: pytest.MonkeyPatch, reference
) -> None:
    called: list[str] = []
    monkeypatch.setattr(bootstrap.seed, "main", lambda: None)
    monkeypatch.setattr(bootstrap.seed_demo, "main", lambda: called.append("demo"))
    monkeypatch.setattr(global_settings, "seed_demo", True)
    monkeypatch.setattr(global_settings, "seed_demo_refresh", True)

    class _Session:
        def __enter__(self):
            return db

        def __exit__(self, *_exc) -> bool:
            return False

    monkeypatch.setattr(bootstrap, "SessionLocal", lambda: _Session())

    # Групи вже є, але SEED_DEMO_REFRESH=1 просить перезаписати розклад.
    bootstrap.main()
    assert called == ["demo"]


def test_restart_does_not_reset_existing_admin_password(
    db, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(global_settings, "seed_admin_password", "first-pass-123")
    roles = {r.code: r for r in db.scalars(select(Role))}
    admin, created = seed.ensure_admin(db, roles)
    db.commit()
    assert created is True
    first_hash = admin.password_hash

    # Наступний старт із іншим SEED_ADMIN_PASSWORD не має змінювати вже створеного адміна.
    monkeypatch.setattr(global_settings, "seed_admin_password", "second-pass-456")
    again, created_again = seed.ensure_admin(db, roles)
    db.commit()
    assert created_again is False
    assert again.password_hash == first_hash
