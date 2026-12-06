"""Add persistent timer lifecycle and break accounting to memory sessions."""
from alembic import op
import sqlalchemy as sa

revision = "0003_session_timer_state"
down_revision = "0002_personal_memory"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("memory_sessions", sa.Column("timerState", sa.String(20), nullable=False, server_default="completed"))
    op.add_column("memory_sessions", sa.Column("stateStartedAt", sa.DateTime(), nullable=True))
    op.add_column("memory_sessions", sa.Column("accumulatedSeconds", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("memory_sessions", sa.Column("breakSeconds", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("memory_sessions", sa.Column("breakStartedAt", sa.DateTime(), nullable=True))
    op.create_index("ix_memory_sessions_owner_timer_state", "memory_sessions", ["ownerId", "timerState"])

def downgrade():
    op.drop_index("ix_memory_sessions_owner_timer_state", table_name="memory_sessions")
    op.drop_column("memory_sessions", "breakStartedAt")
    op.drop_column("memory_sessions", "breakSeconds")
    op.drop_column("memory_sessions", "accumulatedSeconds")
    op.drop_column("memory_sessions", "stateStartedAt")
    op.drop_column("memory_sessions", "timerState")
