import pytest
from sqlalchemy import event

from app.models import (
    ConflictKind,
    ConflictSeverity,
    Parity,
    ScheduleEntry,
    ScheduleGroup,
    ScheduleRoom,
    ScheduleStream,
    ScheduleSubgroup,
    ScheduleTeacher,
    Stream,
    StreamGroup,
    Subgroup,
)
from app.services.conflicts import detect_conflicts, parity_overlaps


@pytest.mark.parametrize(
    "a,b,expected",
    [
        (Parity.ODD, Parity.ODD, True),
        (Parity.EVEN, Parity.EVEN, True),
        (Parity.ODD, Parity.EVEN, False),
        (Parity.EVEN, Parity.ODD, False),
        (Parity.BOTH, Parity.ODD, True),
        (Parity.BOTH, Parity.EVEN, True),
        (Parity.BOTH, Parity.BOTH, True),
    ],
)
def test_parity_table(a, b, expected):
    assert parity_overlaps(a, b) is expected


def _entry(db, parity, *, teachers=(), rooms=(), groups=(), day=1, pair=1, semester_id=1):
    entry = ScheduleEntry(
        semester_id=semester_id,
        subject_id=1,
        lesson_type_id=1,
        pair_time_id=pair,
        day_of_week=day,
        week_parity=parity,
    )
    entry.teachers = [ScheduleTeacher(teacher_id=t) for t in teachers]
    entry.rooms = [ScheduleRoom(room_id=r) for r in rooms]
    entry.groups = [ScheduleGroup(group_id=g) for g in groups]
    db.add(entry)
    db.flush()
    return entry


def test_same_room_same_parity_is_error(db):
    _entry(db, Parity.ODD, rooms=[10])
    new = _entry(db, Parity.ODD, rooms=[10])
    conflicts = detect_conflicts(db, new)
    assert len(conflicts) == 1
    assert conflicts[0].severity is ConflictSeverity.ERROR
    assert conflicts[0].resource_id == 10


def test_odd_and_even_do_not_conflict(db):
    _entry(db, Parity.ODD, rooms=[10], teachers=[5])
    new = _entry(db, Parity.EVEN, rooms=[10], teachers=[5])
    assert detect_conflicts(db, new) == []


def test_both_conflicts_with_odd(db):
    _entry(db, Parity.ODD, teachers=[7])
    new = _entry(db, Parity.BOTH, teachers=[7])
    conflicts = detect_conflicts(db, new)
    assert len(conflicts) == 1
    assert conflicts[0].resource_id == 7


def test_group_overlap_is_warning_not_error(db):
    _entry(db, Parity.ODD, groups=[3])
    new = _entry(db, Parity.ODD, groups=[3])
    conflicts = detect_conflicts(db, new)
    assert len(conflicts) == 1
    assert conflicts[0].severity is ConflictSeverity.WARNING


def test_different_pair_no_conflict(db):
    _entry(db, Parity.ODD, rooms=[10], pair=1)
    new = _entry(db, Parity.ODD, rooms=[10], pair=2)
    assert detect_conflicts(db, new) == []


def test_different_day_no_conflict(db):
    _entry(db, Parity.ODD, rooms=[10], day=1)
    new = _entry(db, Parity.ODD, rooms=[10], day=2)
    assert detect_conflicts(db, new) == []


def test_different_semester_no_conflict(db):
    _entry(db, Parity.ODD, rooms=[10], semester_id=1)
    new = _entry(db, Parity.ODD, rooms=[10], semester_id=2)
    assert detect_conflicts(db, new) == []


def test_multiple_shared_resources_reported_separately(db):
    _entry(db, Parity.ODD, teachers=[1], rooms=[2])
    new = _entry(db, Parity.ODD, teachers=[1], rooms=[2])
    conflicts = detect_conflicts(db, new)
    kinds = {c.kind.value for c in conflicts}
    assert kinds == {"TEACHER", "ROOM"}


# ---------- групи: потоки, підгрупи, бульк-завантаження ----------

def _group_entry(db, ref, *, parity=Parity.ODD, groups=(), subgroups=(), streams=()):
    entry = ScheduleEntry(
        semester_id=ref["semester"],
        subject_id=ref["subject"],
        lesson_type_id=ref["lesson_type"],
        pair_time_id=ref["pair1"],
        day_of_week=1,
        week_parity=parity,
    )
    entry.groups = [ScheduleGroup(group_id=g) for g in groups]
    entry.subgroups = [ScheduleSubgroup(subgroup_id=s) for s in subgroups]
    entry.streams = [ScheduleStream(stream_id=s) for s in streams]
    db.add(entry)
    db.flush()
    return entry


def _stream_with(db, ref, name, group_ids):
    stream = Stream(name=name)
    db.add(stream)
    db.flush()
    for g in group_ids:
        db.add(StreamGroup(stream_id=stream.id, group_id=g))
    db.flush()
    return stream.id


def _subgroup(db, group_id, name):
    sub = Subgroup(group_id=group_id, name=name)
    db.add(sub)
    db.flush()
    return sub.id


def _group_conflicts(conflicts):
    return [c for c in conflicts if c.kind is ConflictKind.GROUP]


def test_stream_lesson_conflicts_with_member_group_lesson(db, reference):
    g1 = reference["group1"]
    stream_id = _stream_with(db, reference, "КН-3", [g1])
    existing = _group_entry(db, reference, streams=[stream_id])
    new = _group_entry(db, reference, groups=[g1])

    conflicts = detect_conflicts(db, new)
    assert len(conflicts) == 1
    assert conflicts[0].kind is ConflictKind.GROUP
    assert conflicts[0].resource_id == g1
    assert conflicts[0].other_entry_id == existing.id
    assert conflicts[0].severity is ConflictSeverity.WARNING


def test_stream_without_group_does_not_conflict(db, reference):
    stream_id = _stream_with(db, reference, "КН-4", [reference["group2"]])
    _group_entry(db, reference, streams=[stream_id])
    new = _group_entry(db, reference, groups=[reference["group1"]])
    assert detect_conflicts(db, new) == []


def test_whole_group_conflicts_with_subgroup_of_it(db, reference):
    g1 = reference["group1"]
    sub1 = _subgroup(db, g1, "1")
    existing = _group_entry(db, reference, subgroups=[sub1])
    new = _group_entry(db, reference, groups=[g1])

    conflicts = _group_conflicts(detect_conflicts(db, new))
    assert len(conflicts) == 1
    assert conflicts[0].resource_id == g1
    assert conflicts[0].other_entry_id == existing.id


def test_parallel_subgroups_of_same_group_do_not_conflict(db, reference):
    g1 = reference["group1"]
    sub1 = _subgroup(db, g1, "1")
    sub2 = _subgroup(db, g1, "2")
    _group_entry(db, reference, subgroups=[sub1])
    new = _group_entry(db, reference, subgroups=[sub2])
    assert detect_conflicts(db, new) == []


def test_same_subgroup_twice_is_subgroup_conflict_only(db, reference):
    g1 = reference["group1"]
    sub1 = _subgroup(db, g1, "1")
    _group_entry(db, reference, subgroups=[sub1])
    new = _group_entry(db, reference, subgroups=[sub1])

    conflicts = detect_conflicts(db, new)
    assert [c.kind for c in conflicts] == [ConflictKind.SUBGROUP]
    assert conflicts[0].resource_id == sub1


def test_stream_conflict_respects_parity(db, reference):
    g1 = reference["group1"]
    stream_id = _stream_with(db, reference, "КН-5", [g1])
    _group_entry(db, reference, parity=Parity.ODD, streams=[stream_id])
    new = _group_entry(db, reference, parity=Parity.EVEN, groups=[g1])
    assert detect_conflicts(db, new) == []


def test_group_membership_is_loaded_in_bulk(db, reference):
    """Кількість SQL-запитів не залежить від числа кандидатів (немає N+1)."""
    g1 = reference["group1"]
    stream_id = _stream_with(db, reference, "КН-6", [g1])
    sub1 = _subgroup(db, g1, "1")

    def count_queries(n_candidates: int) -> int:
        for _ in range(n_candidates):
            _group_entry(db, reference, streams=[stream_id], subgroups=[sub1])
        new = _group_entry(db, reference, groups=[g1])
        statements: list[str] = []

        def record(conn, cursor, statement, *args):
            statements.append(statement)

        engine = db.get_bind()
        event.listen(engine, "before_cursor_execute", record)
        try:
            detect_conflicts(db, new)
        finally:
            event.remove(engine, "before_cursor_execute", record)
        return len(statements)

    few = count_queries(2)
    many = count_queries(8)
    assert many == few
