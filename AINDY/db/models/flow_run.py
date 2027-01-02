"""
FlowRun — persistent execution state.

Every workflow execution creates a FlowRun.
State is checkpointed to DB after each node.
WAIT states persist until the event arrives.
Failed runs can be inspected and retried.
"""
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from AINDY.db.database import Base


class FlowRun(Base):
    __tablename__ = "flow_runs"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    flow_name = Column(String, nullable=False, index=True)
    workflow_type = Column(String, nullable=True)
    state = Column(JSON, nullable=False, default=dict)
    current_node = Column(String, nullable=True)
    status = Column(String, nullable=False, default="running")
    waiting_for = Column(String, nullable=True)
    wait_deadline: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    trace_id = Column(String, nullable=True, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)
    job_log_id = Column(String, nullable=True)
    graph_signature = Column(String(64), nullable=True)
    """FLOW-GRAPH-SIGNATURE-1: sha256 of the flow's SHAPE when this run started.

    Compared on resume; a positive disagreement quarantines the run instead of executing it
    against a definition it was never planned for. Covers node identities and edge topology
    only — see ``runtime/flow_engine/graph_signature.py`` for what is deliberately excluded and
    why.

    ★ Nullable, and that is load-bearing rather than incidental. A run created before this
    column existed has no signature, and an absent signature means "cannot tell", never
    "mismatch". Making it required — or treating NULL as a conflict — would quarantine every
    in-flight run the moment it deployed, which is exactly how a guard like this gets switched
    off within a week.
    """
    caller_limit = Column(JSON(none_as_null=True), nullable=True)
    """DEC-161: the scopes of the credential that created this row (`auth/caller_limit.py`).
    NULL means not limited, which is also what every row older than the column says."""
    error_detail = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)
    dead_letter_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    dead_lettered_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )
    completed_at = Column(DateTime(timezone=True), nullable=True)


class FlowHistory(Base):
    __tablename__ = "flow_history"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    flow_run_id = Column(
        String,
        ForeignKey("flow_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    node_name = Column(String, nullable=False)
    status = Column(String, nullable=False)
    input_state = Column(JSON, nullable=True)
    output_patch = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)
    execution_time_ms = Column(Integer, nullable=True)
    sequence_number = Column(Integer, nullable=True)
    """DUR-4 — monotonic per-flow_run node ordinal. Makes FlowHistory a deterministically
    ordered, fold-able event log (created_at alone is too coarse for same-instant commits).
    Nullable — pre-DUR-4 rows have none; the folder falls back to created_at then id."""
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_flow_history_run_seq", "flow_run_id", "sequence_number"),
    )


class EventOutcome(Base):
    __tablename__ = "event_outcomes"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    event_type = Column(String, nullable=False, index=True)
    flow_name = Column(String, nullable=False)
    workflow_type = Column(String, nullable=True)
    success = Column(Boolean, nullable=False)
    execution_time_ms = Column(Integer, nullable=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)
    event_metadata = Column("metadata", JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


