"""часткове унікальне обмеження: одна зміна основного заняття на дату

Додаткові заняття (ADD) і перенесення сюди з інших дат не обмежуються цим
індексом: на одну дату їх може бути кілька на різні пари. Перевірка пар — у
сервісі (app/api/routes/schedule.py); індекс страхує від гонки двох запитів.

Перед створенням індексу прибираємо дублікати, що могли накопичитися до його
появи: з кількох змін основного заняття на одну дату лишаємо найновішу (з
найбільшим id). SQL переносимий (Postgres і SQLite), без специфічних функцій.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-25 14:00:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0006'
down_revision: str | None = '0005'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DEDUPE_REGULAR_CHANGES = """
DELETE FROM schedule_exceptions
WHERE action <> 'ADD'
  AND id NOT IN (
    SELECT MAX(id) FROM schedule_exceptions
    WHERE action <> 'ADD'
    GROUP BY entry_id, on_date
  )
"""


def upgrade() -> None:
    op.execute(sa.text(_DEDUPE_REGULAR_CHANGES))
    op.create_index(
        'uq_schedule_exceptions_regular_change',
        'schedule_exceptions',
        ['entry_id', 'on_date'],
        unique=True,
        postgresql_where=sa.text("action <> 'ADD'"),
        sqlite_where=sa.text("action <> 'ADD'"),
    )


def downgrade() -> None:
    op.drop_index('uq_schedule_exceptions_regular_change', table_name='schedule_exceptions')
