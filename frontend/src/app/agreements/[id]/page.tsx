"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  ArrowLeft,
  BrainCircuit,
  CheckCircle2,
  Download,
  Edit3,
  FileText,
  History,
  Loader2,
  MessageSquareText,
  ShieldAlert,
  TrendingDown,
} from "lucide-react";
import { AgreementQA } from "@/components/AgreementQA";
import { MLInsightsPanel } from "@/components/MLInsightsPanel";
import { Navbar } from "@/components/Navbar";
import { PayoffSimulator } from "@/components/PayoffSimulator";
import { api, clearToken, getToken } from "@/lib/api";
import { fmtDate, fmtLoanType, fmtMoney, fmtPct, gradeColor, severityColor } from "@/lib/format";
import type { AgreementDetail, RiskFlag, User } from "@/lib/types";

type TabKey = "overview" | "ml" | "simulator" | "qa" | "document" | "audit";

export default function AgreementDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [agreement, setAgreement] = useState<AgreementDetail | null>(null);
  const [tab, setTab] = useState<TabKey>("overview");
  const [highlightPage, setHighlightPage] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Override form state
  const [ovReason, setOvReason] = useState("");
  const [ovPrincipal, setOvPrincipal] = useState("");
  const [ovNominal, setOvNominal] = useState("");
  const [ovTerm, setOvTerm] = useState("");
  const [ovOrigFee, setOvOrigFee] = useState("");
  const [ovOtherFee, setOvOtherFee] = useState("");
  const [ovSaving, setOvSaving] = useState(false);
  const [ovNotice, setOvNotice] = useState("");
  const [counterOffer, setCounterOffer] = useState<{
    letter: string;
    projected_total_savings: number;
    counter_effective_apr_pct: number;
  } | null>(null);
  const [coLoading, setCoLoading] = useState(false);
  const [copied, setCopied] = useState(false);

  const loadAll = useCallback(async () => {
    const [me, ag] = await Promise.all([api.me(), api.getAgreement(id)]);
    setUser(me);
    setAgreement(ag);
    if (ag.terms) {
      setOvPrincipal(String(ag.terms.principal_amount));
      setOvNominal(String(ag.terms.nominal_apr_pct));
      setOvTerm(String(ag.terms.term_months));
      setOvOrigFee(String(ag.terms.origination_fee_amount));
      setOvOtherFee(String(ag.terms.other_upfront_fees));
    }
  }, [id]);

  useEffect(() => {
    if (!getToken()) {
      router.replace("/auth");
      return;
    }
    loadAll()
      .catch((err) => {
        if (err?.status === 401) {
          clearToken();
          router.replace("/auth");
        } else {
          setError(err instanceof Error ? err.message : "Failed to load agreement.");
        }
      })
      .finally(() => setLoading(false));
  }, [loadAll, router]);

  function jumpToPage(page: number) {
    setHighlightPage(page);
    setTab("document");
  }

  async function changeFlagStatus(flagId: string, status: RiskFlag["status"]) {
    if (!agreement) return;
    await api.updateFlagStatus(agreement.id, flagId, status);
    await loadAll();
  }

  async function submitOverride(e: FormEvent) {
    e.preventDefault();
    if (!agreement || !ovReason.trim()) return;
    setOvSaving(true);
    setOvNotice("");
    setError("");
    try {
      const updated = await api.overrideTerms(agreement.id, {
        reason: ovReason.trim(),
        principal_amount: Number(ovPrincipal),
        nominal_apr_pct: Number(ovNominal),
        term_months: Math.round(Number(ovTerm)),
        origination_fee_amount: Number(ovOrigFee),
        other_upfront_fees: Number(ovOtherFee),
      });
      setAgreement(updated);
      setOvReason("");
      setOvNotice("Terms updated, math & risk flags recomputed, and audit entry recorded.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Override failed.");
    } finally {
      setOvSaving(false);
    }
  }

  async function handleCounterOffer() {
    if (!agreement) return;
    setCoLoading(true);
    setCopied(false);
    try {
      const res = await api.generateCounterOffer(agreement.id);
      setCounterOffer(res);
    } finally {
      setCoLoading(false);
    }
  }

  function copyCounterOffer() {
    if (!counterOffer) return;
    navigator.clipboard.writeText(counterOffer.letter);
    setCopied(true);
  }

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-slate-500">
        <Loader2 className="mr-2 h-5 w-5 animate-spin" /> Loading agreement analysis...
      </div>
    );
  }

  if (!agreement) {
    return (
      <div className="min-h-screen bg-slate-50">
        <Navbar user={user} />
        <div className="mx-auto max-w-3xl px-4 py-16 text-center">
          <p className="text-sm font-medium text-rose-700">{error || "Agreement not found."}</p>
          <Link href="/dashboard" className="mt-4 inline-block text-sm font-semibold text-teal-700">
            ← Back to Dashboard
          </Link>
        </div>
      </div>
    );
  }

  const t = agreement.terms;
  const tabs: { key: TabKey; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
    { key: "overview", label: `Risks & Terms (${agreement.risk_flags.length})`, icon: ShieldAlert },
    { key: "ml", label: "ML Insights", icon: BrainCircuit },
    { key: "simulator", label: "Payoff Simulator", icon: TrendingDown },
    { key: "qa", label: "Cited Q&A", icon: MessageSquareText },
    { key: "document", label: `Source PDF (${agreement.page_count} pg)`, icon: FileText },
    { key: "audit", label: "Override & Audit", icon: History },
  ];

  return (
    <div className="min-h-screen bg-slate-50">
      <Navbar user={user} />
      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <Link
          href="/dashboard"
          className="mb-4 inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-teal-700"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Portfolio
        </Link>

        {/* Header */}
        <div className="flex flex-wrap items-start justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="max-w-3xl">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                {fmtLoanType(agreement.loan_type)}
              </span>
              <span className="rounded-md bg-teal-50 px-2 py-0.5 text-[11px] font-medium text-teal-800">
                Extractor: {agreement.extraction_method} ({agreement.model_version})
              </span>
              {agreement.is_sample && (
                <span className="rounded-md bg-indigo-50 px-2 py-0.5 text-[11px] font-medium text-indigo-700">
                  Sample PDF
                </span>
              )}
            </div>
            <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900">{agreement.title}</h1>
            <p className="mt-1 text-sm text-slate-600">{agreement.lender_name} · {agreement.filename}</p>
            <p className="mt-3 text-sm leading-relaxed text-slate-700">{agreement.summary}</p>
          </div>

          <div className="flex flex-col items-end gap-3">
            <div className="flex items-center gap-3">
              <div className="text-right">
                <p className="text-[11px] font-medium uppercase tracking-wide text-slate-500">
                  Risk Score
                </p>
                <p className="text-lg font-bold tabular-nums text-slate-900">
                  {agreement.risk_score}/100
                </p>
              </div>
              <span
                className={`flex h-12 w-12 items-center justify-center rounded-2xl text-xl font-bold ring-1 ring-inset ${gradeColor(
                  agreement.risk_grade
                )}`}
              >
                {agreement.risk_grade}
              </span>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                onClick={handleCounterOffer}
                disabled={coLoading}
                className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
              >
                {coLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Edit3 className="h-3.5 w-3.5" />}
                Counter-Offer Email
              </button>
              <button
                onClick={() =>
                  api.download(
                    `/api/v1/agreements/${agreement.id}/export/report.md`,
                    `termlens_report_${agreement.id.slice(0, 8)}.md`
                  )
                }
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <Download className="h-3.5 w-3.5" />
                Export Audit Report (.md)
              </button>
            </div>
          </div>
        </div>

        {counterOffer && (
          <div className="mt-5 rounded-2xl border border-teal-200 bg-teal-50/50 p-5 shadow-sm">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-slate-900">
                  Data-Backed Lender Counter-Offer · Est. Savings{" "}
                  <span className="text-emerald-700">{fmtMoney(counterOffer.projected_total_savings)}</span>
                </h3>
                <p className="text-xs text-slate-600">
                  Target Effective APR: {fmtPct(counterOffer.counter_effective_apr_pct)}
                </p>
              </div>
              <div className="flex gap-2">
                <button
                  onClick={copyCounterOffer}
                  className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-700"
                >
                  {copied ? "Copied!" : "Copy Email"}
                </button>
                <button
                  onClick={() => setCounterOffer(null)}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-600"
                >
                  Dismiss
                </button>
              </div>
            </div>
            <pre className="whitespace-pre-wrap rounded-xl border border-slate-200 bg-white p-4 font-sans text-xs leading-relaxed text-slate-800">
              {counterOffer.letter}
            </pre>
          </div>
        )}

        {/* Key Metric Cards */}
        {t && (
          <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-[11px] font-medium text-slate-500">Principal Amount</p>
              <p className="mt-1 text-lg font-bold tabular-nums text-slate-900">
                {fmtMoney(t.principal_amount, 0)}
              </p>
              <p className="text-[11px] text-slate-500">{t.term_months} months · {t.rate_type.replace("_", " ")}</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-[11px] font-medium text-slate-500">True Effective APR (IRR)</p>
              <p className="mt-1 text-lg font-bold tabular-nums text-teal-800">
                {fmtPct(t.effective_apr_pct)}
              </p>
              <p className="text-[11px] tabular-nums text-slate-500">
                Stated {fmtPct(t.stated_apr_pct ?? t.nominal_apr_pct)} (
                <span className={t.apr_discrepancy_pct >= 0.75 ? "font-semibold text-rose-600" : ""}>
                  {t.apr_discrepancy_pct >= 0 ? "+" : ""}
                  {t.apr_discrepancy_pct.toFixed(2)}%
                </span>
                )
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-[11px] font-medium text-slate-500">Monthly Payment</p>
              <p className="mt-1 text-lg font-bold tabular-nums text-slate-900">
                {fmtMoney(t.monthly_payment_computed)}
              </p>
              {t.monthly_payment_stated !== null && (
                <p className="text-[11px] text-slate-500">
                  Doc states {fmtMoney(t.monthly_payment_stated)}
                </p>
              )}
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-[11px] font-medium text-slate-500">Total Fees</p>
              <p className="mt-1 text-lg font-bold tabular-nums text-slate-900">
                {fmtMoney(t.total_fees_computed)}
              </p>
              <p className="text-[11px] text-slate-500">
                Orig. {fmtMoney(t.origination_fee_amount, 0)} ({t.origination_fee_pct.toFixed(1)}%)
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-[11px] font-medium text-slate-500">Total Cost Over Term</p>
              <p className="mt-1 text-lg font-bold tabular-nums text-slate-900">
                {fmtMoney(t.total_cost_computed, 0)}
              </p>
              <p className="text-[11px] text-slate-500">
                Interest {fmtMoney(t.total_interest_computed, 0)}
              </p>
            </div>
          </div>
        )}

        {error && (
          <div className="mt-5 rounded-xl bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700 ring-1 ring-inset ring-rose-200">
            {error}
          </div>
        )}

        {/* Tabs */}
        <div className="mt-6 flex flex-wrap gap-1.5 border-b border-slate-200 pb-2">
          {tabs.map(({ key, label, icon: Icon }) => (
            <button
              key={key}
              onClick={() => setTab(key)}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                tab === key
                  ? "bg-slate-900 text-white"
                  : "text-slate-600 hover:bg-slate-200/70 hover:text-slate-900"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          ))}
        </div>

        {/* Tab content */}
        <div className="mt-6">
          {tab === "overview" && (
            <div className="grid gap-6 lg:grid-cols-3">
              <div className="space-y-4 lg:col-span-2">
                <h2 className="text-sm font-semibold text-slate-900">Flagged Fine-Print Risks</h2>
                {agreement.risk_flags.length === 0 ? (
                  <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-6 text-sm text-emerald-800">
                    No high-risk clauses were detected in this agreement.
                  </div>
                ) : (
                  agreement.risk_flags.map((fl) => (
                    <div
                      key={fl.id}
                      className={`rounded-2xl border bg-white p-5 shadow-sm transition ${
                        fl.status === "dismissed" ? "border-slate-200 opacity-60" : "border-slate-200"
                      }`}
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`rounded-md px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ring-1 ring-inset ${severityColor(
                              fl.severity
                            )}`}
                          >
                            {fl.severity}
                          </span>
                          <span className="text-[11px] font-medium text-slate-500">
                            {fl.category.replace("_", " ")}
                          </span>
                          {fl.quote_verified && (
                            <span className="inline-flex items-center gap-1 rounded-md bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-700">
                              <CheckCircle2 className="h-3 w-3" /> Verified quote
                            </span>
                          )}
                        </div>
                        {fl.estimated_cost_impact !== null && (
                          <span className="text-xs font-semibold tabular-nums text-rose-700">
                            Est. impact: {fmtMoney(fl.estimated_cost_impact)}
                          </span>
                        )}
                      </div>

                      <h3 className="mt-2.5 text-sm font-bold text-slate-900">{fl.title}</h3>
                      <p className="mt-1 text-xs leading-relaxed text-slate-600">{fl.explanation}</p>

                      {fl.exact_quote && (
                        <button
                          onClick={() => fl.page_number && jumpToPage(fl.page_number)}
                          className="mt-3 block w-full rounded-xl border border-slate-200 bg-slate-50 p-3 text-left text-xs text-slate-700 hover:border-teal-300"
                        >
                          <span className="mb-1 block text-[10px] font-semibold uppercase tracking-wide text-teal-800">
                            Source · Page {fl.page_number || "?"} (click to inspect)
                          </span>
                          <span className="italic">&ldquo;{fl.exact_quote}&rdquo;</span>
                        </button>
                      )}

                      <div className="mt-3 flex items-center gap-2 text-[11px]">
                        {(["open", "acknowledged", "dismissed"] as const).map((st) => (
                          <button
                            key={st}
                            onClick={() => changeFlagStatus(fl.id, st)}
                            className={`rounded-md px-2 py-1 font-medium capitalize transition ${
                              fl.status === st
                                ? "bg-slate-900 text-white"
                                : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                            }`}
                          >
                            {st}
                          </button>
                        ))}
                      </div>
                    </div>
                  ))
                )}
              </div>

              {t && (
                <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                  <h2 className="mb-3 text-sm font-semibold text-slate-900">Extracted Terms Ledger</h2>
                  <dl className="divide-y divide-slate-100 text-xs">
                    {[
                      ["Nominal Rate", fmtPct(t.nominal_apr_pct)],
                      ["Stated APR", t.stated_apr_pct !== null ? fmtPct(t.stated_apr_pct) : "Not stated"],
                      ["Effective APR (IRR)", fmtPct(t.effective_apr_pct)],
                      ["Origination Fee", fmtMoney(t.origination_fee_amount)],
                      ["Other Upfront Fees", fmtMoney(t.other_upfront_fees)],
                      ["Annual Fee", fmtMoney(t.annual_fee)],
                      ["Grace Period", t.grace_period_days !== null ? `${t.grace_period_days} days` : "Not stated"],
                      ["Late Fee", `${fmtMoney(t.late_fee_amount)} / ${fmtPct(t.late_fee_pct, 1)}`],
                      ["Prepayment Penalty", t.prepayment_penalty_present ? `Yes (${fmtPct(t.prepayment_penalty_pct, 1)})` : "No"],
                      ["Balloon Payment", fmtMoney(t.balloon_payment_amount)],
                      ["Intro Rate", t.intro_rate_pct !== null ? `${fmtPct(t.intro_rate_pct)} (${t.intro_period_months || "?"} mo)` : "None"],
                      ["Max Rate Cap", t.max_rate_cap_pct !== null ? fmtPct(t.max_rate_cap_pct) : "—"],
                      ["Mandatory Arbitration", t.has_arbitration_clause ? "Yes" : "No"],
                      ["Cross-Collateralization", t.has_cross_collateralization ? "Yes" : "No"],
                    ].map(([label, val]) => (
                      <div key={label} className="flex justify-between py-2">
                        <dt className="text-slate-500">{label}</dt>
                        <dd className="tabular-nums font-semibold text-slate-900">{val}</dd>
                      </div>
                    ))}
                  </dl>
                </div>
              )}
            </div>
          )}

          {tab === "ml" && (
            <MLInsightsPanel agreementId={agreement.id} onJumpToPage={jumpToPage} />
          )}

          {tab === "simulator" && (
            <PayoffSimulator agreement={agreement} onScenarioSaved={loadAll} />
          )}

          {tab === "qa" && (
            <AgreementQA
              agreementId={agreement.id}
              initialMessages={agreement.chat_messages}
              onJumpToPage={jumpToPage}
            />
          )}

          {tab === "document" && (
            <div className="space-y-4">
              {agreement.chunks.map((ch) => (
                <div
                  key={ch.id}
                  className={`rounded-2xl border p-5 transition ${
                    highlightPage === ch.page_number
                      ? "border-teal-500 bg-teal-50/40 ring-2 ring-teal-200"
                      : "border-slate-200 bg-white"
                  }`}
                >
                  <div className="mb-2 flex items-center justify-between text-xs">
                    <span className="font-semibold text-teal-800">
                      Page {ch.page_number} · {ch.heading}
                    </span>
                    <span className="text-slate-400">Chunk #{ch.chunk_index + 1}</span>
                  </div>
                  <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-700">{ch.text}</p>
                </div>
              ))}
            </div>
          )}

          {tab === "audit" && (
            <div className="grid gap-6 lg:grid-cols-2">
              <form
                onSubmit={submitOverride}
                className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
              >
                <div className="flex items-center gap-2">
                  <Edit3 className="h-4 w-4 text-teal-700" />
                  <h3 className="text-sm font-semibold text-slate-900">Human-in-the-Loop Term Override</h3>
                </div>
                <p className="text-xs text-slate-500">
                  Correct any extracted value. TermLens immediately recomputes effective APR, amortization,
                  and risk flags, then writes an immutable audit log entry.
                </p>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">Principal ($)</label>
                    <input
                      type="number"
                      step="0.01"
                      value={ovPrincipal}
                      onChange={(e) => setOvPrincipal(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm tabular-nums"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">Nominal Rate (%)</label>
                    <input
                      type="number"
                      step="0.01"
                      value={ovNominal}
                      onChange={(e) => setOvNominal(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm tabular-nums"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">Term (months)</label>
                    <input
                      type="number"
                      value={ovTerm}
                      onChange={(e) => setOvTerm(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm tabular-nums"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">Origination Fee ($)</label>
                    <input
                      type="number"
                      step="0.01"
                      value={ovOrigFee}
                      onChange={(e) => setOvOrigFee(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm tabular-nums"
                    />
                  </div>
                  <div className="col-span-2">
                    <label className="mb-1 block text-xs font-medium text-slate-700">Other Upfront Fees ($)</label>
                    <input
                      type="number"
                      step="0.01"
                      value={ovOtherFee}
                      onChange={(e) => setOvOtherFee(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm tabular-nums"
                    />
                  </div>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Reason for override *</label>
                  <input
                    type="text"
                    required
                    minLength={3}
                    value={ovReason}
                    onChange={(e) => setOvReason(e.target.value)}
                    placeholder="e.g. Lender revised origination fee on addendum page 3"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                {ovNotice && (
                  <p className="rounded-lg bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-700">
                    {ovNotice}
                  </p>
                )}

                <button
                  type="submit"
                  disabled={ovSaving}
                  className="inline-flex items-center gap-2 rounded-xl bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
                >
                  {ovSaving && <Loader2 className="h-4 w-4 animate-spin" />}
                  Save Override & Recompute
                </button>
              </form>

              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                <h3 className="mb-4 text-sm font-semibold text-slate-900">Audit Trail</h3>
                <p className="mb-4 break-all rounded-lg bg-slate-50 px-3 py-2 font-mono text-[10px] text-slate-500">
                  SHA-256: {agreement.file_sha256}
                </p>
                <div className="space-y-3">
                  {agreement.audit_logs.map((log) => (
                    <div key={log.id} className="rounded-xl border border-slate-200 p-3 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-semibold text-slate-800">
                          {log.action}
                        </span>
                        <span className="text-[11px] text-slate-400">{fmtDate(log.created_at)}</span>
                      </div>
                      <p className="mt-1 text-[11px] text-slate-500">Actor: {log.actor_email}</p>
                      <pre className="mt-1.5 overflow-x-auto rounded bg-slate-50 p-2 text-[10px] text-slate-600">
                        {JSON.stringify(log.details_json, null, 2)}
                      </pre>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
