"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { CheckCircle2, Loader2, Scale } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Navbar } from "@/components/Navbar";
import { api, clearToken, getToken } from "@/lib/api";
import { fmtMoney, fmtPct, gradeColor } from "@/lib/format";
import type { AgreementSummary, CompareResponse, User } from "@/lib/types";

export default function ComparePage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [agreements, setAgreements] = useState<AgreementSummary[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [result, setResult] = useState<CompareResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [comparing, setComparing] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!getToken()) {
      router.replace("/auth");
      return;
    }
    Promise.all([api.me(), api.listAgreements()])
      .then(([me, list]) => {
        setUser(me);
        setAgreements(list);
        if (list.length >= 2) {
          setSelected(list.slice(0, Math.min(3, list.length)).map((a) => a.id));
        }
      })
      .catch(() => {
        clearToken();
        router.replace("/auth");
      })
      .finally(() => setLoading(false));
  }, [router]);

  useEffect(() => {
    if (selected.length < 2) {
      setResult(null);
      return;
    }
    setComparing(true);
    setError("");
    api
      .compare(selected)
      .then(setResult)
      .catch((err) => setError(err instanceof Error ? err.message : "Comparison failed."))
      .finally(() => setComparing(false));
  }, [selected]);

  function toggle(id: string) {
    setSelected((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id);
      if (prev.length >= 4) return prev;
      return [...prev, id];
    });
  }

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-slate-500">
        <Loader2 className="mr-2 h-5 w-5 animate-spin" /> Loading agreements...
      </div>
    );
  }

  const chartData =
    result?.items.map((it) => ({
      name: it.lender_name.split(" ").slice(0, 2).join(" "),
      Principal: Math.round(it.principal_amount),
      Interest: Math.round(it.total_interest),
      Fees: Math.round(it.total_fees),
    })) || [];

  return (
    <div className="min-h-screen bg-slate-50">
      <Navbar user={user} />
      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="flex items-center gap-2">
          <Scale className="h-6 w-6 text-teal-700" />
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Side-by-Side Comparison</h1>
        </div>
        <p className="mt-1 text-sm text-slate-600">
          Select 2 to 4 agreements to compare true effective APR, total cost, fees, and risk scores.
        </p>

        {agreements.length < 2 ? (
          <div className="mt-8 rounded-2xl border border-slate-200 bg-white p-10 text-center">
            <p className="text-sm font-medium text-slate-700">
              Add at least 2 agreements in your dashboard to compare offers.
            </p>
            <Link
              href="/dashboard"
              className="mt-4 inline-block rounded-xl bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800"
            >
              Go to Dashboard
            </Link>
          </div>
        ) : (
          <>
            <div className="mt-6 flex flex-wrap gap-2">
              {agreements.map((ag) => {
                const active = selected.includes(ag.id);
                return (
                  <button
                    key={ag.id}
                    onClick={() => toggle(ag.id)}
                    className={`rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
                      active
                        ? "border-teal-600 bg-teal-50 text-teal-900 ring-1 ring-teal-500"
                        : "border-slate-200 bg-white text-slate-700 hover:border-slate-300"
                    }`}
                  >
                    {ag.lender_name} · {fmtMoney(ag.terms?.principal_amount, 0)}
                  </button>
                );
              })}
            </div>

            {error && (
              <div className="mt-4 rounded-xl bg-rose-50 px-4 py-3 text-xs text-rose-700">{error}</div>
            )}

            {comparing && (
              <div className="mt-6 flex items-center gap-2 text-sm text-slate-500">
                <Loader2 className="h-4 w-4 animate-spin text-teal-700" /> Comparing offers...
              </div>
            )}

            {result && (
              <div className="mt-6 space-y-6">
                <div className="rounded-2xl border border-teal-200 bg-teal-50/70 p-5">
                  <div className="flex items-start gap-2.5">
                    <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-teal-700" />
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wide text-teal-800">
                        TermLens Recommendation · Save up to {fmtMoney(result.max_total_cost_savings)}
                      </p>
                      <p className="mt-1 text-sm text-slate-800">{result.recommendation}</p>
                    </div>
                  </div>
                </div>

                <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">
                  <table className="min-w-full divide-y divide-slate-200 text-sm">
                    <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                      <tr>
                        <th className="px-6 py-3">Metric</th>
                        {result.items.map((it) => (
                          <th key={it.agreement_id} className="px-5 py-3 text-slate-900">
                            <Link
                              href={`/agreements/${it.agreement_id}`}
                              className="hover:text-teal-700"
                            >
                              {it.lender_name}
                            </Link>
                            <p className="text-[11px] font-normal normal-case text-slate-500">
                              {it.term_months} mo · {it.rate_type.replace("_", " ")}
                            </p>
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 tabular-nums">
                      <tr>
                        <td className="px-6 py-3 font-medium text-slate-600">Principal</td>
                        {result.items.map((it) => (
                          <td key={it.agreement_id} className="px-5 py-3 font-semibold text-slate-900">
                            {fmtMoney(it.principal_amount, 0)}
                          </td>
                        ))}
                      </tr>
                      <tr>
                        <td className="px-6 py-3 font-medium text-slate-600">True Effective APR</td>
                        {result.items.map((it) => (
                          <td key={it.agreement_id} className="px-5 py-3">
                            <span
                              className={
                                it.agreement_id === result.lowest_effective_apr_id
                                  ? "rounded bg-emerald-50 px-2 py-0.5 font-bold text-emerald-700"
                                  : "font-semibold text-slate-900"
                              }
                            >
                              {fmtPct(it.effective_apr_pct)}
                            </span>
                          </td>
                        ))}
                      </tr>
                      <tr>
                        <td className="px-6 py-3 font-medium text-slate-600">Monthly Payment</td>
                        {result.items.map((it) => (
                          <td key={it.agreement_id} className="px-5 py-3">
                            <span
                              className={
                                it.agreement_id === result.lowest_monthly_payment_id
                                  ? "rounded bg-emerald-50 px-2 py-0.5 font-bold text-emerald-700"
                                  : "text-slate-900"
                              }
                            >
                              {fmtMoney(it.monthly_payment)}
                            </span>
                          </td>
                        ))}
                      </tr>
                      <tr>
                        <td className="px-6 py-3 font-medium text-slate-600">Total Fees</td>
                        {result.items.map((it) => (
                          <td key={it.agreement_id} className="px-5 py-3 text-slate-800">
                            {fmtMoney(it.total_fees)}
                          </td>
                        ))}
                      </tr>
                      <tr>
                        <td className="px-6 py-3 font-medium text-slate-600">Total Interest</td>
                        {result.items.map((it) => (
                          <td key={it.agreement_id} className="px-5 py-3 text-slate-800">
                            {fmtMoney(it.total_interest)}
                          </td>
                        ))}
                      </tr>
                      <tr className="bg-slate-50/60">
                        <td className="px-6 py-3 font-semibold text-slate-900">Total Cost</td>
                        {result.items.map((it) => (
                          <td key={it.agreement_id} className="px-5 py-3">
                            <span
                              className={
                                it.agreement_id === result.lowest_total_cost_id
                                  ? "rounded bg-emerald-100 px-2 py-0.5 font-bold text-emerald-800"
                                  : "font-bold text-slate-900"
                              }
                            >
                              {fmtMoney(it.total_cost)}
                            </span>
                          </td>
                        ))}
                      </tr>
                      <tr>
                        <td className="px-6 py-3 font-medium text-slate-600">Prepayment Penalty</td>
                        {result.items.map((it) => (
                          <td key={it.agreement_id} className="px-5 py-3">
                            {it.prepayment_penalty_present ? (
                              <span className="font-semibold text-rose-600">Yes</span>
                            ) : (
                              <span className="font-semibold text-emerald-700">None</span>
                            )}
                          </td>
                        ))}
                      </tr>
                      <tr>
                        <td className="px-6 py-3 font-medium text-slate-600">Risk Grade</td>
                        {result.items.map((it) => (
                          <td key={it.agreement_id} className="px-5 py-3">
                            <span
                              className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-bold ring-1 ring-inset ${gradeColor(
                                it.risk_grade
                              )}`}
                            >
                              {it.risk_grade} ({it.risk_score}/100)
                            </span>
                          </td>
                        ))}
                      </tr>
                    </tbody>
                  </table>
                </div>

                <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                  <h2 className="mb-4 text-sm font-semibold text-slate-900">Total Cost Breakdown</h2>
                  <div className="h-72 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={chartData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                        <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#475569" }} />
                        <YAxis
                          tickFormatter={(v) => `$${(v / 1000).toFixed(0)}k`}
                          tick={{ fontSize: 11, fill: "#64748b" }}
                        />
                        <Tooltip formatter={(val: number) => fmtMoney(val, 0)} />
                        <Legend />
                        <Bar dataKey="Principal" stackId="a" fill="#0f766e" radius={[0, 0, 0, 0]} />
                        <Bar dataKey="Interest" stackId="a" fill="#38bdf8" />
                        <Bar dataKey="Fees" stackId="a" fill="#f43f5e" radius={[6, 6, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}
