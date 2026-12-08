"""Міграція 0006: дедуплікація змін основного заняття перед частковим унікальним індексом.

На SQLite через alembic Operations перевіряємо, що: дублікати без очищення не дають
створити індекс; міграція лишає по одній зміні на (заняття, дату) з найбільшим id;
додаткові заняття (ADD) і зміни інших занять не чіпає; downgrade/upgrade оборотні.
"""

import importlib.util
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Base, ExceptionAction, ScheduleException

MIGRATION_PATH = (
    Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0006_schedule_regular_change_unique.py"
)
INDEX = "uq_schedule_exceptions_regular_change"
DAY_A = date(2025, 9, 1)
DAY_B = date(2025, 9, 8)


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_0006", MIGRATION_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def legacy_engine(tmp_path: Path) -> Iterator[Engine]:
    """Схема до 0006: таблиці є, індексу ще немає, а дублікати вже накопичились."""
    engine = create_engine(f"sqlite:///{tmp_path / 'm0006.db'}")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text(f"DROP INDEX {INDEX}"))
    try:
        yield engine
    finally:
        engine.dispose()


def _add(session: Session, entry_id: int, action: ExceptionAction, on_date: date) -> int:
    exc = ScheduleException(entry_id=entry_id, action=action, on_date=on_date)
    session.add(exc)
    session.flush()
    return exc.id


def _seed_duplicates(engine: Engine) -> dict[str, int]:
    """Повертає id рядків за міткою; лишитися мають ті, що позначені як keep_*."""
    ids: dict[str, int] = {}
    with Session(engine) as session:
        ids["a_cancel_old"] = _add(session, 1, ExceptionAction.CANCEL, DAY_A)
        ids["a_move_mid"] = _add(session, 1, ExceptionAction.MOVE, DAY_A)
        ids["a_replace_new"] = _add(session, 1, ExceptionAction.REPLACE, DAY_A)  # keep
        ids["a_add_1"] = _add(session, 1, ExceptionAction.ADD, DAY_A)  # keep: ADD не чіпаємо
        ids["a_add_2"] = _add(session, 1, ExceptionAction.ADD, DAY_A)  # keep
        ids["b_single"] = _add(session, 1, ExceptionAction.CANCEL, DAY_B)  # keep
        ids["other_entry_old"] = _add(session, 2, ExceptionAction.CANCEL, DAY_A)
        ids["other_entry_new"] = _add(session, 2, ExceptionAction.MOVE, DAY_A)  # keep
        session.commit()
    return ids


def _remaining_ids(engine: Engine) -> set[int]:
    with Session(engine) as session:
        return set(session.scalars(select(ScheduleException.id)))


def _index_names(engine: Engine) -> set[str]:
    return {ix["name"] for ix in inspect(engine).get_indexes("schedule_exceptions")}


def test_duplicates_block_the_unique_index(legacy_engine: Engine) -> None:
    _seed_duplicates(legacy_engine)
    with pytest.raises(IntegrityError):
        with legacy_engine.begin() as conn:
            conn.execute(
                text(
                    f"CREATE UNIQUE INDEX {INDEX} ON schedule_exceptions (entry_id, on_date) "
                    "WHERE action <> 'ADD'"
                )
            )


def test_upgrade_keeps_latest_regular_change_per_date(legacy_engine: Engine) -> None:
    ids = _seed_duplicates(legacy_engine)
    module = _load_migration()

    with legacy_engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            module.upgrade()

    assert _remaining_ids(legacy_engine) == {
        ids["a_replace_new"],
        ids["a_add_1"],
        ids["a_add_2"],
        ids["b_single"],
        ids["other_entry_new"],
    }
    assert INDEX in _index_names(legacy_engine)


def test_upgrade_on_clean_data_changes_nothing(legacy_engine: Engine) -> None:
    with Session(legacy_engine) as session:
        keep = [
            _add(session, 1, ExceptionAction.CANCEL, DAY_A),
            _add(session, 1, ExceptionAction.ADD, DAY_A),
            _add(session, 2, ExceptionAction.MOVE, DAY_A),
        ]
        session.commit()
    module = _load_migration()

    with legacy_engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            module.upgrade()

    assert _remaining_ids(legacy_engine) == set(keep)
    assert INDEX in _index_names(legacy_engine)


def test_migration_downgrade_and_upgrade_round_trip(legacy_engine: Engine) -> None:
    module = _load_migration()
    with legacy_engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            module.upgrade()
    assert INDEX in _index_names(legacy_engine)

    with legacy_engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            module.downgrade()
    assert INDEX not in _index_names(legacy_engine)

    with legacy_engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            module.upgrade()
    assert INDEX in _index_names(legacy_engine)


def test_migration_declares_chain_position() -> None:
    module = _load_migration()
    assert module.revision == "0006"
    assert module.down_revision == "0005"
