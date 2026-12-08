"""Виявлення конфліктів розкладу (ТЗ, розділ 104).

Два заняття конфліктують, якщо збігаються семестр, день тижня, номер пари,
перетинаються за парністю тижнів і ділять спільний ресурс (викладача,
аудиторію, групу або підгрупу).

Таблиця парності:
    ODD  + ODD   -> конфлікт
    EVEN + EVEN  -> конфлікт
    BOTH + будь-що -> конфлікт
    ODD  + EVEN  -> НЕ конфлікт (різні тижні)
"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    ConflictKind,
    ConflictSeverity,
    Parity,
    ScheduleEntry,
    StreamGroup,
    Subgroup,
)


def parity_overlaps(a: Parity, b: Parity) -> bool:
    if a is Parity.BOTH or b is Parity.BOTH:
        return True
    return a is b


@dataclass(frozen=True)
class Conflict:
    other_entry_id: int
    kind: ConflictKind
    severity: ConflictSeverity
    resource_id: int
    details: str


def _resource_ids(entry: ScheduleEntry, kind: ConflictKind) -> set[int]:
    """Прямі ресурси заняття. Групи сюди не входять: див. _GroupScope."""
    if kind is ConflictKind.TEACHER:
        return {link.teacher_id for link in entry.teachers}
    if kind is ConflictKind.ROOM:
        return {link.room_id for link in entry.rooms}
    if kind is ConflictKind.SUBGROUP:
        return {link.subgroup_id for link in entry.subgroups}
    return set()


@dataclass(frozen=True)
class _GroupScope:
    """Групи, яких стосується заняття.

    whole — групи, що відвідують пару цілком (пряма прив'язка або потік, що
    містить групу); subgroups — для груп, де пара лише для окремих підгруп,
    множина підгруп цього заняття.
    """

    whole: frozenset[int]
    subgroups: dict[int, frozenset[int]]

    @property
    def groups(self) -> frozenset[int]:
        return self.whole | frozenset(self.subgroups)


def _load_membership(
    db: Session, entries: list[ScheduleEntry]
) -> tuple[dict[int, set[int]], dict[int, int]]:
    """Склад потоків і батьківські групи підгруп — двома запитами на весь виклик."""
    stream_ids = {link.stream_id for e in entries for link in e.streams}
    subgroup_ids = {link.subgroup_id for e in entries for link in e.subgroups}

    stream_groups: dict[int, set[int]] = {}
    if stream_ids:
        rows = db.execute(
            select(StreamGroup.stream_id, StreamGroup.group_id).where(
                StreamGroup.stream_id.in_(stream_ids)
            )
        )
        for stream_id, group_id in rows:
            stream_groups.setdefault(stream_id, set()).add(group_id)

    subgroup_parent: dict[int, int] = {}
    if subgroup_ids:
        rows = db.execute(
            select(Subgroup.id, Subgroup.group_id).where(Subgroup.id.in_(subgroup_ids))
        )
        subgroup_parent = {sub_id: group_id for sub_id, group_id in rows}

    return stream_groups, subgroup_parent


def _group_scope(
    entry: ScheduleEntry,
    stream_groups: dict[int, set[int]],
    subgroup_parent: dict[int, int],
) -> _GroupScope:
    whole = {link.group_id for link in entry.groups}
    for link in entry.streams:
        whole |= stream_groups.get(link.stream_id, set())

    subgroups: dict[int, set[int]] = {}
    for link in entry.subgroups:
        parent = subgroup_parent.get(link.subgroup_id)
        if parent is not None:
            subgroups.setdefault(parent, set()).add(link.subgroup_id)

    return _GroupScope(
        whole=frozenset(whole),
        subgroups={g: frozenset(subs) for g, subs in subgroups.items()},
    )


def _group_conflicts(a: _GroupScope, b: _GroupScope) -> set[int]:
    """Групи, на яких два заняття конфліктують.

    Конфлікт, якщо хоча б одне заняття йде на групу цілком. Два заняття лише для
    підгруп однієї групи — не конфлікт: паралельні лабораторні є нормою. Той
    самий підгруп двічі дає SUBGROUP-конфлікт (перевіряється окремо).
    """
    return {g for g in a.groups & b.groups if g in a.whole or g in b.whole}


# Один і той самий викладач/аудиторія у двох парах одночасно — це помилка;
# збіг групи ще може бути свідомим (потік), тому ватага нижча.
_SEVERITY = {
    ConflictKind.TEACHER: ConflictSeverity.ERROR,
    ConflictKind.ROOM: ConflictSeverity.ERROR,
    ConflictKind.GROUP: ConflictSeverity.WARNING,
    ConflictKind.SUBGROUP: ConflictSeverity.WARNING,
}

_LABEL = {
    ConflictKind.TEACHER: "викладач",
    ConflictKind.ROOM: "аудиторія",
    ConflictKind.GROUP: "група",
    ConflictKind.SUBGROUP: "підгрупа",
}


def detect_conflicts(db: Session, entry: ScheduleEntry) -> list[Conflict]:
    """Шукає конфлікти заняття з іншими заняттями того ж часового слоту.

    Групи розгортаються: заняття потоку стосується всіх груп потоку, заняття
    підгрупи — її батьківської групи. Склад потоків і підгруп завантажується
    одним набором запитів на весь виклик, а не по кожному кандидату.
    """
    candidates = db.scalars(
        select(ScheduleEntry).where(
            ScheduleEntry.semester_id == entry.semester_id,
            ScheduleEntry.day_of_week == entry.day_of_week,
            ScheduleEntry.pair_time_id == entry.pair_time_id,
            ScheduleEntry.id != entry.id,
        )
    ).all()
    if not candidates:
        return []

    stream_groups, subgroup_parent = _load_membership(db, [entry, *candidates])
    entry_scope = _group_scope(entry, stream_groups, subgroup_parent)

    found: list[Conflict] = []
    for other in candidates:
        if not parity_overlaps(entry.week_parity, other.week_parity):
            continue

        other_scope = _group_scope(other, stream_groups, subgroup_parent)
        for kind in ConflictKind:
            if kind is ConflictKind.GROUP:
                shared = _group_conflicts(entry_scope, other_scope)
            else:
                shared = _resource_ids(entry, kind) & _resource_ids(other, kind)
            for resource_id in sorted(shared):
                found.append(
                    Conflict(
                        other_entry_id=other.id,
                        kind=kind,
                        severity=_SEVERITY[kind],
                        resource_id=resource_id,
                        details=(
                            f"Спільний ресурс ({_LABEL[kind]} #{resource_id}) "
                            f"у день {entry.day_of_week}, пара #{entry.pair_time_id}"
                        ),
                    )
                )
    return found
