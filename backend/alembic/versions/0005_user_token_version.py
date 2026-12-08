"""user token_version: інвалідація JWT після зміни пароля, ролей і деактивації

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-25 12:00:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0005'
down_revision: str | None = '0004'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # server_default потрібен, щоб існуючі рядки отримали 0 без окремого UPDATE.
    # Старі токени без claim "ver" трактуються як версія 0, тож вони лишаються чинними,
    # доки користувача не змінено.
    op.add_column(
        'users',
        sa.Column('token_version', sa.Integer(), server_default='0', nullable=False),
    )


def downgrade() -> None:
    op.drop_column('users', 'token_version')
