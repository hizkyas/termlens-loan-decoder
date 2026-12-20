"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Activity, BrainCircuit, Loader2, RefreshCw, ShieldCheck } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Navbar } from "@/components/Navbar";
import { api, clearToken, getToken } from "@/lib/api";
import type { DriftReport, ModelCard, User } from "@/lib/types";

export default function MLLabPage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [card, setCard] = useState<ModelCard | null>(null);
  const [drift, setDrift] = useState<DriftReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [retraining, setRetraining] = useState(false);
  const [notice, setNotice] = useState("");

  const loadAll = useCallback(async () => {
    const [me, mc, dr] = await Promise.all([api.me(), api.getModelCard(), api.getDriftReport()]);
    setUser(me);
    setCard(mc);
    setDrift(dr);
  }, []);

  useEffect(() => {
    if (!getToken()) {
      router.replace("/auth");
      return;
    }
    loadAll()
      .catch(() => {
        clearToken();
        router.replace("/auth");
      })
      .finally(() => setLoading(false));
  }, [loadAll, router]);

  async function handleRetrain() {
    setRetraining(true);
    setNotice("");
    try {
      const updated = await api.retrainModels();
      setCard(updated);
      setNotice(`Models retrained successfully (SHA-256: ${updated.artifact_sha256.slice(0, 12)}...).`);
    } finally {
      setRetraining(false);
    }
  }

  if (loading || !card) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-slate-500">
        <Loader2 className="mr-2 h-5 w-5 animate-spin text-teal-700" /> Loading Model Card...
      </div>
    );
  }

  const maxCm = Math.max(1, ...card.clause_classifier.confusion_matrix.flat());

  return (
    <div className="min-h-screen bg-slate-50">
      <Navbar user={user} />
      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight text-slate-900">
              <BrainCircuit className="h-6 w-6 text-teal-700" />
              ML Lab & Model Card
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Cross-validated benchmarks, confusion matrix, feature importances, cluster sweeps, and PSI data drift.
            </p>
          </div>
          <button
            onClick={handleRetrain}
            disabled={retraining}
            className="inline-flex items-center gap-2 rounded-xl bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
          >
            <RefreshCw className={`h-4 w-4 ${retraining ? "animate-spin" : ""}`} />
            {retraining ? "Retraining..." : "Retrain All Models"}
          </button>
        </div>

        {notice && (
          <div className="mt-4 rounded-xl bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-700 ring-1 ring-inset ring-emerald-200">
            {notice}
          </div>
        )}

        <div className="mt-5 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600">
          <div className="flex flex-wrap items-center gap-4">
            <span className="inline-flex items-center gap-1 font-semibold text-slate-900">
              <ShieldCheck className="h-4 w-4 text-teal-700" />
              Version: {card.model_version}
            </span>
            <span className="font-mono text-[11px]">SHA-256: {card.artifact_sha256.slice(0, 20)}...</span>
            <span>Trained: {new Date(card.trained_at).toLocaleString()}</span>
          </div>
          <p className="mt-1.5 text-[11px] text-slate-500">{card.disclaimer}</p>
        </div>

        {/* Summary KPIs */}
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-xs text-slate-500">NLP Classifier Macro F1</p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-teal-800">
              {card.clause_classifier.best_metrics.f1_macro}
            </p>
            <p className="text-[11px] text-slate-500">
              ROC-AUC {card.clause_classifier.best_metrics.roc_auc_macro} · {card.clause_classifier.selected_model}
            </p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-xs text-slate-500">APR Regressor R²</p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-teal-800">
              {card.apr_regressor.best_metrics.r2}
            </p>
            <p className="text-[11px] text-slate-500">
              MAE ±{card.apr_regressor.best_metrics.mae}% · RMSE {card.apr_regressor.best_metrics.rmse}%
            </p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-xs text-slate-500">Isolation Forest ROC-AUC</p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-teal-800">
              {card.anomaly_detector.roc_auc_vs_injected_outliers}
            </p>
            <p className="text-[11px] text-slate-500">
              PR-AUC {card.anomaly_detector.pr_auc_vs_injected_outliers} · F1 {card.anomaly_detector.f1_vs_injected_outliers}
            </p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-xs text-slate-500">K-Means Silhouette (k={card.market_clustering.selected_k})</p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-teal-800">
              {card.market_clustering.silhouette_score}
            </p>
            <p className="text-[11px] text-slate-500">
              Davies-Bouldin {card.market_clustering.davies_bouldin_index}
            </p>
          </div>
        </div>

        {/* Model Comparisons */}
        <div className="mt-6 grid gap-6 lg:grid-cols-2">
          <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="mb-3 text-sm font-semibold text-slate-900">
              Clause Classifier Benchmark ({card.clause_classifier.cv_strategy})
            </h2>
            <table className="min-w-full divide-y divide-slate-200 text-xs tabular-nums">
              <thead>
                <tr className="text-left text-slate-500">
                  <th className="py-2 pr-3">Model</th>
                  <th className="py-2 pr-3">Accuracy</th>
                  <th className="py-2 pr-3">Macro F1</th>
                  <th className="py-2">ROC-AUC</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {card.clause_classifier.model_comparison.map((row) => (
                  <tr
                    key={row.model}
                    className={row.model === card.clause_classifier.selected_model ? "bg-teal-50/70 font-semibold" : ""}
                  >
                    <td className="py-2 pr-3 font-mono">{row.model}</td>
                    <td className="py-2 pr-3">{row.cv_accuracy}</td>
                    <td className="py-2 pr-3">{row.cv_f1_macro}</td>
                    <td className="py-2">{row.cv_roc_auc_macro}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="mb-3 text-sm font-semibold text-slate-900">
              Fair APR Regressor Benchmark ({card.apr_regressor.cv_strategy})
            </h2>
            <table className="min-w-full divide-y divide-slate-200 text-xs tabular-nums">
              <thead>
                <tr className="text-left text-slate-500">
                  <th className="py-2 pr-3">Model</th>
                  <th className="py-2 pr-3">MAE</th>
                  <th className="py-2 pr-3">RMSE</th>
                  <th className="py-2">R²</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {card.apr_regressor.model_comparison.map((row) => (
                  <tr
                    key={row.model}
                    className={row.model === card.apr_regressor.selected_model ? "bg-teal-50/70 font-semibold" : ""}
                  >
                    <td className="py-2 pr-3 font-mono">{row.model}</td>
                    <td className="py-2 pr-3">±{row.cv_mae}%</td>
                    <td className="py-2 pr-3">{row.cv_rmse}%</td>
                    <td className="py-2">{row.cv_r2}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Confusion Matrix & Feature Importance */}
        <div className="mt-6 grid gap-6 lg:grid-cols-2">
          <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="mb-3 text-sm font-semibold text-slate-900">
              8-Class Confusion Matrix (Out-of-Fold CV)
            </h2>
            <table className="border-collapse text-[10px] tabular-nums">
              <thead>
                <tr>
                  <th className="p-1 text-left text-slate-400">True \ Pred</th>
                  {card.clause_classifier.classes.map((c) => (
                    <th key={c} className="p-1 font-medium text-slate-600">
                      {c.split("_")[0].slice(0, 5)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {card.clause_classifier.confusion_matrix.map((row, i) => (
                  <tr key={card.clause_classifier.classes[i]}>
                    <td className="pr-2 font-medium text-slate-600">
                      {card.clause_classifier.classes[i].replaceAll("_", " ")}
                    </td>
                    {row.map((val, j) => {
                      const intensity = val / maxCm;
                      const bg =
                        i === j
                          ? `rgba(15, 118, 110, ${Math.max(0.12, intensity)})`
                          : val > 0
                          ? `rgba(225, 29, 72, ${Math.max(0.18, intensity)})`
                          : "#f8fafc";
                      return (
                        <td
                          key={j}
                          style={{ backgroundColor: bg }}
                          className={`h-7 w-9 border border-white text-center font-semibold ${
                            intensity > 0.55 ? "text-white" : "text-slate-800"
                          }`}
                        >
                          {val}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="mb-3 text-sm font-semibold text-slate-900">
              Regression Feature Importance (Top 10)
            </h2>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={card.apr_regressor.feature_importance}
                  layout="vertical"
                  margin={{ left: 20, right: 16 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" tick={{ fontSize: 11, fill: "#64748b" }} />
                  <YAxis
                    type="category"
                    dataKey="feature"
                    width={130}
                    tick={{ fontSize: 10, fill: "#475569" }}
                  />
                  <Tooltip />
                  <Bar dataKey="importance" fill="#0f766e" radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        {/* Data Drift Monitor */}
        {drift && (
          <div className="mt-6 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <Activity className="h-4 w-4 text-teal-700" />
                Data Drift Monitor (Population Stability Index — PSI)
              </h2>
              <span className="rounded-md bg-slate-100 px-2.5 py-0.5 text-xs font-semibold uppercase text-slate-700">
                {drift.status.replaceAll("_", " ")}
              </span>
            </div>
            {drift.status === "insufficient_data" ? (
              <p className="mt-3 text-xs text-slate-600">{drift.message}</p>
            ) : (
              <div className="mt-4 overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-xs tabular-nums">
                  <thead>
                    <tr className="text-left text-slate-500">
                      <th className="py-2 pr-4">Feature</th>
                      <th className="py-2 pr-4">PSI</th>
                      <th className="py-2 pr-4">Observed Mean</th>
                      <th className="py-2 pr-4">Baseline Median</th>
                      <th className="py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {drift.features.map((f) => (
                      <tr key={f.feature}>
                        <td className="py-2 pr-4 font-mono text-slate-800">{f.feature}</td>
                        <td className="py-2 pr-4 font-semibold">{f.psi}</td>
                        <td className="py-2 pr-4">{f.observed_mean}</td>
                        <td className="py-2 pr-4">{f.baseline_median}</td>
                        <td className="py-2">
                          <span
                            className={`rounded px-2 py-0.5 text-[10px] font-bold uppercase ${
                              f.severity === "high"
                                ? "bg-rose-50 text-rose-700"
                                : f.severity === "moderate"
                                ? "bg-amber-50 text-amber-800"
                                : "bg-emerald-50 text-emerald-700"
                            }`}
                          >
                            {f.severity}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
