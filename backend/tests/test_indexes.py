"""Індекси під гарячі читання розкладу (міграція 0004).

Перевіряємо три речі: що моделі декларують очікувані індекси, що створені
таблиці в SQLite мають ті самі індекси, і що міграція 0004 оборотна
(upgrade/downgrade на SQLite через alembic Operations).
"""

import importlib.util
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import Engine

from app.models import Base

MIGRATION_PATH = (
    Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0004_performance_indexes.py"
)

# Нові індекси: таблиця -> {назва: колонки}. Саме їх обслуговують запити
# schedule_view (_target_entry_ids, _load_context), conflicts.detect_conflicts,
# schedule.py (списки за семестром, винятки за заняттям) та audit.list_logs.
EXPECTED_INDEXES: dict[str, dict[str, tuple[str, ...]]] = {
    "schedule_entries": {
        "ix_schedule_entries_semester_day_pair": ("semester_id", "day_of_week", "pair_time_id"),
    },
    "schedule_groups": {"ix_schedule_groups_group_entry": ("group_id", "entry_id")},
    "schedule_teachers": {"ix_schedule_teachers_teacher_entry": ("teacher_id", "entry_id")},
    "schedule_rooms": {"ix_schedule_rooms_room_entry": ("room_id", "entry_id")},
    "schedule_subgroups": {"ix_schedule_subgroups_subgroup_entry": ("subgroup_id", "entry_id")},
    "schedule_streams": {"ix_schedule_streams_stream_entry": ("stream_id", "entry_id")},
    "stream_groups": {"ix_stream_groups_group_stream": ("group_id", "stream_id")},
    "schedule_exceptions": {
        "ix_schedule_exceptions_entry_on_date": ("entry_id", "on_date"),
        "ix_schedule_exceptions_new_teacher_id": ("new_teacher_id",),
        "ix_schedule_exceptions_new_room_id": ("new_room_id",),
    },
    "semesters": {"ix_semesters_start_end_date": ("start_date", "end_date")},
    "audit_logs": {"ix_audit_logs_entity_type_entity_id": ("entity_type", "entity_id")},
}

# Одноколонкові індекси, що стали префіксами композитів і прибрані міграцією.
REMOVED_INDEXES: dict[str, str] = {
    "schedule_entries": "ix_schedule_entries_semester_id",
    "schedule_groups": "ix_schedule_groups_group_id",
    "schedule_teachers": "ix_schedule_teachers_teacher_id",
    "schedule_rooms": "ix_schedule_rooms_room_id",
    "schedule_subgroups": "ix_schedule_subgroups_subgroup_id",
    "schedule_streams": "ix_schedule_streams_stream_id",
    "stream_groups": "ix_stream_groups_group_id",
    "schedule_exceptions": "ix_schedule_exceptions_entry_id",
    "audit_logs": "ix_audit_logs_entity_type",
}


def _index_snapshot(conn_or_engine) -> set[tuple[str, str, tuple[str, ...]]]:
    insp = inspect(conn_or_engine)
    snap: set[tuple[str, str, tuple[str, ...]]] = set()
    for table in insp.get_table_names():
        for ix in insp.get_indexes(table):
            snap.add((table, ix["name"], tuple(ix["column_names"])))
    return snap


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_0004", MIGRATION_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def sqlite_engine(tmp_path: Path) -> Iterator[Engine]:
    engine = create_engine(f"sqlite:///{tmp_path / 'indexes.db'}")
    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


def test_models_declare_expected_indexes() -> None:
    for table, expected in EXPECTED_INDEXES.items():
        declared = {
            ix.name: tuple(c.name for c in ix.columns)
            for ix in Base.metadata.tables[table].indexes
        }
        for name, cols in expected.items():
            assert declared.get(name) == cols, f"{table}: очікувався {name} {cols}"


def test_removed_single_column_indexes_are_not_declared() -> None:
    for table, name in REMOVED_INDEXES.items():
        declared = {ix.name for ix in Base.metadata.tables[table].indexes}
        assert name not in declared, f"{table}: {name} мав бути прибраний"


def test_create_all_on_sqlite_creates_expected_indexes(sqlite_engine: Engine) -> None:
    snap = _index_snapshot(sqlite_engine)
    for table, expected in EXPECTED_INDEXES.items():
        for name, cols in expected.items():
            assert (table, name, cols) in snap, f"SQLite: немає {name} на {table}"
    for table, name in REMOVED_INDEXES.items():
        assert not any(t == table and n == name for t, n, _ in snap)


def test_migration_0004_declares_chain_position() -> None:
    module = _load_migration()
    assert module.revision == "0004"
    assert module.down_revision == "9c1f0d7ab254"


def test_migration_0004_downgrade_and_upgrade_round_trip(sqlite_engine: Engine) -> None:
    """Схема з моделей уже відповідає стану після 0004; відкочуємо і накочуємо назад."""
    module = _load_migration()
    head_snapshot = _index_snapshot(sqlite_engine)

    with sqlite_engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            module.downgrade()

    down_snapshot = _index_snapshot(sqlite_engine)
    for table, name in REMOVED_INDEXES.items():
        assert any(t == table and n == name for t, n, _ in down_snapshot), (
            f"downgrade не відновив {name}"
        )
    for table, expected in EXPECTED_INDEXES.items():
        for name in expected:
            assert not any(n == name for _, n, _ in down_snapshot), f"downgrade лишив {name}"

    with sqlite_engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            module.upgrade()

    assert _index_snapshot(sqlite_engine) == head_snapshot
