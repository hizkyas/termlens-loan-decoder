import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    agreements: Mapped[list["Agreement"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )


class Agreement(Base):
    __tablename__ = "agreements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    lender_name: Mapped[str] = mapped_column(String(160), default="Unknown Lender")
    loan_type: Mapped[str] = mapped_column(String(40), default="personal")
    currency: Mapped[str] = mapped_column(String(8), default="USD")

    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    storage_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    page_count: Mapped[int] = mapped_column(Integer, default=1)
    raw_text: Mapped[str] = mapped_column(Text, default="")

    status: Mapped[str] = mapped_column(String(32), default="analyzed")
    extraction_method: Mapped[str] = mapped_column(String(40), default="deterministic")
    model_version: Mapped[str] = mapped_column(String(80), default="rules-v1.0")
    prompt_version: Mapped[str] = mapped_column(String(40), default="termlens-extract-v1")

    risk_score: Mapped[int] = mapped_column(Integer, default=0)  # 0 (safest) to 100 (riskiest)
    risk_grade: Mapped[str] = mapped_column(String(2), default="A")
    summary: Mapped[str] = mapped_column(Text, default="")
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    owner: Mapped["User"] = relationship(back_populates="agreements")
    terms: Mapped["AgreementTerms | None"] = relationship(
        back_populates="agreement", uselist=False, cascade="all, delete-orphan"
    )
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="agreement",
        cascade="all, delete-orphan",
        order_by="DocumentChunk.chunk_index",
    )
    risk_flags: Mapped[list["RiskFlag"]] = relationship(
        back_populates="agreement", cascade="all, delete-orphan"
    )
    scenarios: Mapped[list["Scenario"]] = relationship(
        back_populates="agreement", cascade="all, delete-orphan"
    )
    chat_messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="agreement",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at",
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        back_populates="agreement",
        cascade="all, delete-orphan",
        order_by="AuditLog.created_at.desc()",
    )


class AgreementTerms(Base):
    __tablename__ = "agreement_terms"
    __table_args__ = (UniqueConstraint("agreement_id", name="uq_terms_agreement_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    agreement_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agreements.id", ondelete="CASCADE"), nullable=False
    )

    principal_amount: Mapped[float] = mapped_column(Float, default=0.0)
    nominal_apr_pct: Mapped[float] = mapped_column(Float, default=0.0)
    stated_apr_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    effective_apr_pct: Mapped[float] = mapped_column(Float, default=0.0)
    apr_discrepancy_pct: Mapped[float] = mapped_column(Float, default=0.0)

    term_months: Mapped[int] = mapped_column(Integer, default=36)
    monthly_payment_stated: Mapped[float | None] = mapped_column(Float, nullable=True)
    monthly_payment_computed: Mapped[float] = mapped_column(Float, default=0.0)
    total_interest_computed: Mapped[float] = mapped_column(Float, default=0.0)
    total_fees_computed: Mapped[float] = mapped_column(Float, default=0.0)
    total_cost_computed: Mapped[float] = mapped_column(Float, default=0.0)

    origination_fee_amount: Mapped[float] = mapped_column(Float, default=0.0)
    origination_fee_pct: Mapped[float] = mapped_column(Float, default=0.0)
    other_upfront_fees: Mapped[float] = mapped_column(Float, default=0.0)
    annual_fee: Mapped[float] = mapped_column(Float, default=0.0)
    late_fee_amount: Mapped[float] = mapped_column(Float, default=0.0)
    late_fee_pct: Mapped[float] = mapped_column(Float, default=0.0)
    grace_period_days: Mapped[int | None] = mapped_column(Integer, nullable=True)

    prepayment_penalty_present: Mapped[bool] = mapped_column(Boolean, default=False)
    prepayment_penalty_pct: Mapped[float] = mapped_column(Float, default=0.0)
    prepayment_penalty_summary: Mapped[str] = mapped_column(Text, default="")

    rate_type: Mapped[str] = mapped_column(String(32), default="fixed")
    intro_rate_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    intro_period_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_rate_cap_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    balloon_payment_amount: Mapped[float] = mapped_column(Float, default=0.0)
    compounding_frequency: Mapped[str] = mapped_column(String(32), default="monthly")
    has_arbitration_clause: Mapped[bool] = mapped_column(Boolean, default=False)
    has_cross_collateralization: Mapped[bool] = mapped_column(Boolean, default=False)
    has_rate_reset_clause: Mapped[bool] = mapped_column(Boolean, default=False)

    confidence_json: Mapped[dict] = mapped_column(JSON, default=dict)
    source_quotes_json: Mapped[dict] = mapped_column(JSON, default=dict)

    agreement: Mapped["Agreement"] = relationship(back_populates="terms")


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    agreement_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agreements.id", ondelete="CASCADE"), index=True, nullable=False
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    char_start: Mapped[int] = mapped_column(Integer, default=0)
    char_end: Mapped[int] = mapped_column(Integer, default=0)
    heading: Mapped[str] = mapped_column(String(180), default="")
    text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding_json: Mapped[list] = mapped_column(JSON, default=list)

    agreement: Mapped["Agreement"] = relationship(back_populates="chunks")


class RiskFlag(Base):
    __tablename__ = "risk_flags"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    agreement_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agreements.id", ondelete="CASCADE"), index=True, nullable=False
    )
    rule_code: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)  # high | medium | low
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    estimated_cost_impact: Mapped[float | None] = mapped_column(Float, nullable=True)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    exact_quote: Mapped[str] = mapped_column(Text, default="")
    quote_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(24), default="open")

    agreement: Mapped["Agreement"] = relationship(back_populates="risk_flags")


class Scenario(Base):
    __tablename__ = "scenarios"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    agreement_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agreements.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    extra_monthly_payment: Mapped[float] = mapped_column(Float, default=0.0)
    lump_sum_amount: Mapped[float] = mapped_column(Float, default=0.0)
    lump_sum_month: Mapped[int] = mapped_column(Integer, default=1)
    refinance_apr_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    refinance_closing_cost: Mapped[float] = mapped_column(Float, default=0.0)
    months_saved: Mapped[int] = mapped_column(Integer, default=0)
    interest_saved: Mapped[float] = mapped_column(Float, default=0.0)
    break_even_month: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    agreement: Mapped["Agreement"] = relationship(back_populates="scenarios")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    agreement_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agreements.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    citations_json: Mapped[list] = mapped_column(JSON, default=list)
    provider_used: Mapped[str] = mapped_column(String(40), default="retrieval")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    agreement: Mapped["Agreement"] = relationship(back_populates="chat_messages")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    agreement_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agreements.id", ondelete="CASCADE"), index=True, nullable=True
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_email: Mapped[str] = mapped_column(String(255), default="system")
    details_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    agreement: Mapped["Agreement | None"] = relationship(back_populates="audit_logs")


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    owner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    members: Mapped[list["WorkspaceMember"]] = relationship(
        back_populates="workspace", cascade="all, delete-orphan"
    )


class WorkspaceMember(Base):
    __tablename__ = "workspace_members"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id", name="uq_ws_member"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role: Mapped[str] = mapped_column(String(24), default="analyst")  # admin | analyst | reviewer
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    workspace: Mapped["Workspace"] = relationship(back_populates="members")


class WebhookEndpoint(Base):
    __tablename__ = "webhook_endpoints"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    secret: Mapped[str] = mapped_column(String(128), nullable=False)
    events: Mapped[list] = mapped_column(JSON, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
