"""Establish the AgentOps schema and add uniqueness guarantees.

For existing MVP databases this migration preserves trace rows, refuses ambiguous duplicate
external trace IDs, and retains only the newest evaluation per evaluator and trace.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text

from app.db.session import Base
from app.models.evaluation import Evaluation  # noqa: F401
from app.models.trace import Trace  # noqa: F401

revision = "0001_agentops_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    inspector = inspect(bind)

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

    # Older builds allowed repeated evaluation requests; preserve the latest result per rule.
    bind.execute(text(
        "DELETE FROM evaluations WHERE id NOT IN "
        "(SELECT MAX(id) FROM evaluations GROUP BY trace_id, evaluator)"
    ))

    trace_indexes = {item["name"] for item in inspector.get_indexes("traces")}
    if "uq_traces_trace_id" not in trace_indexes:
        op.create_index("uq_traces_trace_id", "traces", ["trace_id"], unique=True)

    evaluation_indexes = {item["name"] for item in inspect(bind).get_indexes("evaluations")}
    if "uq_evaluations_trace_evaluator" not in evaluation_indexes:
        op.create_index(
            "uq_evaluations_trace_evaluator",
            "evaluations",
            ["trace_id", "evaluator"],
            unique=True,
        )


def downgrade() -> None:
    bind = op.get_bind()
    if inspect(bind).has_table("evaluations"):
        indexes = {item["name"] for item in inspect(bind).get_indexes("evaluations")}
        if "uq_evaluations_trace_evaluator" in indexes:
            op.drop_index("uq_evaluations_trace_evaluator", table_name="evaluations")
    if inspect(bind).has_table("traces"):
        indexes = {item["name"] for item in inspect(bind).get_indexes("traces")}
        if "uq_traces_trace_id" in indexes:
            op.drop_index("uq_traces_trace_id", table_name="traces")
