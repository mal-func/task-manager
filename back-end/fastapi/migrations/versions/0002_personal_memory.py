"""Add personal memory nodes, relationships and sessions."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0002_personal_memory"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def upgrade():
    # The existing users table may predate this migration and can have a
    # different VARCHAR charset/collation from the database defaults. MySQL
    # requires FK string columns to match the referenced column exactly.
    bind = op.get_bind()
    users_columns = inspect(bind).get_columns("users")
    user_id_type = next(column["type"] for column in users_columns if column["name"] == "id")

    op.create_table(
        "memory_nodes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ownerId", user_id_type.copy(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("nodeType", sa.String(40), nullable=False, server_default="thing"),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("properties", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(30), nullable=True),
        sa.Column("createdAt", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updatedAt", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_memory_nodes_ownerId", "memory_nodes", ["ownerId"])
    op.create_index("ix_memory_nodes_owner_type", "memory_nodes", ["ownerId", "nodeType"])
    op.create_index("ix_memory_nodes_owner_updated", "memory_nodes", ["ownerId", "updatedAt"])
    op.create_table(
        "memory_relationships",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ownerId", user_id_type.copy(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sourceNodeId", sa.String(36), sa.ForeignKey("memory_nodes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("targetNodeId", sa.String(36), sa.ForeignKey("memory_nodes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relationshipType", sa.String(60), nullable=False, server_default="related to"),
        sa.Column("properties", sa.JSON(), nullable=False),
        sa.Column("createdAt", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("ownerId", "sourceNodeId", "targetNodeId", "relationshipType", name="uq_memory_relationship"),
    )
    op.create_index("ix_memory_relationships_ownerId", "memory_relationships", ["ownerId"])
    op.create_index("ix_memory_relationships_sourceNodeId", "memory_relationships", ["sourceNodeId"])
    op.create_index("ix_memory_relationships_targetNodeId", "memory_relationships", ["targetNodeId"])
    op.create_index("ix_memory_relationships_owner_source", "memory_relationships", ["ownerId", "sourceNodeId"])
    op.create_index("ix_memory_relationships_owner_target", "memory_relationships", ["ownerId", "targetNodeId"])
    op.create_table(
        "memory_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ownerId", user_id_type.copy(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("nodeId", sa.String(36), sa.ForeignKey("memory_nodes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("startedAt", sa.DateTime(), nullable=False),
        sa.Column("endedAt", sa.DateTime(), nullable=True),
        sa.Column("contextBefore", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("nextStep", sa.Text(), nullable=True),
        sa.Column("createdAt", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_memory_sessions_ownerId", "memory_sessions", ["ownerId"])
    op.create_index("ix_memory_sessions_nodeId", "memory_sessions", ["nodeId"])
    op.create_index("ix_memory_sessions_owner_started", "memory_sessions", ["ownerId", "startedAt"])

def downgrade():
    op.drop_table("memory_sessions")
    op.drop_table("memory_relationships")
    op.drop_table("memory_nodes")
