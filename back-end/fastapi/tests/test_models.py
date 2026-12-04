from app.database import Base
from app import models  # noqa: F401

def test_prisma_compatible_column_names_are_mapped():
    assert "passwordHash" in Base.metadata.tables["users"].c
    assert "failedLoginAttempts" in Base.metadata.tables["users"].c
    assert "createdAt" in Base.metadata.tables["users"].c
    assert "tokenHash" in Base.metadata.tables["refresh_tokens"].c
    assert "replacedByTokenId" in Base.metadata.tables["refresh_tokens"].c
    assert "stateCode" in Base.metadata.tables["demo_state_metrics"].c
    assert "chartType" in Base.metadata.tables["demo_chart_datasets"].c

def test_join_table_lookup_indexes_exist():
    user_role_indexes = {index.name for index in Base.metadata.tables["user_roles"].indexes}
    role_permission_indexes = {index.name for index in Base.metadata.tables["role_permissions"].indexes}
    assert "ix_user_roles_roleId" in user_role_indexes
    assert "ix_role_permissions_permissionId" in role_permission_indexes

def test_personal_memory_tables_and_indexes_exist():
    nodes = Base.metadata.tables["memory_nodes"]
    relationships = Base.metadata.tables["memory_relationships"]
    sessions = Base.metadata.tables["memory_sessions"]
    assert {"ownerId", "nodeType", "title", "properties"} <= set(nodes.c.keys())
    assert {"sourceNodeId", "targetNodeId", "relationshipType"} <= set(relationships.c.keys())
    assert {"nodeId", "startedAt", "endedAt", "contextBefore", "nextStep"} <= set(sessions.c.keys())
    assert "uq_memory_relationship" in {constraint.name for constraint in relationships.constraints}
