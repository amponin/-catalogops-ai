"""SQLAlchemy models for the CatalogOps v3 foundation."""

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Base class for all ORM models."""


class User(Base):
    """A local application user with a role and password hash."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(255))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(
        String(30),
        default="OPERATOR",
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )


class Source(Base):
    """A catalog or invoice file registered by the operator."""

    __tablename__ = "sources"
    __table_args__ = (
        UniqueConstraint(
            "content_hash",
            "source_type",
            name="uq_sources_content_hash_type",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    source_type: Mapped[str] = mapped_column(String(32), default="catalog")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )

    exceptions: Mapped[list["ExceptionRecord"]] = relationship(
        back_populates="source",
    )
    catalog_items: Mapped[list["CatalogItem"]] = relationship(
        back_populates="source",
    )
    invoices: Mapped[list["Invoice"]] = relationship(
        back_populates="source",
    )


class CatalogItem(Base):
    """A normalized row from one catalog source."""

    __tablename__ = "catalog_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("sources.id"),
        index=True,
    )
    row_number: Mapped[int] = mapped_column(Integer)
    sku: Mapped[str | None] = mapped_column(String(100), index=True)
    name: Mapped[str | None] = mapped_column(String(255))
    category: Mapped[str | None] = mapped_column(String(255))
    price: Mapped[float | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str | None] = mapped_column(String(10))
    stock: Mapped[int | None] = mapped_column(Integer)
    supplier_email: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(
        String(30),
        default="ACTIVE",
        index=True,
    )
    raw_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )

    source: Mapped[Source] = relationship(back_populates="catalog_items")


class ExceptionRecord(Base):
    """A deterministic rule finding for one source entity."""

    __tablename__ = "exceptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("sources.id"),
        index=True,
    )
    rule_id: Mapped[str] = mapped_column(String(100), index=True)
    entity_type: Mapped[str] = mapped_column(
        String(50),
        default="catalog_item",
    )
    entity_id: Mapped[str] = mapped_column(String(255), index=True)
    severity: Mapped[str] = mapped_column(String(20), index=True)
    field: Mapped[str | None] = mapped_column(String(100))
    observed: Mapped[str | None] = mapped_column(Text)
    evidence_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )

    source: Mapped[Source] = relationship(back_populates="exceptions")
    case: Mapped["Case | None"] = relationship(back_populates="exception")


class Case(Base):
    """A unit of work created from one exception."""

    __tablename__ = "cases"

    id: Mapped[int] = mapped_column(primary_key=True)
    exception_id: Mapped[int] = mapped_column(
        ForeignKey("exceptions.id"),
        unique=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(30),
        default="OPEN",
        index=True,
    )
    severity: Mapped[str] = mapped_column(String(20), index=True)
    assigned_to: Mapped[str | None] = mapped_column(String(100))
    sla_due_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
    )
    closed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    exception: Mapped[ExceptionRecord] = relationship(back_populates="case")
    audit_events: Mapped[list["AuditEvent"]] = relationship(
        back_populates="case",
    )
    agent_runs: Mapped[list["AgentRun"]] = relationship(
        back_populates="case",
    )
    proposals: Mapped[list["Proposal"]] = relationship(
        back_populates="case",
    )


class AgentRun(Base):
    """One cached agent analysis for a case."""

    __tablename__ = "agent_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(
        ForeignKey("cases.id"),
        index=True,
    )
    agent: Mapped[str] = mapped_column(String(50), index=True)
    input_hash: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(30), default="COMPLETED")
    used_fallback: Mapped[bool] = mapped_column(default=False)
    diagnosis: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float | None] = mapped_column()
    impact: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )

    case: Mapped[Case] = relationship(back_populates="agent_runs")
    proposals: Mapped[list["Proposal"]] = relationship(
        back_populates="agent_run",
    )
    observation: Mapped["AgentObservation | None"] = relationship(
        back_populates="agent_run",
        uselist=False,
    )


class AgentObservation(Base):
    """Per-run latency, provider, token and failure diagnostics."""

    __tablename__ = "agent_observations"

    id: Mapped[int] = mapped_column(primary_key=True)
    agent_run_id: Mapped[int] = mapped_column(
        ForeignKey("agent_runs.id"),
        unique=True,
        index=True,
    )
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    provider: Mapped[str | None] = mapped_column(String(50))
    model: Mapped[str | None] = mapped_column(String(100))
    prompt_tokens: Mapped[int | None] = mapped_column(Integer)
    completion_tokens: Mapped[int | None] = mapped_column(Integer)
    schema_valid: Mapped[bool | None] = mapped_column()
    failure_kind: Mapped[str | None] = mapped_column(String(50), index=True)

    agent_run: Mapped[AgentRun] = relationship(back_populates="observation")


class Proposal(Base):
    """A validated resolution option proposed by an agent."""

    __tablename__ = "proposals"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(
        ForeignKey("cases.id"),
        index=True,
    )
    agent_run_id: Mapped[int] = mapped_column(
        ForeignKey("agent_runs.id"),
        index=True,
    )
    option_id: Mapped[str] = mapped_column(String(50))
    action_type: Mapped[str] = mapped_column(String(100), index=True)
    title: Mapped[str] = mapped_column(String(255))
    risk_tier: Mapped[str] = mapped_column(String(30), index=True)
    reversible: Mapped[bool] = mapped_column(default=True)
    requires_approval: Mapped[bool] = mapped_column(default=True)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    rationale: Mapped[str] = mapped_column(Text)
    sources_json: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(
        String(30),
        default="PROPOSED",
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )

    case: Mapped[Case] = relationship(back_populates="proposals")
    agent_run: Mapped[AgentRun] = relationship(back_populates="proposals")
    approval: Mapped["Approval | None"] = relationship(
        back_populates="proposal",
        uselist=False,
    )


class Approval(Base):
    """One human decision on a proposal."""

    __tablename__ = "approvals"

    id: Mapped[int] = mapped_column(primary_key=True)
    proposal_id: Mapped[int] = mapped_column(
        ForeignKey("proposals.id"),
        unique=True,
        index=True,
    )
    approver_id: Mapped[str] = mapped_column(
        String(100),
        default="operator",
    )
    decision: Mapped[str] = mapped_column(String(30), index=True)
    edited_payload_json: Mapped[dict | None] = mapped_column(JSON)
    rationale: Mapped[str] = mapped_column(Text, default="")
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )

    proposal: Mapped[Proposal] = relationship(back_populates="approval")


class KnowledgeDoc(Base):
    """A policy, playbook or supplier note used for retrieval."""

    __tablename__ = "knowledge_docs"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    doc_type: Mapped[str] = mapped_column(String(50), index=True)
    category: Mapped[str | None] = mapped_column(String(255), index=True)
    supplier: Mapped[str | None] = mapped_column(String(255), index=True)
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )


class Invoice(Base):
    """A normalized invoice line from one invoice source."""

    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("sources.id"),
        index=True,
    )
    row_number: Mapped[int] = mapped_column(Integer)
    invoice_number: Mapped[str | None] = mapped_column(
        String(100),
        index=True,
    )
    supplier_name: Mapped[str | None] = mapped_column(String(255))
    sku: Mapped[str | None] = mapped_column(String(100), index=True)
    quantity: Mapped[float | None] = mapped_column(Numeric(12, 2))
    unit_price: Mapped[float | None] = mapped_column(Numeric(12, 2))
    total: Mapped[float | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str | None] = mapped_column(String(10))
    due_date: Mapped[str | None] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(
        String(30),
        default="ACTIVE",
        index=True,
    )
    raw_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )

    source: Mapped[Source] = relationship(back_populates="invoices")


class SupplierDraft(Base):
    """A supplier message draft. It is never sent by the application."""

    __tablename__ = "supplier_drafts"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(
        ForeignKey("cases.id"),
        index=True,
    )
    input_hash: Mapped[str] = mapped_column(String(64), index=True)
    subject: Mapped[str] = mapped_column(String(255))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(30),
        default="DRAFT",
        index=True,
    )
    used_fallback: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )

    case: Mapped[Case] = relationship()


class Skill(Base):
    """A versioned, approvable resolution pattern learned from cases."""

    __tablename__ = "skills"
    __table_args__ = (UniqueConstraint("name", "version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    trigger_json: Mapped[dict] = mapped_column(JSON, default=dict)
    action_json: Mapped[dict] = mapped_column(JSON, default=dict)
    risk_tier: Mapped[str] = mapped_column(String(30))
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(
        String(30),
        default="PROPOSED",
        index=True,
    )
    examples_json: Mapped[list] = mapped_column(JSON, default=list)
    hit_count: Mapped[int] = mapped_column(Integer, default=0)
    source_rule_id: Mapped[str | None] = mapped_column(
        String(100),
        index=True,
    )
    action_type: Mapped[str | None] = mapped_column(
        String(100),
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )


class SkillMatch(Base):
    """One approved skill matched to a case, with its human outcome."""

    __tablename__ = "skill_matches"
    __table_args__ = (UniqueConstraint("skill_id", "case_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    skill_id: Mapped[int] = mapped_column(
        ForeignKey("skills.id"),
        index=True,
    )
    case_id: Mapped[int] = mapped_column(
        ForeignKey("cases.id"),
        index=True,
    )
    proposal_id: Mapped[int | None] = mapped_column(
        ForeignKey("proposals.id"),
        index=True,
    )
    action_type: Mapped[str] = mapped_column(String(100), index=True)
    outcome: Mapped[str] = mapped_column(
        String(30),
        default="PENDING",
        index=True,
    )
    matched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    skill: Mapped[Skill] = relationship()
    case: Mapped[Case] = relationship()
    proposal: Mapped[Proposal | None] = relationship()


class AuditEvent(Base):
    """Append-only record of every state change."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int | None] = mapped_column(
        ForeignKey("cases.id"),
        index=True,
    )
    actor_type: Mapped[str] = mapped_column(String(30), default="system")
    actor_id: Mapped[str | None] = mapped_column(String(100))
    event_type: Mapped[str] = mapped_column(String(100), index=True)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )

    case: Mapped[Case | None] = relationship(back_populates="audit_events")


@event.listens_for(AuditEvent, "before_update")
def _prevent_audit_update(*_args) -> None:
    raise ValueError("audit_events are append-only and cannot be updated")


@event.listens_for(AuditEvent, "before_delete")
def _prevent_audit_delete(*_args) -> None:
    raise ValueError("audit_events are append-only and cannot be deleted")
