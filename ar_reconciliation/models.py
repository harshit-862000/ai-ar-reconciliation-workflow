from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ar_reconciliation.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Workflow(Base):
    __tablename__ = "workflows"
    __table_args__ = (UniqueConstraint("idempotency_key", name="uq_workflow_idempotency_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False, index=True)
    current_stage: Mapped[str] = mapped_column(String(64), default="ingestion", nullable=False)
    completed_stages: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    retry_counts: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    input_record: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_record: Mapped[str | None] = mapped_column(Text, nullable=True)
    stage_results: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    decision: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

