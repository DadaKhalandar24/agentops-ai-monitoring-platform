"""Create AgentOps tables and add uniqueness guarantees for existing MVP databases."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text

revision = "0001_agentops_schema"
down_revision = None
branch_labels = None
depends_on = None


def _ensure_index(table: str, name: str, columns: list[str], unique: bool = False) -> None:
    existing = {item["name"] for item in inspect(op.get_bind()).get_indexes(table)}
    if name not in existing:
        op.create_index(name, table, columns, unique=unique)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)

    if not inspector.has_table("traces"):
        op.create_table(
            "traces",
            sa.Column("id", sa.String(64), primary_key=True),
            sa.Column("trace_id", sa.String(64), nullable=False),
            sa.Column("agent_name", sa.String(120), nullable=False),
            sa.Column("status", sa.String(24), nullable=False),
            sa.Column("input_data", sa.JSON(), nullable=False),
            sa.Column("output_data", sa.JSON(), nullable=False),
            sa.Column("metadata", sa.JSON(), nullable=False),
            sa.Column("duration_ms", sa.Float(), nullable=False),
            sa.Column("tokens_in", sa.Integer(), nullable=False),
            sa.Column("tokens_out", sa.Integer(), nullable=False),
            sa.Column("cost_usd", sa.Float(), nullable=False),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if not inspect(bind).has_table("evaluations"):
        op.create_table(
            "evaluations",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("trace_id", sa.String(64), sa.ForeignKey("traces.id", ondelete="CASCADE"), nullable=False),
            sa.Column("evaluator", sa.String(80), nullable=False),
            sa.Column("score", sa.Float(), nullable=False),
            sa.Column("passed", sa.Boolean(), nullable=False),
            sa.Column("explanation", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    duplicates = bind.execute(text(
        "SELECT trace_id, COUNT(*) AS total FROM traces "
        "GROUP BY trace_id HAVING COUNT(*) > 1 LIMIT 10"
    )).fetchall()
    if duplicates:
        values = ", ".join(f"{row[0]} ({row[1]} rows)" for row in duplicates)
        raise RuntimeError(
            "Cannot enforce unique trace_id because existing data contains duplicates: "
            f"{values}. Resolve these rows before restarting AgentOps."
        )

    # Older builds allowed repeated evaluation requests; preserve the newest result per rule.
    bind.execute(text(
        "DELETE FROM evaluations WHERE id NOT IN "
        "(SELECT MAX(id) FROM evaluations GROUP BY trace_id, evaluator)"
    ))

    _ensure_index("traces", "ix_traces_trace_id", ["trace_id"])
    _ensure_index("traces", "ix_traces_agent_name", ["agent_name"])
    _ensure_index("traces", "ix_traces_created_at", ["created_at"])
    _ensure_index("traces", "uq_traces_trace_id", ["trace_id"], unique=True)
    _ensure_index("evaluations", "ix_evaluations_trace_id", ["trace_id"])
    _ensure_index(
        "evaluations",
        "uq_evaluations_trace_evaluator",
        ["trace_id", "evaluator"],
        unique=True,
    )


def downgrade() -> None:
    bind = op.get_bind()
    if inspect(bind).has_table("evaluations"):
        indexes = {item["name"] for item in inspect(bind).get_indexes("evaluations")}
        for name in ("uq_evaluations_trace_evaluator", "ix_evaluations_trace_id"):
            if name in indexes:
                op.drop_index(name, table_name="evaluations")
        op.drop_table("evaluations")
    if inspect(bind).has_table("traces"):
        indexes = {item["name"] for item in inspect(bind).get_indexes("traces")}
        for name in (
            "uq_traces_trace_id",
            "ix_traces_trace_id",
            "ix_traces_agent_name",
            "ix_traces_created_at",
        ):
            if name in indexes:
                op.drop_index(name, table_name="traces")
        op.drop_table("traces")
