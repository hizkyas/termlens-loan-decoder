"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Activity, AlertTriangle, BrainCircuit, CheckCircle2, Loader2, Sparkles } from "lucide-react";
import {
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import { api } from "@/lib/api";
import { fmtPct } from "@/lib/format";
import type { MLInsights } from "@/lib/types";

const CLUSTER_COLORS = ["#0f766e", "#2563eb", "#d97706", "#e11d48"];

function labelBadge(label: string) {
  if (label === "safe_standard") return "bg-emerald-50 text-emerald-700 ring-emerald-200";
  if (label === "fee_trap" || label === "balloon_payment" || label === "prepayment_penalty") {
    return "bg-rose-50 text-rose-700 ring-rose-200";
  }
  return "bg-amber-50 text-amber-800 ring-amber-200";
}

function verdictStyle(v: string) {
  switch (v) {
    case "below_market":
      return { text: "Below Market (Strong Deal)", cls: "bg-emerald-50 text-emerald-700 ring-emerald-200" };
    case "fair_market":
      return { text: "Fair Market Pricing", cls: "bg-teal-50 text-teal-800 ring-teal-200" };
    case "above_market":
      return { text: "Above Market Rate", cls: "bg-amber-50 text-amber-800 ring-amber-200" };
    default:
      return { text: "Significantly Overpriced", cls: "bg-rose-50 text-rose-700 ring-rose-200" };
  }
}

export function MLInsightsPanel({
  agreementId,
  onJumpToPage,
}: {
  agreementId: string;
  onJumpToPage: (page: number) => void;
}) {
  const [data, setData] = useState<MLInsights | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    api
      .getMLInsights(agreementId)
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to run ML inference."))
      .finally(() => setLoading(false));
  }, [agreementId]);

  if (loading) {
    return (
      <div className="flex items-center justify-center rounded-2xl border border-slate-200 bg-white py-16 text-sm text-slate-500">
        <Loader2 className="mr-2 h-5 w-5 animate-spin text-teal-700" />
        Running regression, Isolation Forest, K-Means/PCA & NLP clause classifier...
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="rounded-2xl bg-rose-50 p-6 text-sm text-rose-700 ring-1 ring-inset ring-rose-200">
        {error || "No ML insights available."}
      </div>
    );
  }

  const reg = data.fair_apr_regression;
  const anom = data.anomaly_detection;
  const cl = data.market_clustering;
  const cls = data.clause_classification;
  const v = verdictStyle(reg.verdict);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs text-slate-600">
        <span className="inline-flex items-center gap-1.5 font-medium text-slate-800">
          <BrainCircuit className="h-4 w-4 text-teal-700" />
          Model Bundle <code className="rounded bg-white px-1.5 py-0.5">{data.model_version}</code>
        </span>
        <Link href="/ml-lab" className="font-semibold text-teal-700 hover:underline">
          Open ML Lab & Confusion Matrix →
        </Link>
      </div>

      {/* Regression + Anomaly top cards */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900">
              Fair Market APR Prediction (Regression)
            </h3>
            <span className={`rounded-md px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset ${v.cls}`}>
              {v.text}
            </span>
          </div>
          <div className="mt-4 grid grid-cols-3 gap-3 tabular-nums">
            <div className="rounded-xl bg-slate-50 p-3">
              <p className="text-[11px] text-slate-500">Predicted Fair APR</p>
              <p className="mt-1 text-xl font-bold text-slate-900">
                {fmtPct(reg.predicted_apr_pct)}
              </p>
              <p className="text-[10px] text-slate-500">± {reg.uncertainty_mae.toFixed(2)}% MAE</p>
            </div>
            <div className="rounded-xl bg-slate-50 p-3">
              <p className="text-[11px] text-slate-500">Actual Effective APR</p>
              <p className="mt-1 text-xl font-bold text-teal-800">
                {fmtPct(reg.actual_effective_apr_pct)}
              </p>
              <p className="text-[10px] text-slate-500">IRR fee-adjusted</p>
            </div>
            <div className="rounded-xl bg-slate-50 p-3">
              <p className="text-[11px] text-slate-500">Spread vs. Market</p>
              <p
                className={`mt-1 text-xl font-bold ${
                  reg.spread_vs_market_pct >= 0.75
                    ? "text-rose-600"
                    : reg.spread_vs_market_pct <= -0.75
                    ? "text-emerald-700"
                    : "text-slate-900"
                }`}
              >
                {reg.spread_vs_market_pct >= 0 ? "+" : ""}
                {reg.spread_vs_market_pct.toFixed(2)}%
              </p>
              <p className="text-[10px] text-slate-500">
                {reg.model_name} (R² {reg.model_r2})
              </p>
            </div>
          </div>
          {reg.shap_breakdown && reg.shap_breakdown.contributions.length > 0 && (
            <div className="mt-4 border-t border-slate-100 pt-3">
              <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                SHAP Feature Attribution (Base {fmtPct(reg.shap_breakdown.base_apr_pct)} →{" "}
                {fmtPct(reg.shap_breakdown.predicted_apr_pct)})
              </p>
              <div className="space-y-1.5">
                {reg.shap_breakdown.contributions.map((c) => {
                  const pos = c.apr_contribution >= 0;
                  return (
                    <div key={c.feature} className="flex items-center justify-between text-[11px]">
                      <span className="text-slate-600">{c.label}</span>
                      <span
                        className={`tabular-nums font-semibold ${
                          pos ? "text-rose-600" : "text-emerald-700"
                        }`}
                      >
                        {pos ? "+" : ""}
                        {c.apr_contribution.toFixed(2)}% APR
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900">
              Outlier Detection (Isolation Forest)
            </h3>
            {anom.is_anomaly ? (
              <span className="inline-flex items-center gap-1 rounded-md bg-rose-50 px-2 py-0.5 text-[11px] font-semibold text-rose-700 ring-1 ring-inset ring-rose-200">
                <AlertTriangle className="h-3 w-3" /> Statistical Outlier
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-md bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700 ring-1 ring-inset ring-emerald-200">
                <CheckCircle2 className="h-3 w-3" /> Within Peer Norm
              </span>
            )}
          </div>
          <p className="mt-2 text-xs text-slate-600">
            Compared against <strong>{anom.peer_sample_size}</strong> benchmark{" "}
            <span className="font-medium">{anom.peer_group.replace("_", " ")}</span> loans.
            Isolation score: <code className="rounded bg-slate-100 px-1">{anom.isolation_score}</code>{" "}
            (more extreme than <strong>{anom.outlier_percentile}%</strong> of offers).
          </p>
          <div className="mt-4 space-y-2.5">
            {Object.entries(anom.feature_percentiles).map(([key, pct]) => (
              <div key={key} className="text-[11px]">
                <div className="mb-0.5 flex justify-between">
                  <span className="font-medium text-slate-600">{key.replaceAll("_", " ")}</span>
                  <span className="tabular-nums font-semibold text-slate-900">P{pct}</span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                  <div
                    className={`h-full rounded-full ${
                      key === "grace_period_days"
                        ? pct <= 25
                          ? "bg-rose-500"
                          : "bg-emerald-600"
                        : pct >= 85
                        ? "bg-rose-500"
                        : pct >= 60
                        ? "bg-amber-500"
                        : "bg-teal-600"
                    }`}
                    style={{ width: `${Math.min(100, Math.max(4, pct))}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* PCA 2D Cluster Map */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Activity className="h-4 w-4 text-teal-700" />
              K-Means Market Peer Clustering (PCA 2D Projection)
            </h3>
            <p className="mt-0.5 text-xs text-slate-500">
              Your loan is assigned to{" "}
              <strong className="text-slate-900">{cl.cluster_name}</strong> (Silhouette score:{" "}
              <span className="tabular-nums font-medium">{cl.silhouette_score}</span>).
            </p>
          </div>
        </div>

        <div className="mt-4 h-80 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ScatterChart margin={{ top: 10, right: 20, bottom: 10, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis type="number" dataKey="x" name="PC1" tick={{ fontSize: 11, fill: "#64748b" }} />
              <YAxis type="number" dataKey="y" name="PC2" tick={{ fontSize: 11, fill: "#64748b" }} />
              <ZAxis range={[36, 36]} />
              <Tooltip
                cursor={{ strokeDasharray: "3 3" }}
                formatter={(value: number, name: string) => [value, name]}
              />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              {cl.clusters.map((cluster, idx) => (
                <Scatter
                  key={cluster.cluster_id}
                  name={cluster.name}
                  data={cl.peer_points.filter((p) => p.cluster_id === cluster.cluster_id)}
                  fill={CLUSTER_COLORS[idx % CLUSTER_COLORS.length]}
                  fillOpacity={0.55}
                />
              ))}
              <Scatter
                name="★ This Agreement"
                data={[cl.agreement_point]}
                fill="#0f172a"
                shape="star"
              />
            </ScatterChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Supervised NLP Clause Risk Classifier */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Sparkles className="h-4 w-4 text-teal-700" />
              NLP Clause Risk Classifier ({cls.model_name}, CV F1 {cls.cv_f1_macro})
            </h3>
            <p className="mt-0.5 text-xs text-slate-500">
              Every sentence is scored across 8 risk classes with top n-gram explainability chips.
            </p>
          </div>
          <span className="rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-700">
            {cls.risky_clauses_found} risky sentences detected
          </span>
        </div>

        <div className="space-y-3">
          {cls.predictions.slice(0, 12).map((p, idx) => (
            <div
              key={`${p.page_number}-${idx}`}
              className="rounded-xl border border-slate-200 p-3.5 text-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded-md px-2 py-0.5 text-[10px] font-bold uppercase ring-1 ring-inset ${labelBadge(
                      p.predicted_label
                    )}`}
                  >
                    {p.predicted_label.replaceAll("_", " ")}
                  </span>
                  <button
                    onClick={() => onJumpToPage(p.page_number)}
                    className="font-semibold text-teal-700 hover:underline"
                  >
                    Page {p.page_number}
                  </button>
                </div>
                <span className="tabular-nums font-semibold text-slate-700">
                  {(p.confidence * 100).toFixed(1)}% confidence
                </span>
              </div>
              <p className="mt-2 leading-relaxed text-slate-700">&ldquo;{p.sentence}&rdquo;</p>
              {p.top_terms.length > 0 && (
                <div className="mt-2 flex flex-wrap items-center gap-1.5">
                  <span className="text-[10px] font-medium text-slate-400">Key signals:</span>
                  {p.top_terms.map((tok) => (
                    <span
                      key={tok}
                      className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-700"
                    >
                      {tok}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
