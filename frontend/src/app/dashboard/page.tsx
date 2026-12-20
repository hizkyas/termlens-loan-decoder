"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ChangeEvent, DragEvent, useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  FilePlus2,
  Loader2,
  Scale,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { Navbar } from "@/components/Navbar";
import { api, clearToken, getToken } from "@/lib/api";
import { fmtDate, fmtLoanType, fmtMoney, fmtPct, gradeColor } from "@/lib/format";
import type { AgreementSummary, SampleInfo, User } from "@/lib/types";

export default function DashboardPage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [agreements, setAgreements] = useState<AgreementSummary[]>([]);
  const [samples, setSamples] = useState<SampleInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [uploadStage, setUploadStage] = useState<{ stage: string; pct: number } | null>(null);
  const [error, setError] = useState("");
  const [dragActive, setDragActive] = useState(false);

  async function refresh() {
    const [me, list, sampleList] = await Promise.all([
      api.me(),
      api.listAgreements(),
      api.listSamples(),
    ]);
    setUser(me);
    setAgreements(list);
    setSamples(sampleList);
  }

  useEffect(() => {
    if (!getToken()) {
      router.replace("/auth");
      return;
    }
    refresh()
      .catch(() => {
        clearToken();
        router.replace("/auth");
      })
      .finally(() => setLoading(false));
  }, [router]);

  async function handleFile(file: File) {
    setError("");
    setBusy("upload");
    setUploadStage({ stage: "queued", pct: 5 });
    try {
      const job = await api.uploadAgreementAsync(file);
      let current = job;
      while (current.status === "queued" || current.status === "processing") {
        setUploadStage({ stage: current.stage, pct: current.progress_pct });
        await new Promise((r) => setTimeout(r, 250));
        current = await api.getJob(job.job_id);
      }
      if (current.status === "failed" || !current.agreement_id) {
        throw new Error(current.error || "Async analysis failed.");
      }
      router.push(`/agreements/${current.agreement_id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to analyze file.");
    } finally {
      setBusy(null);
      setUploadStage(null);
    }
  }

  function onFileInput(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) handleFile(file);
    e.target.value = "";
  }

  function onDrop(e: DragEvent<HTMLLabelElement>) {
    e.preventDefault();
    setDragActive(false);
    const file = e.dataTransfer.files?.[0];
    if (file) handleFile(file);
  }

  async function handleLoadSample(sampleId: SampleInfo["sample_id"]) {
    setError("");
    setBusy(sampleId);
    try {
      const created = await api.loadSample(sampleId);
      router.push(`/agreements/${created.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sample.");
    } finally {
      setBusy(null);
    }
  }

  async function handleDelete(id: string) {
    setBusy(`del:${id}`);
    try {
      await api.deleteAgreement(id);
      setAgreements((prev) => prev.filter((a) => a.id !== id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete agreement.");
    } finally {
      setBusy(null);
    }
  }

  const totalPrincipal = agreements.reduce((acc, a) => acc + (a.terms?.principal_amount || 0), 0);
  const totalHighRisks = agreements.reduce((acc, a) => acc + a.open_high_risks, 0);
  const avgEffectiveApr = agreements.length
    ? agreements.reduce((acc, a) => acc + (a.terms?.effective_apr_pct || 0), 0) / agreements.length
    : 0;

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-slate-500">
        <Loader2 className="mr-2 h-5 w-5 animate-spin" /> Loading workspace...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <Navbar user={user} />
      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">Agreement Portfolio</h1>
            <p className="mt-1 text-sm text-slate-600">
              Upload any loan, mortgage, or credit PDF to uncover effective APR and cited risk clauses.
            </p>
          </div>
          {agreements.length >= 2 && (
            <Link
              href="/compare"
              className="inline-flex items-center gap-2 rounded-xl border border-teal-200 bg-teal-50 px-4 py-2 text-sm font-semibold text-teal-800 hover:bg-teal-100"
            >
              <Scale className="h-4 w-4" />
              Compare Offers ({agreements.length})
            </Link>
          )}
        </div>

        {/* Summary KPIs */}
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-xs font-medium text-slate-500">Agreements Analyzed</p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-slate-900">{agreements.length}</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-xs font-medium text-slate-500">Total Principal Reviewed</p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
              {fmtMoney(totalPrincipal, 0)}
            </p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-xs font-medium text-slate-500">Avg. Effective APR</p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
              {agreements.length ? fmtPct(avgEffectiveApr) : "—"}
            </p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-xs font-medium text-slate-500">Open High-Severity Flags</p>
            <p className={`mt-1 text-2xl font-bold tabular-nums ${totalHighRisks > 0 ? "text-rose-600" : "text-emerald-700"}`}>
              {totalHighRisks}
            </p>
          </div>
        </div>

        {error && (
          <div className="mt-6 rounded-xl bg-rose-50 px-4 py-3 text-sm font-medium text-rose-700 ring-1 ring-inset ring-rose-200">
            {error}
          </div>
        )}

        {/* Upload + Quick Samples */}
        <div className="mt-6 grid gap-6 lg:grid-cols-3">
          <label
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={onDrop}
            className={`flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed p-8 text-center transition lg:col-span-2 ${
              dragActive
                ? "border-teal-500 bg-teal-50/70"
                : "border-slate-300 bg-white hover:border-teal-400 hover:bg-slate-50/70"
            }`}
          >
            <input
              type="file"
              accept=".pdf,.txt,.md"
              className="hidden"
              onChange={onFileInput}
              disabled={busy !== null}
            />
            {busy === "upload" ? (
              <div className="w-full max-w-xs">
                <Loader2 className="mx-auto h-9 w-9 animate-spin text-teal-700" />
                <p className="mt-3 text-sm font-semibold text-slate-900">
                  {uploadStage ? `Stage: ${uploadStage.stage.replaceAll("_", " ")} (${uploadStage.pct}%)` : "Analyzing..."}
                </p>
                <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-200">
                  <div
                    className="h-full bg-teal-700 transition-all duration-200"
                    style={{ width: `${uploadStage?.pct || 15}%` }}
                  />
                </div>
              </div>
            ) : (
              <>
                <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-teal-50 text-teal-700">
                  <Upload className="h-6 w-6" />
                </div>
                <p className="mt-3 text-sm font-semibold text-slate-900">
                  Drop a loan agreement PDF here, or click to browse
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  Supports PDF, TXT, and Markdown (up to 15 MB). Stored privately per account.
                </p>
              </>
            )}
          </label>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Sparkles className="h-4 w-4 text-teal-700" />
              Try Realistic Sample PDFs
            </div>
            <div className="space-y-2.5">
              {samples.map((s) => (
                <button
                  key={s.sample_id}
                  onClick={() => handleLoadSample(s.sample_id)}
                  disabled={busy !== null}
                  className="flex w-full items-center justify-between rounded-xl border border-slate-200 px-3.5 py-2.5 text-left transition hover:border-teal-300 hover:bg-teal-50/40 disabled:opacity-60"
                >
                  <div className="min-w-0 pr-2">
                    <p className="truncate text-xs font-semibold text-slate-900">{s.lender_name}</p>
                    <p className="truncate text-[11px] text-slate-500">{fmtLoanType(s.loan_type)}</p>
                  </div>
                  {busy === s.sample_id ? (
                    <Loader2 className="h-4 w-4 shrink-0 animate-spin text-teal-700" />
                  ) : (
                    <FilePlus2 className="h-4 w-4 shrink-0 text-teal-700" />
                  )}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Agreements Table */}
        <div className="mt-8 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="border-b border-slate-200 px-6 py-4">
            <h2 className="text-base font-semibold text-slate-900">Saved Agreements</h2>
          </div>

          {agreements.length === 0 ? (
            <div className="px-6 py-14 text-center">
              <p className="text-sm font-medium text-slate-700">No agreements yet</p>
              <p className="mt-1 text-xs text-slate-500">
                Upload a PDF or click one of the realistic sample agreements above to run your first audit.
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-6 py-3">Agreement</th>
                    <th className="px-4 py-3">Principal</th>
                    <th className="px-4 py-3">Stated → Effective APR</th>
                    <th className="px-4 py-3">Monthly</th>
                    <th className="px-4 py-3">Risk</th>
                    <th className="px-4 py-3">Analyzed</th>
                    <th className="px-6 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {agreements.map((ag) => (
                    <tr key={ag.id} className="hover:bg-slate-50/70">
                      <td className="px-6 py-4">
                        <Link
                          href={`/agreements/${ag.id}`}
                          className="font-semibold text-slate-900 hover:text-teal-700"
                        >
                          {ag.title}
                        </Link>
                        <p className="mt-0.5 text-xs text-slate-500">
                          {ag.lender_name} · {fmtLoanType(ag.loan_type)} · {ag.page_count} pg
                        </p>
                      </td>
                      <td className="px-4 py-4 tabular-nums font-medium text-slate-900">
                        {fmtMoney(ag.terms?.principal_amount, 0)}
                      </td>
                      <td className="px-4 py-4 tabular-nums">
                        <span className="text-slate-500">
                          {fmtPct(ag.terms?.stated_apr_pct ?? ag.terms?.nominal_apr_pct)}
                        </span>
                        <span className="mx-1.5 text-slate-400">→</span>
                        <span className="font-semibold text-slate-900">
                          {fmtPct(ag.terms?.effective_apr_pct)}
                        </span>
                        {(ag.terms?.apr_discrepancy_pct || 0) >= 0.75 && (
                          <span className="ml-1.5 rounded bg-rose-50 px-1.5 py-0.5 text-[10px] font-semibold text-rose-700">
                            +{ag.terms?.apr_discrepancy_pct.toFixed(2)}%
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-4 tabular-nums text-slate-700">
                        {fmtMoney(ag.terms?.monthly_payment_computed)}
                      </td>
                      <td className="px-4 py-4">
                        <div className="flex items-center gap-2">
                          <span
                            className={`inline-flex h-7 w-7 items-center justify-center rounded-lg text-xs font-bold ring-1 ring-inset ${gradeColor(
                              ag.risk_grade
                            )}`}
                          >
                            {ag.risk_grade}
                          </span>
                          {ag.open_high_risks > 0 && (
                            <span className="inline-flex items-center gap-1 text-xs font-medium text-rose-700">
                              <AlertTriangle className="h-3.5 w-3.5" />
                              {ag.open_high_risks}
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-4 text-xs text-slate-500">{fmtDate(ag.created_at)}</td>
                      <td className="px-6 py-4 text-right">
                        <div className="inline-flex items-center gap-2">
                          <Link
                            href={`/agreements/${ag.id}`}
                            className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-teal-700"
                          >
                            Inspect
                            <ArrowRight className="h-3 w-3" />
                          </Link>
                          <button
                            onClick={() => handleDelete(ag.id)}
                            disabled={busy === `del:${ag.id}`}
                            aria-label="Delete agreement"
                            className="rounded-lg border border-slate-200 p-1.5 text-slate-400 hover:border-rose-200 hover:bg-rose-50 hover:text-rose-600"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
