"""performance indexes for hot schedule read paths

Композитні індекси під реальні запити: розгортання розкладу на дату
(`schedule_view`), пошук конфліктів (`conflicts.detect_conflicts`), пошук
семестру за датою та журнал аудиту. Старі одноколонкові індекси, які стали
префіксами композитів, прибрано.

Revision ID: 0004
Revises: 9c1f0d7ab254
Create Date: 2026-11-25 10:00:00.000000
"""
from collections.abc import Sequence

from alembic import op

revision: str = '0004'
down_revision: str | None = '9c1f0d7ab254'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Конфлікти та слоти: семестр + день + пара.
    op.drop_index(op.f('ix_schedule_entries_semester_id'), table_name='schedule_entries')
    op.create_index(
        'ix_schedule_entries_semester_day_pair',
        'schedule_entries',
        ['semester_id', 'day_of_week', 'pair_time_id'],
        unique=False,
    )

    # Зворотний напрям «ресурс -> заняття» (розклад групи/викладача/аудиторії,
    # підгрупи та потоки в _target_entry_ids).
    op.drop_index(op.f('ix_schedule_groups_group_id'), table_name='schedule_groups')
    op.create_index(
        'ix_schedule_groups_group_entry', 'schedule_groups', ['group_id', 'entry_id'], unique=False
    )
    op.drop_index(op.f('ix_schedule_teachers_teacher_id'), table_name='schedule_teachers')
    op.create_index(
        'ix_schedule_teachers_teacher_entry',
        'schedule_teachers',
        ['teacher_id', 'entry_id'],
        unique=False,
    )
    op.drop_index(op.f('ix_schedule_rooms_room_id'), table_name='schedule_rooms')
    op.create_index(
        'ix_schedule_rooms_room_entry', 'schedule_rooms', ['room_id', 'entry_id'], unique=False
    )
    op.drop_index(op.f('ix_schedule_subgroups_subgroup_id'), table_name='schedule_subgroups')
    op.create_index(
        'ix_schedule_subgroups_subgroup_entry',
        'schedule_subgroups',
        ['subgroup_id', 'entry_id'],
        unique=False,
    )
    op.drop_index(op.f('ix_schedule_streams_stream_id'), table_name='schedule_streams')
    op.create_index(
        'ix_schedule_streams_stream_entry', 'schedule_streams', ['stream_id', 'entry_id'], unique=False
    )
    op.drop_index(op.f('ix_stream_groups_group_id'), table_name='stream_groups')
    op.create_index(
        'ix_stream_groups_group_stream', 'stream_groups', ['group_id', 'stream_id'], unique=False
    )

    # Винятки: за заняттям і датою; пошук заміни викладача/аудиторії.
    op.drop_index(op.f('ix_schedule_exceptions_entry_id'), table_name='schedule_exceptions')
    op.create_index(
        'ix_schedule_exceptions_entry_on_date',
        'schedule_exceptions',
        ['entry_id', 'on_date'],
        unique=False,
    )
    op.create_index(
        'ix_schedule_exceptions_new_teacher_id',
        'schedule_exceptions',
        ['new_teacher_id'],
        unique=False,
    )
    op.create_index(
        'ix_schedule_exceptions_new_room_id', 'schedule_exceptions', ['new_room_id'], unique=False
    )

    # Пошук семестру за датою.
    op.create_index(
        'ix_semesters_start_end_date', 'semesters', ['start_date', 'end_date'], unique=False
    )

    # Журнал аудиту: фільтр за обʼєктом.
    op.drop_index(op.f('ix_audit_logs_entity_type'), table_name='audit_logs')
    op.create_index(
        'ix_audit_logs_entity_type_entity_id',
        'audit_logs',
        ['entity_type', 'entity_id'],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index('ix_audit_logs_entity_type_entity_id', table_name='audit_logs')
    op.create_index(op.f('ix_audit_logs_entity_type'), 'audit_logs', ['entity_type'], unique=False)

    op.drop_index('ix_semesters_start_end_date', table_name='semesters')

    op.drop_index('ix_schedule_exceptions_new_room_id', table_name='schedule_exceptions')
    op.drop_index('ix_schedule_exceptions_new_teacher_id', table_name='schedule_exceptions')
    op.drop_index('ix_schedule_exceptions_entry_on_date', table_name='schedule_exceptions')
    op.create_index(
        op.f('ix_schedule_exceptions_entry_id'), 'schedule_exceptions', ['entry_id'], unique=False
    )

    op.drop_index('ix_stream_groups_group_stream', table_name='stream_groups')
    op.create_index(op.f('ix_stream_groups_group_id'), 'stream_groups', ['group_id'], unique=False)
    op.drop_index('ix_schedule_streams_stream_entry', table_name='schedule_streams')
    op.create_index(
        op.f('ix_schedule_streams_stream_id'), 'schedule_streams', ['stream_id'], unique=False
    )
    op.drop_index('ix_schedule_subgroups_subgroup_entry', table_name='schedule_subgroups')
    op.create_index(
        op.f('ix_schedule_subgroups_subgroup_id'),
        'schedule_subgroups',
        ['subgroup_id'],
        unique=False,
    )
    op.drop_index('ix_schedule_rooms_room_entry', table_name='schedule_rooms')
    op.create_index(op.f('ix_schedule_rooms_room_id'), 'schedule_rooms', ['room_id'], unique=False)
    op.drop_index('ix_schedule_teachers_teacher_entry', table_name='schedule_teachers')
    op.create_index(
        op.f('ix_schedule_teachers_teacher_id'), 'schedule_teachers', ['teacher_id'], unique=False
    )
    op.drop_index('ix_schedule_groups_group_entry', table_name='schedule_groups')
    op.create_index(op.f('ix_schedule_groups_group_id'), 'schedule_groups', ['group_id'], unique=False)

    op.drop_index('ix_schedule_entries_semester_day_pair', table_name='schedule_entries')
    op.create_index(
        op.f('ix_schedule_entries_semester_id'), 'schedule_entries', ['semester_id'], unique=False
    )
