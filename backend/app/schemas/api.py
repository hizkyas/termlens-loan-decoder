from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# --- Auth ---
class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    full_name: str
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- Terms & Risk ---
class TermsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    principal_amount: float
    nominal_apr_pct: float
    stated_apr_pct: float | None = None
    effective_apr_pct: float
    apr_discrepancy_pct: float
    term_months: int
    monthly_payment_stated: float | None = None
    monthly_payment_computed: float
    total_interest_computed: float
    total_fees_computed: float
    total_cost_computed: float
    origination_fee_amount: float
    origination_fee_pct: float
    other_upfront_fees: float
    annual_fee: float
    late_fee_amount: float
    late_fee_pct: float
    grace_period_days: int | None = None
    prepayment_penalty_present: bool
    prepayment_penalty_pct: float
    prepayment_penalty_summary: str
    rate_type: str
    intro_rate_pct: float | None = None
    intro_period_months: int | None = None
    max_rate_cap_pct: float | None = None
    balloon_payment_amount: float
    compounding_frequency: str
    has_arbitration_clause: bool
    has_cross_collateralization: bool
    has_rate_reset_clause: bool
    confidence_json: dict[str, Any] = Field(default_factory=dict)
    source_quotes_json: dict[str, Any] = Field(default_factory=dict)


class TermOverrideRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=300)
    principal_amount: float | None = Field(default=None, gt=0)
    nominal_apr_pct: float | None = Field(default=None, ge=0, le=100)
    stated_apr_pct: float | None = Field(default=None, ge=0, le=100)
    term_months: int | None = Field(default=None, ge=1, le=600)
    origination_fee_amount: float | None = Field(default=None, ge=0)
    other_upfront_fees: float | None = Field(default=None, ge=0)
    annual_fee: float | None = Field(default=None, ge=0)
    late_fee_amount: float | None = Field(default=None, ge=0)
    prepayment_penalty_present: bool | None = None
    prepayment_penalty_pct: float | None = Field(default=None, ge=0, le=50)
    balloon_payment_amount: float | None = Field(default=None, ge=0)
    rate_type: Literal["fixed", "variable", "intro_variable"] | None = None
    intro_rate_pct: float | None = Field(default=None, ge=0, le=100)
    intro_period_months: int | None = Field(default=None, ge=0, le=360)


class RiskFlagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    rule_code: str
    category: str
    severity: str
    title: str
    explanation: str
    estimated_cost_impact: float | None = None
    page_number: int | None = None
    exact_quote: str
    quote_verified: bool
    status: str


class RiskFlagStatusRequest(BaseModel):
    status: Literal["open", "acknowledged", "dismissed"]


class ChunkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    page_number: int
    chunk_index: int
    heading: str
    text: str


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    action: str
    actor_email: str
    details_json: dict[str, Any]
    created_at: datetime


class ScenarioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    extra_monthly_payment: float
    lump_sum_amount: float
    lump_sum_month: int
    refinance_apr_pct: float | None = None
    refinance_closing_cost: float
    months_saved: int
    interest_saved: float
    break_even_month: int | None = None
    created_at: datetime


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    role: str
    content: str
    citations_json: list[dict[str, Any]]
    provider_used: str
    created_at: datetime


# --- Agreements ---
class AgreementSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    lender_name: str
    loan_type: str
    currency: str
    filename: str
    page_count: int
    extraction_method: str
    risk_score: int
    risk_grade: str
    is_sample: bool
    created_at: datetime
    terms: TermsOut | None = None
    open_high_risks: int = 0
    open_medium_risks: int = 0


class AgreementDetailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    lender_name: str
    loan_type: str
    currency: str
    filename: str
    file_sha256: str
    page_count: int
    status: str
    extraction_method: str
    model_version: str
    prompt_version: str
    risk_score: int
    risk_grade: str
    summary: str
    is_sample: bool
    created_at: datetime
    updated_at: datetime
    terms: TermsOut | None = None
    risk_flags: list[RiskFlagOut] = Field(default_factory=list)
    chunks: list[ChunkOut] = Field(default_factory=list)
    scenarios: list[ScenarioOut] = Field(default_factory=list)
    chat_messages: list[ChatMessageOut] = Field(default_factory=list)
    audit_logs: list[AuditLogOut] = Field(default_factory=list)


class SampleRequest(BaseModel):
    sample_id: Literal["auto_loan_trap", "arm_mortgage", "fair_personal_loan"]


# --- Simulation ---
class SimulationRequest(BaseModel):
    extra_monthly_payment: float = Field(default=0.0, ge=0, le=1_000_000)
    lump_sum_amount: float = Field(default=0.0, ge=0, le=10_000_000)
    lump_sum_month: int = Field(default=1, ge=1, le=600)
    refinance_apr_pct: float | None = Field(default=None, ge=0, le=100)
    refinance_closing_cost: float = Field(default=0.0, ge=0, le=1_000_000)
    save_name: str | None = Field(default=None, max_length=120)


class AmortizationRow(BaseModel):
    month: int
    payment: float
    principal_paid: float
    interest_paid: float
    extra_paid: float
    remaining_balance: float
    cumulative_interest: float


class SimulationResponse(BaseModel):
    baseline_months: int
    baseline_monthly_payment: float
    baseline_total_interest: float
    baseline_total_cost: float
    accelerated_months: int
    accelerated_total_interest: float
    accelerated_total_cost: float
    months_saved: int
    interest_saved: float
    prepayment_penalty_estimate: float
    net_savings_after_penalty: float
    refinance_monthly_payment: float | None = None
    refinance_interest_saved: float | None = None
    refinance_break_even_month: int | None = None
    baseline_schedule: list[AmortizationRow]
    accelerated_schedule: list[AmortizationRow]
    saved_scenario: ScenarioOut | None = None


# --- Q&A ---
class AskQuestionRequest(BaseModel):
    question: str = Field(min_length=3, max_length=600)


class CitationOut(BaseModel):
    page_number: int
    chunk_index: int
    heading: str
    quote: str
    verified: bool
    score: float


class AskQuestionResponse(BaseModel):
    user_message: ChatMessageOut
    assistant_message: ChatMessageOut
    citations: list[CitationOut]


# --- Compare ---
class CompareRequest(BaseModel):
    agreement_ids: list[str] = Field(min_length=2, max_length=4)


class CompareItem(BaseModel):
    agreement_id: str
    title: str
    lender_name: str
    loan_type: str
    principal_amount: float
    nominal_apr_pct: float
    effective_apr_pct: float
    apr_discrepancy_pct: float
    term_months: int
    monthly_payment: float
    total_fees: float
    total_interest: float
    total_cost: float
    risk_score: int
    risk_grade: str
    high_risk_count: int
    prepayment_penalty_present: bool
    rate_type: str


class CompareResponse(BaseModel):
    items: list[CompareItem]
    lowest_total_cost_id: str
    lowest_effective_apr_id: str
    lowest_monthly_payment_id: str
    lowest_risk_score_id: str
    max_total_cost_savings: float
    recommendation: str
