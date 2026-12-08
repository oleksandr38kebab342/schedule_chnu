import enum
from datetime import date

from sqlalchemy import (
    Date,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.calendar import Parity


class ExceptionAction(str, enum.Enum):
    ADD = "ADD"
    MOVE = "MOVE"
    CANCEL = "CANCEL"
    REPLACE = "REPLACE"


class ConflictKind(str, enum.Enum):
    TEACHER = "TEACHER"
    ROOM = "ROOM"
    GROUP = "GROUP"
    SUBGROUP = "SUBGROUP"


class ConflictSeverity(str, enum.Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


class ScheduleEntry(Base, TimestampMixin):
    """Базове заняття розкладу — одна логічна сутність навіть для спільної пари
    кількох груп/викладачів/аудиторій (ТЗ, розділи 20-28)."""

    __tablename__ = "schedule_entries"
    __table_args__ = (
        # Пошук конфліктів і зайнятих слотів: семестр + день + пара.
        Index("ix_schedule_entries_semester_day_pair", "semester_id", "day_of_week", "pair_time_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    semester_id: Mapped[int] = mapped_column(
        ForeignKey("semesters.id", ondelete="CASCADE"), nullable=False
    )
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    lesson_type_id: Mapped[int] = mapped_column(
        ForeignKey("lesson_types.id", ondelete="RESTRICT"), nullable=False
    )
    pair_time_id: Mapped[int] = mapped_column(
        ForeignKey("times.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)  # 1=Пн ... 7=Нд
    week_parity: Mapped[Parity] = mapped_column(Enum(Parity, name="parity"), nullable=False)
    note: Mapped[str | None] = mapped_column(String(255))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    teachers: Mapped[list["ScheduleTeacher"]] = relationship(
        back_populates="entry", cascade="all, delete-orphan", lazy="selectin"
    )
    rooms: Mapped[list["ScheduleRoom"]] = relationship(
        back_populates="entry", cascade="all, delete-orphan", lazy="selectin"
    )
    groups: Mapped[list["ScheduleGroup"]] = relationship(
        back_populates="entry", cascade="all, delete-orphan", lazy="selectin"
    )
    subgroups: Mapped[list["ScheduleSubgroup"]] = relationship(
        back_populates="entry", cascade="all, delete-orphan", lazy="selectin"
    )
    streams: Mapped[list["ScheduleStream"]] = relationship(
        back_populates="entry", cascade="all, delete-orphan", lazy="selectin"
    )


class ScheduleTeacher(Base):
    __tablename__ = "schedule_teachers"
    __table_args__ = (
        UniqueConstraint("entry_id", "teacher_id", name="uq_schedule_teacher"),
        # Зворотний напрям (ресурс -> заняття) для пошуку розкладу і конфліктів.
        Index("ix_schedule_teachers_teacher_entry", "teacher_id", "entry_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entry_id: Mapped[int] = mapped_column(
        ForeignKey("schedule_entries.id", ondelete="CASCADE"), nullable=False, index=True
    )
    teacher_id: Mapped[int] = mapped_column(
        ForeignKey("teachers.id", ondelete="RESTRICT"), nullable=False
    )
    entry: Mapped[ScheduleEntry] = relationship(back_populates="teachers")


class ScheduleRoom(Base):
    __tablename__ = "schedule_rooms"
    __table_args__ = (
        UniqueConstraint("entry_id", "room_id", name="uq_schedule_room"),
        # Зворотний напрям (ресурс -> заняття) для пошуку розкладу і конфліктів.
        Index("ix_schedule_rooms_room_entry", "room_id", "entry_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entry_id: Mapped[int] = mapped_column(
        ForeignKey("schedule_entries.id", ondelete="CASCADE"), nullable=False, index=True
    )
    room_id: Mapped[int] = mapped_column(
        ForeignKey("rooms.id", ondelete="RESTRICT"), nullable=False
    )
    entry: Mapped[ScheduleEntry] = relationship(back_populates="rooms")


class ScheduleGroup(Base):
    __tablename__ = "schedule_groups"
    __table_args__ = (
        UniqueConstraint("entry_id", "group_id", name="uq_schedule_group"),
        # Зворотний напрям (ресурс -> заняття) для пошуку розкладу і конфліктів.
        Index("ix_schedule_groups_group_entry", "group_id", "entry_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entry_id: Mapped[int] = mapped_column(
        ForeignKey("schedule_entries.id", ondelete="CASCADE"), nullable=False, index=True
    )
    group_id: Mapped[int] = mapped_column(
        ForeignKey("groups.id", ondelete="RESTRICT"), nullable=False
    )
    entry: Mapped[ScheduleEntry] = relationship(back_populates="groups")


class ScheduleSubgroup(Base):
    __tablename__ = "schedule_subgroups"
    __table_args__ = (
        UniqueConstraint("entry_id", "subgroup_id", name="uq_schedule_subgroup"),
        # Зворотний напрям (ресурс -> заняття) для пошуку розкладу і конфліктів.
        Index("ix_schedule_subgroups_subgroup_entry", "subgroup_id", "entry_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entry_id: Mapped[int] = mapped_column(
        ForeignKey("schedule_entries.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subgroup_id: Mapped[int] = mapped_column(
        ForeignKey("subgroups.id", ondelete="RESTRICT"), nullable=False
    )
    entry: Mapped[ScheduleEntry] = relationship(back_populates="subgroups")


class ScheduleStream(Base):
    __tablename__ = "schedule_streams"
    __table_args__ = (
        UniqueConstraint("entry_id", "stream_id", name="uq_schedule_stream"),
        # Зворотний напрям (ресурс -> заняття) для пошуку розкладу і конфліктів.
        Index("ix_schedule_streams_stream_entry", "stream_id", "entry_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entry_id: Mapped[int] = mapped_column(
        ForeignKey("schedule_entries.id", ondelete="CASCADE"), nullable=False, index=True
    )
    stream_id: Mapped[int] = mapped_column(
        ForeignKey("streams.id", ondelete="RESTRICT"), nullable=False
    )
    entry: Mapped[ScheduleEntry] = relationship(back_populates="streams")


class ScheduleException(Base, TimestampMixin):
    """Точкова зміна заняття на конкретну дату без зміни базового шаблону.

    `on_date` — дата, на якій діє виняток. Для MOVE з `new_date` заняття зникає
    з `on_date` і зʼявляється на `new_date` (за потреби з іншою парою чи
    аудиторією). REPLACE із `new_teacher_id` — заміна викладача.
    """

    __tablename__ = "schedule_exceptions"
    __table_args__ = (
        # Винятки конкретного заняття за датою (список винятків, сортування за датою).
        Index("ix_schedule_exceptions_entry_on_date", "entry_id", "on_date"),
        # Підзапити «заняття, де викладач/аудиторія — заміна/перенесення».
        Index("ix_schedule_exceptions_new_teacher_id", "new_teacher_id"),
        Index("ix_schedule_exceptions_new_room_id", "new_room_id"),
        # Не більше однієї зміни основного заняття на дату (скасування, перенесення, заміна).
        # Додаткові заняття (ADD) сюди не належать: їх кілька на дату можливі, перевіряє сервіс.
        Index(
            "uq_schedule_exceptions_regular_change",
            "entry_id",
            "on_date",
            unique=True,
            postgresql_where=text("action <> 'ADD'"),
            sqlite_where=text("action <> 'ADD'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entry_id: Mapped[int] = mapped_column(
        ForeignKey("schedule_entries.id", ondelete="CASCADE"), nullable=False
    )
    action: Mapped[ExceptionAction] = mapped_column(
        Enum(ExceptionAction, name="exception_action"), nullable=False
    )
    on_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    new_date: Mapped[date | None] = mapped_column(Date, index=True)
    new_pair_time_id: Mapped[int | None] = mapped_column(ForeignKey("times.id", ondelete="SET NULL"))
    new_room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id", ondelete="SET NULL"))
    new_teacher_id: Mapped[int | None] = mapped_column(
        ForeignKey("teachers.id", ondelete="SET NULL")
    )
    reason: Mapped[str | None] = mapped_column(String(255))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class ScheduleConflict(Base, TimestampMixin):
    """Зафіксований конфлікт між двома заняттями за спільним ресурсом."""

    __tablename__ = "schedule_conflicts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entry_id: Mapped[int] = mapped_column(
        ForeignKey("schedule_entries.id", ondelete="CASCADE"), nullable=False, index=True
    )
    other_entry_id: Mapped[int] = mapped_column(
        ForeignKey("schedule_entries.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[ConflictKind] = mapped_column(
        Enum(ConflictKind, name="conflict_kind"), nullable=False
    )
    severity: Mapped[ConflictSeverity] = mapped_column(
        Enum(ConflictSeverity, name="conflict_severity"), nullable=False
    )
    resource_id: Mapped[int] = mapped_column(Integer, nullable=False)
    details: Mapped[str | None] = mapped_column(Text)

    override: Mapped["ScheduleConflictOverride | None"] = relationship(
        back_populates="conflict", cascade="all, delete-orphan", uselist=False
    )


class ScheduleConflictOverride(Base, TimestampMixin):
    """Свідоме збереження попри конфлікт з обов'язковою причиною."""

    __tablename__ = "schedule_conflict_overrides"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conflict_id: Mapped[int] = mapped_column(
        ForeignKey("schedule_conflicts.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    conflict: Mapped[ScheduleConflict] = relationship(back_populates="override")
