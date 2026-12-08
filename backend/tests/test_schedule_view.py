"""Розгортання шаблону розкладу на конкретні дати."""

from datetime import date

from sqlalchemy.orm import Session

from app.models import (
    CalendarException,
    ExceptionAction,
    ExceptionKind,
    Parity,
    Room,
    ScheduleEntry,
    ScheduleException,
    ScheduleGroup,
    ScheduleRoom,
    ScheduleStream,
    ScheduleSubgroup,
    ScheduleTeacher,
    Stream,
    StreamGroup,
    Subgroup,
    Teacher,
)
from app.services.schedule_view import (
    LessonStatus,
    Target,
    TargetKind,
    day_view,
    week_view,
)

# Семестр фікстури `reference` починається 01.09.2025 (понеділок):
# тиждень 1 — 01-07.09 (ODD), тиждень 2 — 08-14.09 (EVEN).
MONDAY_ODD = date(2025, 9, 1)
MONDAY_EVEN = date(2025, 9, 8)
WEDNESDAY_ODD = date(2025, 9, 3)


def _entry(
    db: Session,
    ref: dict,
    *,
    day_of_week: int = 1,
    parity: Parity = Parity.BOTH,
    pair: str = "pair1",
    group_ids: list[int] | None = None,
    subgroup_ids: list[int] | None = None,
    stream_ids: list[int] | None = None,
    teacher_ids: list[int] | None = None,
) -> ScheduleEntry:
    entry = ScheduleEntry(
        semester_id=ref["semester"],
        subject_id=ref["subject"],
        lesson_type_id=ref["lesson_type"],
        pair_time_id=ref[pair],
        day_of_week=day_of_week,
        week_parity=parity,
    )
    entry.groups = [ScheduleGroup(group_id=g) for g in (group_ids or [])]
    entry.subgroups = [ScheduleSubgroup(subgroup_id=s) for s in (subgroup_ids or [])]
    entry.streams = [ScheduleStream(stream_id=s) for s in (stream_ids or [])]
    entry.teachers = [ScheduleTeacher(teacher_id=t) for t in (teacher_ids or [ref["teacher"]])]
    entry.rooms = [ScheduleRoom(room_id=ref["room"])]
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def _group_target(ref: dict) -> Target:
    return Target(kind=TargetKind.GROUP, id=ref["group1"])


def test_parity_decides_whether_lesson_happens(db: Session, reference):
    _entry(db, reference, parity=Parity.ODD, group_ids=[reference["group1"]])

    odd = day_view(db, target=_group_target(reference), day=MONDAY_ODD)
    even = day_view(db, target=_group_target(reference), day=MONDAY_EVEN)

    assert odd.week_number == 1 and odd.parity is Parity.ODD
    assert [l.subject_name for l in odd.lessons] == ["Математичний аналіз"]
    assert even.week_number == 2 and even.parity is Parity.EVEN
    assert even.lessons == []


def test_both_parity_lesson_happens_every_week(db: Session, reference):
    _entry(db, reference, parity=Parity.BOTH, group_ids=[reference["group1"]])

    for day in (MONDAY_ODD, MONDAY_EVEN):
        view = day_view(db, target=_group_target(reference), day=day)
        assert len(view.lessons) == 1


def test_lesson_is_denormalized_for_display(db: Session, reference):
    _entry(db, reference, group_ids=[reference["group1"]])

    lesson = day_view(db, target=_group_target(reference), day=MONDAY_ODD).lessons[0]

    assert lesson.subject_name == "Математичний аналіз"
    assert lesson.lesson_type_name == "Лекція"
    assert [t.short_name for t in lesson.teachers] == ["Іваненко І."]
    assert [r.number for r in lesson.rooms] == ["А.203"]
    assert lesson.groups == ["121"]
    assert lesson.status is LessonStatus.NORMAL


def test_subgroup_filter_hides_other_subgroup(db: Session, reference):
    first = Subgroup(group_id=reference["group1"], name="1")
    second = Subgroup(group_id=reference["group1"], name="2")
    db.add_all([first, second])
    db.commit()

    _entry(db, reference, subgroup_ids=[first.id])
    _entry(db, reference, pair="pair2", subgroup_ids=[second.id])
    _entry(db, reference, day_of_week=2, group_ids=[reference["group1"]])

    view = day_view(db, target=_group_target(reference), day=MONDAY_ODD, subgroup_id=first.id)
    assert [l.subgroups for l in view.lessons] == [["1"]]

    # Без фільтра підгрупи видно обидві лабораторні.
    both = day_view(db, target=_group_target(reference), day=MONDAY_ODD)
    assert len(both.lessons) == 2


def test_whole_group_lesson_visible_with_subgroup_filter(db: Session, reference):
    subgroup = Subgroup(group_id=reference["group1"], name="1")
    db.add(subgroup)
    db.commit()
    _entry(db, reference, group_ids=[reference["group1"]])

    view = day_view(db, target=_group_target(reference), day=MONDAY_ODD, subgroup_id=subgroup.id)
    assert len(view.lessons) == 1


def test_stream_lesson_reaches_member_group(db: Session, reference):
    stream = Stream(name="КН-3")
    db.add(stream)
    db.flush()
    db.add(StreamGroup(stream_id=stream.id, group_id=reference["group1"]))
    db.commit()
    _entry(db, reference, stream_ids=[stream.id])

    view = day_view(db, target=_group_target(reference), day=MONDAY_ODD)
    assert [l.streams for l in view.lessons] == [["КН-3"]]


def test_holiday_closes_the_day(db: Session, reference):
    _entry(db, reference, group_ids=[reference["group1"]])
    db.add(
        CalendarException(
            semester_id=reference["semester"],
            kind=ExceptionKind.HOLIDAY,
            date_from=MONDAY_ODD,
            date_to=MONDAY_ODD,
            description="День знань",
        )
    )
    db.commit()

    view = day_view(db, target=_group_target(reference), day=MONDAY_ODD)
    assert view.is_working is False
    assert view.closed_reason == "День знань"
    assert view.lessons == []


def test_cancelled_lesson_is_shown_with_reason(db: Session, reference):
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    db.add(
        ScheduleException(
            entry_id=entry.id,
            action=ExceptionAction.CANCEL,
            on_date=MONDAY_ODD,
            reason="Семінар кафедри",
        )
    )
    db.commit()

    cancelled = day_view(db, target=_group_target(reference), day=MONDAY_ODD).lessons[0]
    assert cancelled.status is LessonStatus.CANCELLED
    assert cancelled.change_reason == "Семінар кафедри"

    # Наступного тижня заняття відбувається як завжди.
    next_week = day_view(db, target=_group_target(reference), day=MONDAY_EVEN).lessons[0]
    assert next_week.status is LessonStatus.NORMAL


def test_move_to_another_date_shows_on_both_days(db: Session, reference):
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    db.add(
        ScheduleException(
            entry_id=entry.id,
            action=ExceptionAction.MOVE,
            on_date=MONDAY_ODD,
            new_date=WEDNESDAY_ODD,
            new_pair_time_id=reference["pair2"],
            reason="Перенесення",
        )
    )
    db.commit()

    source = day_view(db, target=_group_target(reference), day=MONDAY_ODD).lessons[0]
    assert source.status is LessonStatus.MOVED_OUT
    assert source.moved_to == WEDNESDAY_ODD

    target = day_view(db, target=_group_target(reference), day=WEDNESDAY_ODD).lessons[0]
    assert target.status is LessonStatus.MOVED_IN
    assert target.moved_from == MONDAY_ODD
    assert target.pair_number == 2


def test_teacher_replacement_shows_substitute(db: Session, reference):
    substitute = Teacher(first_name="Олена", last_name="Петренко", short_name="Петренко О.")
    db.add(substitute)
    db.flush()
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    db.add(
        ScheduleException(
            entry_id=entry.id,
            action=ExceptionAction.REPLACE,
            on_date=MONDAY_ODD,
            new_teacher_id=substitute.id,
            reason="Відрядження",
        )
    )
    db.commit()

    lesson = day_view(db, target=_group_target(reference), day=MONDAY_ODD).lessons[0]
    assert lesson.status is LessonStatus.REPLACED
    assert [t.short_name for t in lesson.teachers] == ["Петренко О."]
    assert lesson.teachers[0].is_substitute is True

    # Заміна бачить пару у своєму розкладі.
    substitute_view = day_view(
        db, target=Target(kind=TargetKind.TEACHER, id=substitute.id), day=MONDAY_ODD
    )
    assert len(substitute_view.lessons) == 1


def test_week_view_keeps_workdays_and_adds_saturday_only_when_needed(db: Session, reference):
    _entry(db, reference, group_ids=[reference["group1"]])

    plain = week_view(db, target=_group_target(reference), day=MONDAY_ODD)
    assert [d.day_of_week for d in plain.days] == [1, 2, 3, 4, 5]
    assert plain.week_number == 1

    saturday_entry = _entry(db, reference, day_of_week=6, group_ids=[reference["group1"]])
    assert saturday_entry.day_of_week == 6
    with_saturday = week_view(db, target=_group_target(reference), day=MONDAY_ODD)
    assert [d.day_of_week for d in with_saturday.days] == [1, 2, 3, 4, 5, 6]


def test_date_outside_semester_is_reported(db: Session, reference):
    view = day_view(db, target=_group_target(reference), day=date(2026, 7, 1))
    assert view.is_working is False
    assert view.closed_reason == "Дата поза межами семестру"
    assert view.week_number is None


TUESDAY_ODD = date(2025, 9, 2)


def _second_room(db: Session, ref: dict) -> Room:
    room = Room(building_id=ref["building"], number="Б.101", normalized="б101")
    db.add(room)
    db.commit()
    return room


def _substitute(db: Session) -> Teacher:
    teacher = Teacher(first_name="Олена", last_name="Петренко", short_name="Петренко О.")
    db.add(teacher)
    db.commit()
    return teacher


def _teacher_target(teacher_id: int) -> Target:
    return Target(kind=TargetKind.TEACHER, id=teacher_id)


def _room_target(room_id: int) -> Target:
    return Target(kind=TargetKind.ROOM, id=room_id)


def test_substitute_sees_replacement_only_on_its_date(db: Session, reference):
    substitute = _substitute(db)
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    db.add(
        ScheduleException(
            entry_id=entry.id,
            action=ExceptionAction.REPLACE,
            on_date=MONDAY_ODD,
            new_teacher_id=substitute.id,
            reason="Відрядження",
        )
    )
    db.commit()

    on_date = day_view(db, target=_teacher_target(substitute.id), day=MONDAY_ODD).lessons
    assert [l.status for l in on_date] == [LessonStatus.REPLACED]

    # Заміна діє лише на свою дату: наступного тижня пара заміні не належить.
    assert day_view(db, target=_teacher_target(substitute.id), day=MONDAY_EVEN).lessons == []


def test_original_teacher_sees_replaced_lesson_then_normal(db: Session, reference):
    substitute = _substitute(db)
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    db.add(
        ScheduleException(
            entry_id=entry.id,
            action=ExceptionAction.REPLACE,
            on_date=MONDAY_ODD,
            new_teacher_id=substitute.id,
            reason="Відрядження",
        )
    )
    db.commit()
    original = _teacher_target(reference["teacher"])

    replaced = day_view(db, target=original, day=MONDAY_ODD).lessons[0]
    assert replaced.status is LessonStatus.REPLACED
    assert [t.id for t in replaced.teachers] == [substitute.id]

    assert day_view(db, target=original, day=MONDAY_EVEN).lessons[0].status is LessonStatus.NORMAL


def test_room_receiving_one_off_move_shows_only_on_that_date(db: Session, reference):
    other = _second_room(db, reference)
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    db.add(
        ScheduleException(
            entry_id=entry.id,
            action=ExceptionAction.MOVE,
            on_date=MONDAY_ODD,
            new_room_id=other.id,
            reason="Ремонт аудиторії",
        )
    )
    db.commit()

    moved = day_view(db, target=_room_target(other.id), day=MONDAY_ODD).lessons
    assert [l.status for l in moved] == [LessonStatus.SHIFTED]
    assert [r.number for r in moved[0].rooms] == ["Б.101"]
    assert day_view(db, target=_room_target(other.id), day=MONDAY_EVEN).lessons == []

    # Початкова аудиторія на цю дату бачить зсув, а не звичайну пару.
    original = _room_target(reference["room"])
    assert day_view(db, target=original, day=MONDAY_ODD).lessons[0].status is LessonStatus.SHIFTED
    assert day_view(db, target=original, day=MONDAY_EVEN).lessons[0].status is LessonStatus.NORMAL


def test_move_to_other_date_and_room_belongs_to_new_room_on_target_date(db: Session, reference):
    other = _second_room(db, reference)
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    db.add(
        ScheduleException(
            entry_id=entry.id,
            action=ExceptionAction.MOVE,
            on_date=MONDAY_ODD,
            new_date=WEDNESDAY_ODD,
            new_room_id=other.id,
            reason="Перенесення",
        )
    )
    db.commit()
    base_room = _room_target(reference["room"])
    new_room = _room_target(other.id)

    # Понеділок: пара вибула з початкової аудиторії, у новій її не бачать.
    assert [l.status for l in day_view(db, target=base_room, day=MONDAY_ODD).lessons] == [
        LessonStatus.MOVED_OUT
    ]
    assert day_view(db, target=new_room, day=MONDAY_ODD).lessons == []

    # Середа: пара в новій аудиторії, початкова її не має.
    assert [l.status for l in day_view(db, target=new_room, day=WEDNESDAY_ODD).lessons] == [
        LessonStatus.MOVED_IN
    ]
    assert day_view(db, target=base_room, day=WEDNESDAY_ODD).lessons == []


def test_added_lesson_taught_by_substitute_is_hidden_from_base_teacher(db: Session, reference):
    substitute = _substitute(db)
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    db.add(
        ScheduleException(
            entry_id=entry.id,
            action=ExceptionAction.ADD,
            on_date=TUESDAY_ODD,
            new_teacher_id=substitute.id,
            new_pair_time_id=reference["pair2"],
            reason="Додаткове заняття",
        )
    )
    db.commit()

    added = day_view(db, target=_teacher_target(substitute.id), day=TUESDAY_ODD).lessons
    assert [l.status for l in added] == [LessonStatus.ADDED]
    assert day_view(db, target=_teacher_target(reference["teacher"]), day=TUESDAY_ODD).lessons == []


# ---------- кілька появ одного заняття на одній даті ----------


def _exception(db: Session, **fields) -> ScheduleException:
    exc = ScheduleException(**fields)
    db.add(exc)
    db.commit()
    return exc


def _pairs(lessons) -> list[tuple[LessonStatus, int]]:
    return [(l.status, l.pair_number) for l in lessons]


def test_move_onto_pattern_date_at_other_pair_shows_both(db: Session, reference):
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    move = _exception(
        db, entry_id=entry.id, action=ExceptionAction.MOVE, on_date=MONDAY_ODD,
        new_date=MONDAY_EVEN, new_pair_time_id=reference["pair2"], reason="Перенесення",
    )
    group = _group_target(reference)

    target = day_view(db, target=group, day=MONDAY_EVEN).lessons
    assert _pairs(target) == [(LessonStatus.NORMAL, 1), (LessonStatus.MOVED_IN, 2)]
    assert target[0].exception_id is None
    assert target[1].exception_id == move.id
    assert target[1].moved_from == MONDAY_ODD

    source = day_view(db, target=group, day=MONDAY_ODD).lessons
    assert _pairs(source) == [(LessonStatus.MOVED_OUT, 1)]
    assert source[0].exception_id == move.id
    assert source[0].moved_to == MONDAY_EVEN


def test_add_on_pattern_day_at_other_pair_shows_both(db: Session, reference):
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    add = _exception(
        db, entry_id=entry.id, action=ExceptionAction.ADD, on_date=MONDAY_ODD,
        new_pair_time_id=reference["pair2"], reason="Додаткова",
    )

    lessons = day_view(db, target=_group_target(reference), day=MONDAY_ODD).lessons
    assert _pairs(lessons) == [(LessonStatus.NORMAL, 1), (LessonStatus.ADDED, 2)]
    assert lessons[1].exception_id == add.id
    assert lessons[0].exception_id is None


def test_two_adds_on_same_date_at_different_pairs_are_both_shown(db: Session, reference):
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    first = _exception(
        db, entry_id=entry.id, action=ExceptionAction.ADD, on_date=WEDNESDAY_ODD,
        new_pair_time_id=reference["pair1"],
    )
    second = _exception(
        db, entry_id=entry.id, action=ExceptionAction.ADD, on_date=WEDNESDAY_ODD,
        new_pair_time_id=reference["pair2"],
    )

    lessons = day_view(db, target=_group_target(reference), day=WEDNESDAY_ODD).lessons
    assert _pairs(lessons) == [(LessonStatus.ADDED, 1), (LessonStatus.ADDED, 2)]
    assert [l.exception_id for l in lessons] == [first.id, second.id]


def test_cancelled_regular_and_added_lesson_share_the_day(db: Session, reference):
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    cancel = _exception(
        db, entry_id=entry.id, action=ExceptionAction.CANCEL, on_date=MONDAY_ODD,
        reason="Карантин",
    )
    add = _exception(
        db, entry_id=entry.id, action=ExceptionAction.ADD, on_date=MONDAY_ODD,
    )

    lessons = day_view(db, target=_group_target(reference), day=MONDAY_ODD).lessons
    assert _pairs(lessons) == [(LessonStatus.CANCELLED, 1), (LessonStatus.ADDED, 1)]
    assert [l.exception_id for l in lessons] == [cancel.id, add.id]


def test_week_view_lists_every_occurrence_of_the_day(db: Session, reference):
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    _exception(
        db, entry_id=entry.id, action=ExceptionAction.ADD, on_date=MONDAY_EVEN,
        new_pair_time_id=reference["pair2"],
    )

    week = week_view(db, target=_group_target(reference), day=MONDAY_EVEN)
    monday = week.days[0]
    assert monday.day == MONDAY_EVEN
    assert _pairs(monday.lessons) == [(LessonStatus.NORMAL, 1), (LessonStatus.ADDED, 2)]


def test_teacher_sees_added_occurrence_with_its_own_teacher(db: Session, reference):
    substitute = _substitute(db)
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    _exception(
        db, entry_id=entry.id, action=ExceptionAction.ADD, on_date=MONDAY_ODD,
        new_pair_time_id=reference["pair2"], new_teacher_id=substitute.id,
    )

    base = day_view(db, target=_teacher_target(reference["teacher"]), day=MONDAY_ODD).lessons
    assert _pairs(base) == [(LessonStatus.NORMAL, 1)]

    sub = day_view(db, target=_teacher_target(substitute.id), day=MONDAY_ODD).lessons
    assert _pairs(sub) == [(LessonStatus.ADDED, 2)]


def test_teacher_sees_moved_in_occurrence_on_target_date(db: Session, reference):
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    _exception(
        db, entry_id=entry.id, action=ExceptionAction.MOVE, on_date=MONDAY_ODD,
        new_date=MONDAY_EVEN, new_pair_time_id=reference["pair2"],
    )

    teacher = _teacher_target(reference["teacher"])
    assert _pairs(day_view(db, target=teacher, day=MONDAY_EVEN).lessons) == [
        (LessonStatus.NORMAL, 1),
        (LessonStatus.MOVED_IN, 2),
    ]
    assert _pairs(day_view(db, target=teacher, day=MONDAY_ODD).lessons) == [
        (LessonStatus.MOVED_OUT, 1)
    ]


def test_room_sees_only_the_occurrence_held_in_it(db: Session, reference):
    other = _second_room(db, reference)
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    _exception(
        db, entry_id=entry.id, action=ExceptionAction.MOVE, on_date=MONDAY_ODD,
        new_date=MONDAY_EVEN, new_pair_time_id=reference["pair2"], new_room_id=other.id,
    )
    base_room = _room_target(reference["room"])
    new_room = _room_target(other.id)

    # Перенесена пара йде в іншій аудиторії: початкова бачить лише звичайну пару.
    assert _pairs(day_view(db, target=base_room, day=MONDAY_EVEN).lessons) == [
        (LessonStatus.NORMAL, 1)
    ]
    assert _pairs(day_view(db, target=new_room, day=MONDAY_EVEN).lessons) == [
        (LessonStatus.MOVED_IN, 2)
    ]
    assert day_view(db, target=new_room, day=MONDAY_ODD).lessons == []


# ---------- перенесення із заміною викладача ----------


def test_move_in_place_with_substitute_shows_substitute_teacher(db: Session, reference):
    substitute = _substitute(db)
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    _exception(
        db, entry_id=entry.id, action=ExceptionAction.MOVE, on_date=MONDAY_ODD,
        new_pair_time_id=reference["pair2"], new_teacher_id=substitute.id,
    )

    lessons = day_view(db, target=_group_target(reference), day=MONDAY_ODD).lessons
    assert _pairs(lessons) == [(LessonStatus.SHIFTED, 2)]
    assert [(t.id, t.is_substitute) for t in lessons[0].teachers] == [(substitute.id, True)]

    sub = day_view(db, target=_teacher_target(substitute.id), day=MONDAY_ODD).lessons
    assert _pairs(sub) == [(LessonStatus.SHIFTED, 2)]
    # Наступного тижня заміна не діє.
    assert day_view(db, target=_teacher_target(substitute.id), day=MONDAY_EVEN).lessons == []


def test_move_to_other_date_with_substitute_belongs_to_substitute_on_target_date(
    db: Session, reference
):
    substitute = _substitute(db)
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    _exception(
        db, entry_id=entry.id, action=ExceptionAction.MOVE, on_date=MONDAY_ODD,
        new_date=WEDNESDAY_ODD, new_teacher_id=substitute.id,
    )
    sub = _teacher_target(substitute.id)
    base = _teacher_target(reference["teacher"])

    moved_in = day_view(db, target=sub, day=WEDNESDAY_ODD).lessons
    assert _pairs(moved_in) == [(LessonStatus.MOVED_IN, 1)]
    assert [(t.id, t.is_substitute) for t in moved_in[0].teachers] == [(substitute.id, True)]

    # Базовий викладач на даті перенесення пару не бачить: її веде заміна.
    assert day_view(db, target=base, day=WEDNESDAY_ODD).lessons == []
    # На початковій даті пару бачить базовий викладач (вона перенесена звідти),
    # а заміна — ще ні: там пари немає.
    assert _pairs(day_view(db, target=base, day=MONDAY_ODD).lessons) == [
        (LessonStatus.MOVED_OUT, 1)
    ]
    assert day_view(db, target=sub, day=MONDAY_ODD).lessons == []


def test_move_without_substitute_keeps_base_teacher(db: Session, reference):
    """Без new_teacher_id перенесене заняття лишається за базовим викладачем."""
    entry = _entry(db, reference, group_ids=[reference["group1"]])
    _exception(
        db, entry_id=entry.id, action=ExceptionAction.MOVE, on_date=MONDAY_ODD,
        new_date=WEDNESDAY_ODD,
    )

    moved_in = day_view(db, target=_teacher_target(reference["teacher"]), day=WEDNESDAY_ODD)
    assert _pairs(moved_in.lessons) == [(LessonStatus.MOVED_IN, 1)]
    assert [t.is_substitute for t in moved_in.lessons[0].teachers] == [False]
