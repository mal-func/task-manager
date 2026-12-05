"""Initial CDIS schema, excluding personal-memory tables added in 0002."""
from alembic import op
from app.database import Base
from app import models  # noqa: F401

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

MEMORY_TABLES = {"memory_nodes", "memory_relationships", "memory_sessions"}

def upgrade():
    tables = [table for table in Base.metadata.sorted_tables if table.name not in MEMORY_TABLES]
    Base.metadata.create_all(bind=op.get_bind(), tables=tables)

def downgrade():
    tables = [table for table in reversed(Base.metadata.sorted_tables) if table.name not in MEMORY_TABLES]
    Base.metadata.drop_all(bind=op.get_bind(), tables=tables)
