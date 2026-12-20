"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Activity, Download, Loader2, Save, ShieldCheck, TrendingDown } from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/lib/api";
import { fmtMoney, fmtPct } from "@/lib/format";
import type { AgreementDetail, MonteCarloResult, SimulationResponse, TilaComplianceResult } from "@/lib/types";

export function PayoffSimulator({
  agreement,
  onScenarioSaved,
}: {
  agreement: AgreementDetail;
  onScenarioSaved: () => void;
}) {
  const t = agreement.terms;
  const maxExtra = Math.max(500, Math.round((t?.monthly_payment_computed || 500) * 1.5));
  const [extraMonthly, setExtraMonthly] = useState(150);
  const [lumpSum, setLumpSum] = useState(0);
  const [lumpMonth, setLumpMonth] = useState(12);
  const [refiApr, setRefiApr] = useState(
    t ? Math.max(0, Number((t.nominal_apr_pct - 1.5).toFixed(2))) : 5.5
  );
  const [refiCost, setRefiCost] = useState(1200);
  const [saveName, setSaveName] = useState("");
  const [sim, setSim] = useState<SimulationResponse | null>(null);
  const [mc, setMc] = useState<MonteCarloResult | null>(null);
  const [tila, setTila] = useState<TilaComplianceResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedNote, setSavedNote] = useState("");

  const runSim = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.simulate(agreement.id, {
        extra_monthly_payment: extraMonthly,
        lump_sum_amount: lumpSum,
        lump_sum_month: lumpMonth,
        refinance_apr_pct: refiApr,
        refinance_closing_cost: refiCost,
      });
      setSim(res);
    } finally {
      setLoading(false);
    }
  }, [agreement.id, extraMonthly, lumpSum, lumpMonth, refiApr, refiCost]);

  useEffect(() => {
    const timer = setTimeout(runSim, 220);
    return () => clearTimeout(timer);
  }, [runSim]);

  useEffect(() => {
    Promise.all([api.runMonteCarlo(agreement.id, 500), api.getCompliance(agreement.id)])
      .then(([mcRes, tilaRes]) => {
        setMc(mcRes);
        setTila(tilaRes);
      })
      .catch(() => {});
  }, [agreement.id]);

  async function handleSaveScenario() {
    if (!saveName.trim()) return;
    setSaving(true);
    setSavedNote("");
    try {
      await api.simulate(agreement.id, {
        extra_monthly_payment: extraMonthly,
        lump_sum_amount: lumpSum,
        lump_sum_month: lumpMonth,
        refinance_apr_pct: refiApr,
        refinance_closing_cost: refiCost,
        save_name: saveName.trim(),
      });
      setSaveName("");
      setSavedNote("Scenario saved to audit trail.");
      onScenarioSaved();
    } finally {
      setSaving(false);
    }
  }

  const chartData = useMemo(() => {
    if (!sim) return [];
    const len = Math.max(sim.baseline_schedule.length, sim.accelerated_schedule.length);
    const step = len > 120 ? 6 : len > 60 ? 3 : 1;
    const rows = [];
    for (let i = 0; i < len; i += step) {
      const base = sim.baseline_schedule[i];
      const accel = sim.accelerated_schedule[i];
      rows.push({
        month: `M${i + 1}`,
        Baseline: base ? Math.round(base.remaining_balance) : 0,
        Accelerated: accel ? Math.round(accel.remaining_balance) : 0,
      });
    }
    const lastIdx = len - 1;
    if (lastIdx > 0 && lastIdx % step !== 0) {
      rows.push({
        month: `M${lastIdx + 1}`,
        Baseline: Math.round(sim.baseline_schedule[lastIdx]?.remaining_balance || 0),
        Accelerated: Math.round(sim.accelerated_schedule[lastIdx]?.remaining_balance || 0),
      });
    }
    return rows;
  }, [sim]);

  if (!t) return null;

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Controls */}
        <div className="space-y-5 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900">Payoff Controls</h3>
            {loading && <Loader2 className="h-4 w-4 animate-spin text-teal-700" />}
          </div>

          <div>
            <div className="mb-1 flex justify-between text-xs">
              <span className="font-medium text-slate-700">Extra Monthly Payment</span>
              <span className="tabular-nums font-semibold text-teal-700">{fmtMoney(extraMonthly, 0)}</span>
            </div>
            <input
              type="range"
              min={0}
              max={maxExtra}
              step={25}
              value={extraMonthly}
              onChange={(e) => setExtraMonthly(Number(e.target.value))}
              className="w-full accent-teal-700"
            />
          </div>

          <div>
            <div className="mb-1 flex justify-between text-xs">
              <span className="font-medium text-slate-700">One-Time Lump Sum</span>
              <span className="tabular-nums font-semibold text-teal-700">{fmtMoney(lumpSum, 0)}</span>
            </div>
            <input
              type="range"
              min={0}
              max={Math.max(5000, Math.round(t.principal_amount * 0.4))}
              step={250}
              value={lumpSum}
              onChange={(e) => setLumpSum(Number(e.target.value))}
              className="w-full accent-teal-700"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">
              Apply Lump Sum at Month
            </label>
            <input
              type="number"
              min={1}
              max={t.term_months}
              value={lumpMonth}
              onChange={(e) => setLumpMonth(Math.max(1, Math.min(t.term_months, Number(e.target.value) || 1)))}
              className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm tabular-nums"
            />
          </div>

          <hr className="border-slate-100" />
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Refinance Break-Even Test
          </p>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-[11px] font-medium text-slate-600">New APR (%)</label>
              <input
                type="number"
                step="0.1"
                min={0}
                max={40}
                value={refiApr}
                onChange={(e) => setRefiApr(Number(e.target.value) || 0)}
                className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm tabular-nums"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-medium text-slate-600">Closing Cost ($)</label>
              <input
                type="number"
                step="100"
                min={0}
                value={refiCost}
                onChange={(e) => setRefiCost(Number(e.target.value) || 0)}
                className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm tabular-nums"
              />
            </div>
          </div>

          <div className="pt-2">
            <label className="mb-1 block text-xs font-medium text-slate-700">Save Scenario</label>
            <div className="flex gap-2">
              <input
                type="text"
                value={saveName}
                onChange={(e) => setSaveName(e.target.value)}
                placeholder="e.g. Aggressive payoff"
                className="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
              />
              <button
                onClick={handleSaveScenario}
                disabled={saving || !saveName.trim()}
                className="inline-flex items-center gap-1 rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-teal-800 disabled:opacity-50"
              >
                <Save className="h-3.5 w-3.5" />
                Save
              </button>
            </div>
            {savedNote && <p className="mt-1.5 text-xs font-medium text-emerald-700">{savedNote}</p>}
          </div>

          <button
            onClick={() =>
              api.download(
                `/api/v1/agreements/${agreement.id}/export/amortization.csv?extra_monthly=${extraMonthly}`,
                `termlens_amortization_${agreement.id.slice(0, 8)}.csv`
              )
            }
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-300 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            Export Amortization CSV
          </button>
        </div>

        {/* Results & Chart */}
        <div className="space-y-4 lg:col-span-2">
          {sim && (
            <>
              <div className="grid gap-3 sm:grid-cols-4">
                <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                  <p className="text-[11px] font-medium text-slate-500">Interest Saved</p>
                  <p className="mt-1 text-lg font-bold tabular-nums text-emerald-700">
                    {fmtMoney(sim.interest_saved)}
                  </p>
                </div>
                <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                  <p className="text-[11px] font-medium text-slate-500">Months Saved</p>
                  <p className="mt-1 text-lg font-bold tabular-nums text-teal-700">
                    {sim.months_saved} mo
                  </p>
                </div>
                <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                  <p className="text-[11px] font-medium text-slate-500">Net After Penalty</p>
                  <p
                    className={`mt-1 text-lg font-bold tabular-nums ${
                      sim.net_savings_after_penalty >= 0 ? "text-slate-900" : "text-rose-600"
                    }`}
                  >
                    {fmtMoney(sim.net_savings_after_penalty)}
                  </p>
                  {sim.prepayment_penalty_estimate > 0 && (
                    <p className="text-[10px] text-rose-600">
                      Est. penalty: {fmtMoney(sim.prepayment_penalty_estimate)}
                    </p>
                  )}
                </div>
                <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                  <p className="text-[11px] font-medium text-slate-500">Refi Break-Even</p>
                  <p className="mt-1 text-lg font-bold tabular-nums text-slate-900">
                    {sim.refinance_break_even_month ? `Month ${sim.refinance_break_even_month}` : "N/A"}
                  </p>
                  {sim.refinance_monthly_payment !== null && (
                    <p className="text-[10px] text-slate-500">
                      {fmtPct(refiApr)} → {fmtMoney(sim.refinance_monthly_payment)}/mo
                    </p>
                  )}
                </div>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="mb-3 flex items-center gap-2">
                  <TrendingDown className="h-4 w-4 text-teal-700" />
                  <h3 className="text-sm font-semibold text-slate-900">Remaining Balance Trajectory</h3>
                </div>
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={chartData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="month" tick={{ fontSize: 11, fill: "#64748b" }} />
                      <YAxis
                        tickFormatter={(v) => `$${(v / 1000).toFixed(0)}k`}
                        tick={{ fontSize: 11, fill: "#64748b" }}
                      />
                      <Tooltip
                        formatter={(val: number) => fmtMoney(val, 0)}
                        contentStyle={{ borderRadius: 12, borderColor: "#cbd5e1", fontSize: 12 }}
                      />
                      <Legend wrapperStyle={{ fontSize: 12 }} />
                      <Area
                        type="monotone"
                        dataKey="Baseline"
                        stroke="#94a3b8"
                        fill="#e2e8f0"
                        fillOpacity={0.45}
                        strokeWidth={2}
                      />
                      <Area
                        type="monotone"
                        dataKey="Accelerated"
                        stroke="#0f766e"
                        fill="#99f6e4"
                        fillOpacity={0.45}
                        strokeWidth={2}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </>
          )}
        </div>
      </div>

      {mc && (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm lg:col-span-2">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Activity className="h-4 w-4 text-teal-700" />
                <h3 className="text-sm font-semibold text-slate-900">
                  Monte Carlo Rate-Path Stress Test ({mc.paths} Vasicek paths)
                </h3>
              </div>
              <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-semibold tabular-nums text-slate-700">
                P90 Shock: +{mc.p90_payment_shock_pct}% (Cap {fmtPct(mc.rate_cap_pct)})
              </span>
            </div>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={mc.trajectory}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="year" tickFormatter={(v) => `Yr ${v}`} tick={{ fontSize: 11, fill: "#64748b" }} />
                  <YAxis tickFormatter={(v) => `$${v}`} tick={{ fontSize: 11, fill: "#64748b" }} />
                  <Tooltip formatter={(val: number) => fmtMoney(val)} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Line type="monotone" dataKey="p10_payment" name="P10 Optimistic" stroke="#10b981" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="p50_payment" name="P50 Median" stroke="#0f766e" strokeWidth={2.5} dot={false} />
                  <Line type="monotone" dataKey="p90_payment" name="P90 Stress" stroke="#f59e0b" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="p99_payment" name="P99 Tail Risk" stroke="#e11d48" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          {tila && (
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="mb-3 flex items-center justify-between">
                <span className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
                  <ShieldCheck className="h-4 w-4 text-teal-700" />
                  TILA / Reg-Z Check
                </span>
                <span
                  className={`rounded-md px-2 py-0.5 text-[10px] font-bold uppercase ${
                    tila.overall_status === "compliant"
                      ? "bg-emerald-50 text-emerald-700"
                      : tila.overall_status === "non_compliant"
                      ? "bg-rose-50 text-rose-700"
                      : "bg-amber-50 text-amber-800"
                  }`}
                >
                  {tila.overall_status.replace("_", " ")}
                </span>
              </div>
              <p className="mb-3 text-[11px] text-slate-500">
                Tolerance: ±{tila.apr_tolerance_pct.toFixed(3)}% ({tila.is_irregular_transaction ? "irregular/balloon" : "regular"})
              </p>
              <div className="space-y-2.5">
                {tila.checks.map((ck) => (
                  <div key={ck.rule} className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-slate-800">{ck.rule}</span>
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] font-bold uppercase ${
                          ck.status === "pass"
                            ? "bg-emerald-100 text-emerald-800"
                            : ck.status === "fail"
                            ? "bg-rose-100 text-rose-800"
                            : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {ck.status}
                      </span>
                    </div>
                    <p className="mt-1 text-[11px] text-slate-600">{ck.actual}</p>
                    <p className="text-[10px] text-slate-400">Expected: {ck.expected}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {agreement.scenarios.length > 0 && (
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">Saved Scenarios</h3>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {agreement.scenarios.map((sc) => (
              <div key={sc.id} className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 text-xs">
                <p className="font-semibold text-slate-900">{sc.name}</p>
                <p className="mt-1 tabular-nums text-slate-600">
                  +{fmtMoney(sc.extra_monthly_payment, 0)}/mo · Lump {fmtMoney(sc.lump_sum_amount, 0)}
                </p>
                <p className="mt-1 font-medium text-emerald-700 tabular-nums">
                  Saves {fmtMoney(sc.interest_saved)} ({sc.months_saved} mo)
                </p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
