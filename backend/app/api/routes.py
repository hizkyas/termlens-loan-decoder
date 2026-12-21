import csv
import io

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user, get_owned_agreement
from app.core.config import get_settings
from app.core.rate_limit import client_key, rate_limiter
from app.core.security import create_access_token, hash_password, verify_password
from app.db.models import Agreement, AuditLog, ChatMessage, RiskFlag, Scenario, User
from app.db.session import SessionLocal, get_db
from app.services.job_queue import enqueue_job, get_job, iter_job_sse_events
from app.services.negotiation import generate_counter_offer
from app.worker import list_dlq
from app.schemas.api import (
    AgreementDetailOut,
    AgreementSummaryOut,
    AskQuestionRequest,
    AskQuestionResponse,
    AuthResponse,
    ChatMessageOut,
    CitationOut,
    CompareItem,
    CompareRequest,
    CompareResponse,
    LoginRequest,
    RegisterRequest,
    RiskFlagOut,
    RiskFlagStatusRequest,
    SampleRequest,
    ScenarioOut,
    SimulationRequest,
    SimulationResponse,
    TermOverrideRequest,
    UserOut,
)
from app.services.finance_engine import (
    build_amortization_schedule,
    evaluate_tila_compliance,
    monte_carlo_arm_simulation,
    simulate_payoff,
)
from app.services.pipeline import ingest_and_analyze_agreement, recompute_agreement_from_terms
from app.services.rag_qa import answer_agreement_question
from app.services.sample_agreements import SAMPLES, build_sample_pdf
from app.services.storage import delete_stored_agreement

router = APIRouter(prefix="/api/v1")


# --- Health ---
@router.get("/health", tags=["system"])
def health(db: Session = Depends(get_db)):
    settings = get_settings()
    db.execute(text("SELECT 1"))
    redis_status = "disabled"
    if settings.redis_url:
        try:
            import redis  # type: ignore

            client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=1.5, socket_timeout=1.5)
            client.ping()
            redis_status = "ok"
        except Exception:
            redis_status = "unavailable"
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "ai_provider": settings.ai_provider,
        "database": "ok",
        "redis": redis_status,
    }


# --- Auth ---
@router.post("/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED, tags=["auth"])
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    rate_limiter.check(client_key(request, "auth"), settings.rate_limit_auth_per_min)
    email = payload.email.lower().strip()
    existing = db.scalar(select(User).where(User.email == email))
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")
    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, {"email": user.email})
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/auth/login", response_model=AuthResponse, tags=["auth"])
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    rate_limiter.check(client_key(request, "auth"), settings.rate_limit_auth_per_min)
    email = payload.email.lower().strip()
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    token = create_access_token(user.id, {"email": user.email})
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/auth/me", response_model=UserOut, tags=["auth"])
def me(user: User = Depends(get_current_user)):
    return UserOut.model_validate(user)


@router.post("/auth/demo", response_model=AuthResponse, tags=["auth"])
def demo_login(request: Request, db: Session = Depends(get_db)):
    """1-click demo login that provisions & seeds a sandbox account with all 3 sample PDFs."""
    settings = get_settings()
    if not settings.demo_login_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo login is disabled in this environment.",
        )
    rate_limiter.check(client_key(request, "auth"), settings.rate_limit_auth_per_min)

    demo_email = "demo@termlens.dev"
    user = db.scalar(select(User).where(User.email == demo_email))
    if user is None:
        user = User(
            email=demo_email,
            full_name="TermLens Demo Analyst",
            password_hash=hash_password("TermLensDemo!2026"),
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    existing_count = db.query(Agreement).filter(Agreement.user_id == user.id).count()
    if existing_count == 0:
        for sid in ("auto_loan_trap", "arm_mortgage", "fair_personal_loan"):
            pdf_bytes, meta = build_sample_pdf(sid)
            ingest_and_analyze_agreement(
                db=db,
                user=user,
                content=pdf_bytes,
                filename=meta["filename"],
                title_override=meta["title"],
                lender_override=meta["lender_name"],
                is_sample=True,
            )

    token = create_access_token(user.id, {"email": user.email, "demo": True})
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


# --- Samples catalog ---
@router.get("/samples", tags=["agreements"])
def list_samples():
    return [
        {
            "sample_id": sid,
            "title": meta["title"],
            "lender_name": meta["lender_name"],
            "loan_type": meta["loan_type"],
            "filename": meta["filename"],
        }
        for sid, meta in SAMPLES.items()
    ]


@router.post("/agreements/sample", response_model=AgreementDetailOut, status_code=status.HTTP_201_CREATED, tags=["agreements"])
def load_sample(
    payload: SampleRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pdf_bytes, meta = build_sample_pdf(payload.sample_id)
    agreement = ingest_and_analyze_agreement(
        db=db,
        user=user,
        content=pdf_bytes,
        filename=meta["filename"],
        title_override=meta["title"],
        lender_override=meta["lender_name"],
        is_sample=True,
    )
    return _load_detail(agreement.id, user, db)


# --- Agreements CRUD & Analysis ---
def _load_detail(agreement_id: str, user: User, db: Session) -> AgreementDetailOut:
    stmt = (
        select(Agreement)
        .where(Agreement.id == agreement_id, Agreement.user_id == user.id)
        .options(
            selectinload(Agreement.terms),
            selectinload(Agreement.risk_flags),
            selectinload(Agreement.chunks),
            selectinload(Agreement.scenarios),
            selectinload(Agreement.chat_messages),
            selectinload(Agreement.audit_logs),
        )
    )
    agreement = db.scalar(stmt)
    if agreement is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agreement not found.")
    return AgreementDetailOut.model_validate(agreement)


@router.get("/agreements", response_model=list[AgreementSummaryOut], tags=["agreements"])
def list_agreements(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Agreement)
        .where(Agreement.user_id == user.id)
        .options(selectinload(Agreement.terms), selectinload(Agreement.risk_flags))
        .order_by(Agreement.created_at.desc())
    )
    rows = db.scalars(stmt).all()
    out: list[AgreementSummaryOut] = []
    for ag in rows:
        item = AgreementSummaryOut.model_validate(ag)
        item.open_high_risks = sum(1 for f in ag.risk_flags if f.status == "open" and f.severity == "high")
        item.open_medium_risks = sum(1 for f in ag.risk_flags if f.status == "open" and f.severity == "medium")
        out.append(item)
    return out


def _validate_upload(filename: str, content: bytes, max_upload_bytes: int) -> None:
    lower = filename.lower()
    if not lower.endswith((".pdf", ".txt", ".md")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF, TXT, or Markdown loan agreements are supported.",
        )
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(content) > max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {max_upload_bytes // (1024 * 1024)} MB limit.",
        )
    if lower.endswith(".pdf") and b"%PDF" not in content[:1024]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid PDF file: missing %PDF header.",
        )


@router.post("/agreements/upload", response_model=AgreementDetailOut, status_code=status.HTTP_201_CREATED, tags=["agreements"])
async def upload_agreement(
    request: Request,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    allow_duplicate: bool = Form(default=False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    rate_limiter.check(client_key(request, "upload"), settings.rate_limit_upload_per_min)

    filename = file.filename or "agreement.pdf"
    content = await file.read()
    _validate_upload(filename, content, settings.max_upload_bytes)

    try:
        agreement = ingest_and_analyze_agreement(
            db=db,
            user=user,
            content=content,
            filename=filename,
            title_override=title,
            allow_duplicate=allow_duplicate,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    return _load_detail(agreement.id, user, db)


@router.post("/agreements/upload-async", status_code=status.HTTP_202_ACCEPTED, tags=["agreements"])
async def upload_agreement_async(
    request: Request,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    allow_duplicate: bool = Form(default=False),
    user: User = Depends(get_current_user),
):
    settings = get_settings()
    rate_limiter.check(client_key(request, "upload"), settings.rate_limit_upload_per_min)

    filename = file.filename or "agreement.pdf"
    content = await file.read()
    _validate_upload(filename, content, settings.max_upload_bytes)

    user_id = user.id

    def _task(progress_cb):
        db_worker = SessionLocal()
        try:
            progress_cb("extracting_terms", 45)
            owner = db_worker.get(User, user_id)
            if owner is None:
                raise ValueError("User not found.")
            ag = ingest_and_analyze_agreement(
                db=db_worker,
                user=owner,
                content=content,
                filename=filename,
                title_override=title,
                allow_duplicate=allow_duplicate,
            )
            progress_cb("ml_scoring", 85)
            return ag.id
        finally:
            db_worker.close()

    return enqueue_job(user_id=user.id, filename=filename, fn=_task)


@router.get("/jobs/dlq", tags=["jobs"])
def get_dead_letter_jobs(user: User = Depends(get_current_user)):
    return {"items": list_dlq(user_id=user.id)}


@router.get("/jobs/{job_id}", tags=["jobs"])
def get_job_status(job_id: str, user: User = Depends(get_current_user)):
    job = get_job(job_id, user_id=user.id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return job


@router.get("/jobs/{job_id}/events", tags=["jobs"])
def stream_job_events(job_id: str, user: User = Depends(get_current_user)):
    job = get_job(job_id, user_id=user.id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return StreamingResponse(
        iter_job_sse_events(job_id, user_id=user.id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/agreements/{agreement_id}", response_model=AgreementDetailOut, tags=["agreements"])
def get_agreement(
    agreement_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _load_detail(agreement_id, user, db)


@router.delete("/agreements/{agreement_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["agreements"])
def delete_agreement(
    agreement_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    agreement = get_owned_agreement(agreement_id, user, db)
    storage_path = agreement.storage_path
    db.delete(agreement)
    db.commit()
    delete_stored_agreement(storage_path)
    return None


@router.patch("/agreements/{agreement_id}/terms", response_model=AgreementDetailOut, tags=["agreements"])
def override_terms(
    agreement_id: str,
    payload: TermOverrideRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    agreement = get_owned_agreement(agreement_id, user, db)
    if agreement.terms is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Agreement has no terms.")

    changes: dict[str, dict] = {}
    updates = payload.model_dump(exclude={"reason"}, exclude_none=True)
    for field_name, new_val in updates.items():
        old_val = getattr(agreement.terms, field_name)
        if old_val != new_val:
            setattr(agreement.terms, field_name, new_val)
            changes[field_name] = {"old": old_val, "new": new_val}

    if not changes:
        return _load_detail(agreement.id, user, db)

    recompute_agreement_from_terms(db, agreement, user, changes, payload.reason)
    return _load_detail(agreement.id, user, db)


@router.patch("/agreements/{agreement_id}/flags/{flag_id}", response_model=RiskFlagOut, tags=["agreements"])
def update_flag_status(
    agreement_id: str,
    flag_id: str,
    payload: RiskFlagStatusRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    agreement = get_owned_agreement(agreement_id, user, db)
    flag = db.get(RiskFlag, flag_id)
    if flag is None or flag.agreement_id != agreement.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Risk flag not found.")

    old_status = flag.status
    flag.status = payload.status
    db.add(
        AuditLog(
            user_id=user.id,
            agreement_id=agreement.id,
            action="flag_status_changed",
            actor_email=user.email,
            details_json={"flag_id": flag.id, "rule_code": flag.rule_code, "old": old_status, "new": payload.status},
        )
    )
    db.commit()
    db.refresh(flag)
    return RiskFlagOut.model_validate(flag)


# --- Interactive Payoff Simulation ---
@router.post("/agreements/{agreement_id}/simulate", response_model=SimulationResponse, tags=["simulator"])
def run_simulation(
    agreement_id: str,
    payload: SimulationRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    agreement = get_owned_agreement(agreement_id, user, db)
    t = agreement.terms
    if t is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Agreement terms missing.")

    result = simulate_payoff(
        principal=t.principal_amount,
        nominal_apr_pct=t.nominal_apr_pct,
        term_months=t.term_months,
        extra_monthly_payment=payload.extra_monthly_payment,
        lump_sum_amount=payload.lump_sum_amount,
        lump_sum_month=payload.lump_sum_month,
        prepayment_penalty_present=t.prepayment_penalty_present,
        prepayment_penalty_pct=t.prepayment_penalty_pct,
        refinance_apr_pct=payload.refinance_apr_pct,
        refinance_closing_cost=payload.refinance_closing_cost,
        balloon_payment_amount=t.balloon_payment_amount,
        upfront_fees=t.origination_fee_amount + t.other_upfront_fees,
    )

    saved_scenario = None
    if payload.save_name:
        sc = Scenario(
            agreement_id=agreement.id,
            name=payload.save_name.strip(),
            extra_monthly_payment=payload.extra_monthly_payment,
            lump_sum_amount=payload.lump_sum_amount,
            lump_sum_month=payload.lump_sum_month,
            refinance_apr_pct=payload.refinance_apr_pct,
            refinance_closing_cost=payload.refinance_closing_cost,
            months_saved=result["months_saved"],
            interest_saved=result["interest_saved"],
            break_even_month=result["refinance_break_even_month"],
        )
        db.add(sc)
        db.add(
            AuditLog(
                user_id=user.id,
                agreement_id=agreement.id,
                action="scenario_saved",
                actor_email=user.email,
                details_json={"name": sc.name, "interest_saved": sc.interest_saved, "months_saved": sc.months_saved},
            )
        )
        db.commit()
        db.refresh(sc)
        saved_scenario = ScenarioOut.model_validate(sc)

    return SimulationResponse(**result, saved_scenario=saved_scenario)


@router.post("/agreements/{agreement_id}/monte-carlo", tags=["simulator"])
def run_monte_carlo(
    agreement_id: str,
    n_paths: int = 500,
    rate_volatility_pct: float = 1.15,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    agreement = get_owned_agreement(agreement_id, user, db)
    t = agreement.terms
    if t is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Agreement terms missing.")
    return monte_carlo_arm_simulation(
        principal=t.principal_amount,
        initial_rate_pct=t.intro_rate_pct or t.nominal_apr_pct,
        term_months=t.term_months,
        intro_period_months=t.intro_period_months or (60 if t.rate_type != "fixed" else t.term_months),
        rate_cap_pct=t.max_rate_cap_pct,
        n_paths=max(100, min(n_paths, 2000)),
        rate_volatility_pct=max(0.1, min(rate_volatility_pct, 4.0)),
    )


@router.get("/agreements/{agreement_id}/compliance", tags=["simulator"])
def get_tila_compliance(
    agreement_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    agreement = get_owned_agreement(agreement_id, user, db)
    t = agreement.terms
    if t is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Agreement terms missing.")
    return evaluate_tila_compliance(
        stated_apr_pct=t.stated_apr_pct,
        effective_apr_pct=t.effective_apr_pct,
        monthly_payment_stated=t.monthly_payment_stated,
        monthly_payment_computed=t.monthly_payment_computed,
        balloon_payment_amount=t.balloon_payment_amount,
    )


@router.post("/agreements/{agreement_id}/counter-offer", tags=["agreements"])
def create_counter_offer(
    agreement_id: str,
    target_apr_pct: float | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    agreement = get_owned_agreement(agreement_id, user, db)
    if agreement.terms is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Agreement terms missing.")
    result = generate_counter_offer(agreement, target_apr_pct=target_apr_pct)
    db.add(
        AuditLog(
            user_id=user.id,
            agreement_id=agreement.id,
            action="counter_offer_generated",
            actor_email=user.email,
            details_json={"projected_total_savings": result["projected_total_savings"]},
        )
    )
    db.commit()
    return result


# --- Grounded Q&A ---
@router.post("/agreements/{agreement_id}/qa", response_model=AskQuestionResponse, tags=["qa"])
def ask_question(
    agreement_id: str,
    payload: AskQuestionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    agreement = get_owned_agreement(agreement_id, user, db)
    user_msg = ChatMessage(
        agreement_id=agreement.id,
        role="user",
        content=payload.question.strip(),
        citations_json=[],
        provider_used="user",
    )
    db.add(user_msg)
    db.flush()

    answer, citations, provider = answer_agreement_question(
        question=payload.question,
        full_text=agreement.raw_text,
        chunks=agreement.chunks,
        terms=agreement.terms,
    )
    assistant_msg = ChatMessage(
        agreement_id=agreement.id,
        role="assistant",
        content=answer,
        citations_json=citations,
        provider_used=provider,
    )
    db.add(assistant_msg)
    db.add(
        AuditLog(
            user_id=user.id,
            agreement_id=agreement.id,
            action="qa_asked",
            actor_email=user.email,
            details_json={"provider": provider, "citations_count": len(citations)},
        )
    )
    db.commit()
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    return AskQuestionResponse(
        user_message=ChatMessageOut.model_validate(user_msg),
        assistant_message=ChatMessageOut.model_validate(assistant_msg),
        citations=[CitationOut(**c) for c in citations],
    )


# --- Exports ---
@router.get("/agreements/{agreement_id}/export/amortization.csv", tags=["export"])
def export_amortization_csv(
    agreement_id: str,
    extra_monthly: float = 0.0,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    agreement = get_owned_agreement(agreement_id, user, db)
    t = agreement.terms
    if t is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Agreement terms missing.")
    sched = build_amortization_schedule(
        t.principal_amount,
        t.nominal_apr_pct,
        t.term_months,
        extra_monthly=max(extra_monthly, 0.0),
        balloon=t.balloon_payment_amount,
    )
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf,
        fieldnames=["month", "payment", "principal_paid", "interest_paid", "extra_paid", "remaining_balance", "cumulative_interest"],
    )
    writer.writeheader()
    writer.writerows(sched.rows)
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="termlens_amortization_{agreement.id[:8]}.csv"'},
    )


@router.get("/agreements/{agreement_id}/export/report.md", tags=["export"])
def export_markdown_report(
    agreement_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    agreement = get_owned_agreement(agreement_id, user, db)
    t = agreement.terms
    lines = [
        f"# TermLens Audit Report: {agreement.title}",
        "",
        f"- **Lender:** {agreement.lender_name}",
        f"- **Loan Type:** {agreement.loan_type}",
        f"- **Risk Score:** {agreement.risk_score}/100 (Grade **{agreement.risk_grade}**)",
        f"- **Extraction Method:** `{agreement.extraction_method}` (`{agreement.model_version}`)",
        f"- **Document SHA-256:** `{agreement.file_sha256}`",
        "",
        "## Executive Summary",
        agreement.summary,
        "",
    ]
    if t:
        lines.extend(
            [
                "## Key Terms & Deterministic Math",
                "| Metric | Value |",
                "| :--- | :--- |",
                f"| Principal | ${t.principal_amount:,.2f} |",
                f"| Nominal Rate | {t.nominal_apr_pct:.2f}% |",
                f"| Stated APR | {f'{t.stated_apr_pct:.2f}%' if t.stated_apr_pct is not None else 'Not stated'} |",
                f"| **True Effective APR (IRR)** | **{t.effective_apr_pct:.2f}%** ({t.apr_discrepancy_pct:+.2f}%) |",
                f"| Term | {t.term_months} months |",
                f"| Monthly Payment | ${t.monthly_payment_computed:,.2f} |",
                f"| Total Fees | ${t.total_fees_computed:,.2f} |",
                f"| Total Interest | ${t.total_interest_computed:,.2f} |",
                f"| **Total Cost** | **${t.total_cost_computed:,.2f}** |",
                "",
            ]
        )
    lines.append("## Flagged Fine-Print Risks")
    if not agreement.risk_flags:
        lines.append("No significant risk clauses flagged.")
    else:
        for fl in agreement.risk_flags:
            ver = "Verified quote" if fl.quote_verified else "Unverified"
            lines.extend(
                [
                    f"### [{fl.severity.upper()}] {fl.title}",
                    f"{fl.explanation}",
                    f"- **Citation:** Page {fl.page_number or '?'} ({ver})",
                    f'> "{fl.exact_quote}"' if fl.exact_quote else "",
                    "",
                ]
            )
    body = "\n".join(lines)
    return StreamingResponse(
        iter([body]),
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="termlens_report_{agreement.id[:8]}.md"'},
    )


# --- Side-by-Side Comparison ---
@router.post("/compare", response_model=CompareResponse, tags=["compare"])
def compare_agreements(
    payload: CompareRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items: list[CompareItem] = []
    seen: set[str] = set()
    for aid in payload.agreement_ids:
        if aid in seen:
            continue
        seen.add(aid)
        ag = get_owned_agreement(aid, user, db)
        t = ag.terms
        if not t:
            continue
        items.append(
            CompareItem(
                agreement_id=ag.id,
                title=ag.title,
                lender_name=ag.lender_name,
                loan_type=ag.loan_type,
                principal_amount=t.principal_amount,
                nominal_apr_pct=t.nominal_apr_pct,
                effective_apr_pct=t.effective_apr_pct,
                apr_discrepancy_pct=t.apr_discrepancy_pct,
                term_months=t.term_months,
                monthly_payment=t.monthly_payment_computed,
                total_fees=t.total_fees_computed,
                total_interest=t.total_interest_computed,
                total_cost=t.total_cost_computed,
                risk_score=ag.risk_score,
                risk_grade=ag.risk_grade,
                high_risk_count=sum(1 for f in ag.risk_flags if f.severity == "high" and f.status == "open"),
                prepayment_penalty_present=t.prepayment_penalty_present,
                rate_type=t.rate_type,
            )
        )

    if len(items) < 2:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Select at least 2 distinct agreements to compare.")

    lowest_cost = min(items, key=lambda x: x.total_cost)
    highest_cost = max(items, key=lambda x: x.total_cost)
    lowest_apr = min(items, key=lambda x: x.effective_apr_pct)
    lowest_pmt = min(items, key=lambda x: x.monthly_payment)
    lowest_risk = min(items, key=lambda x: x.risk_score)
    savings = round(highest_cost.total_cost - lowest_cost.total_cost, 2)

    recommendation = (
        f"{lowest_cost.lender_name} ({lowest_cost.title}) has the lowest total cost "
        f"at ${lowest_cost.total_cost:,.2f} — saving ${savings:,.2f} versus {highest_cost.lender_name} — "
        f"while {lowest_risk.lender_name} carries the lowest fine-print risk score ({lowest_risk.risk_score}/100, Grade {lowest_risk.risk_grade})."
    )

    return CompareResponse(
        items=items,
        lowest_total_cost_id=lowest_cost.agreement_id,
        lowest_effective_apr_id=lowest_apr.agreement_id,
        lowest_monthly_payment_id=lowest_pmt.agreement_id,
        lowest_risk_score_id=lowest_risk.agreement_id,
        max_total_cost_savings=savings,
        recommendation=recommendation,
    )
