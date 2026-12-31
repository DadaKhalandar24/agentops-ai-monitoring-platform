"""Add tenant isolation and hashed API credentials."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text

revision = "0002_tenants"
down_revision = "0001_agentops_schema"
branch_labels = None
depends_on = None
DEFAULT_TENANT_ID = "00000000-0000-4000-8000-000000000001"


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if not inspector.has_table("tenants"):
        op.create_table("tenants", sa.Column("id", sa.String(36), primary_key=True),
                        sa.Column("name", sa.String(120), nullable=False, unique=True),
                        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    if not inspect(bind).has_table("api_credentials"):
        op.create_table(
            "api_credentials", sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
            sa.Column("key_hash", sa.String(64), nullable=False, unique=True),
            sa.Column("role", sa.String(20), nullable=False), sa.Column("label", sa.String(120), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True))
    bind.execute(text("INSERT INTO tenants (id, name, created_at) VALUES (:id, :name, CURRENT_TIMESTAMP) ON CONFLICT (id) DO NOTHING"),
                 {"id": DEFAULT_TENANT_ID, "name": "default"})
    columns = {column["name"] for column in inspect(bind).get_columns("traces")}
    if "tenant_id" not in columns:
        op.add_column("traces", sa.Column("tenant_id", sa.String(36), nullable=True))
    bind.execute(text("UPDATE traces SET tenant_id = :tenant WHERE tenant_id IS NULL"),
                 {"tenant": DEFAULT_TENANT_ID})
    indexes = {item["name"] for item in inspect(bind).get_indexes("traces")}
    if "uq_traces_trace_id" in indexes:
        op.drop_index("uq_traces_trace_id", table_name="traces")
    indexes = {item["name"] for item in inspect(bind).get_indexes("traces")}
    foreign_keys = inspect(bind).get_foreign_keys("traces")
    has_tenant_fk = any(item.get("constrained_columns") == ["tenant_id"] for item in foreign_keys)
    with op.batch_alter_table("traces") as batch:
        batch.alter_column("tenant_id", existing_type=sa.String(36), nullable=False)
        if not has_tenant_fk:
            batch.create_foreign_key("fk_traces_tenant_id", "tenants", ["tenant_id"], ["id"], ondelete="CASCADE")
        if "ix_traces_tenant_id" not in indexes:
            batch.create_index("ix_traces_tenant_id", ["tenant_id"])
        if "uq_traces_tenant_trace_id" not in indexes:
            batch.create_index("uq_traces_tenant_trace_id", ["tenant_id", "trace_id"], unique=True)


def downgrade() -> None:
    with op.batch_alter_table("traces") as batch:
        batch.drop_index("uq_traces_tenant_trace_id")
        batch.drop_index("ix_traces_tenant_id")
        batch.drop_constraint("fk_traces_tenant_id", type_="foreignkey")
        batch.drop_column("tenant_id")
    op.create_index("uq_traces_trace_id", "traces", ["trace_id"], unique=True)
    op.drop_table("api_credentials")
    op.drop_table("tenants")
