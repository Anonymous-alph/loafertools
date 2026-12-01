"""enforce one active focus session per user

Revision ID: d375feb38477
Revises: 589878b478ba
Create Date: 2026-12-01 14:11:23.986958

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = 'd375feb38477'
down_revision: Union[str, None] = '589878b478ba'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "uq_focus_sessions_one_active_per_user",
        "focus_sessions",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("completed IS FALSE"),
    )
    
def downgrade() -> None:
    op.drop_index(
        "uq_focus_sessions_one_active_per_user",
        table_name="focus_sessions",
    )
