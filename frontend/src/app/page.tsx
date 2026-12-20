import Link from "next/link";
import { ArrowRight, Calculator, CheckCircle2, FileSearch, Scale, ShieldAlert } from "lucide-react";
import { Navbar } from "@/components/Navbar";

const FEATURES = [
  {
    icon: Calculator,
    title: "True Effective APR Engine",
    desc: "All math runs in a deterministic IRR & amortization engine—never an LLM—revealing the real borrowing cost after origination, processing, and annual fees.",
  },
  {
    icon: FileSearch,
    title: "Verified Page Citations",
    desc: "Every extracted term and risk clause is verified directly against the parsed PDF chunks with page numbers and exact verbatim quotes.",
  },
  {
    icon: ShieldAlert,
    title: "Fine-Print Risk Scoring",
    desc: "Automatically flags APR gaps, prepayment penalties, balloon payments, ARM rate resets, short grace periods, cross-collateralization, and arbitration clauses.",
  },
  {
    icon: Scale,
    title: "Compare & Simulate Payoff",
    desc: "Stack 2–4 loan offers side by side, test extra monthly payments or refinancing break-even dates, and export full CSV amortization schedules.",
  },
];

export default function HomePage() {
  return (
    <div className="min-h-screen bg-slate-50">
      <Navbar />
      <main className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="mx-auto max-w-3xl text-center">
          <div className="mb-5 inline-flex items-center gap-2 rounded-full bg-teal-50 px-3.5 py-1 text-xs font-medium text-teal-800 ring-1 ring-inset ring-teal-200">
            <CheckCircle2 className="h-3.5 w-3.5" />
            Deterministic Financial Math + Cited AI Extraction
          </div>
          <h1 className="text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl">
            Decode loan & credit agreements before you sign
          </h1>
          <p className="mt-5 text-lg leading-relaxed text-slate-600">
            Upload a mortgage, auto loan, or personal credit PDF. TermLens calculates your true fee-adjusted
            effective APR, flags costly fine print with verified quotes, and lets you simulate payoff savings
            in real time.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
            <Link
              href="/auth?mode=register"
              className="inline-flex items-center gap-2 rounded-xl bg-teal-700 px-5 py-3 text-sm font-semibold text-white shadow-sm hover:bg-teal-800"
            >
              Launch Workspace
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/auth"
              className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-5 py-3 text-sm font-semibold text-slate-700 hover:bg-slate-50"
            >
              Sign in
            </Link>
          </div>
        </div>

        <div className="mt-16 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map(({ icon: Icon, title, desc }) => (
            <div
              key={title}
              className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition hover:border-teal-200"
            >
              <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-xl bg-teal-50 text-teal-700">
                <Icon className="h-5 w-5" />
              </div>
              <h2 className="text-base font-semibold text-slate-900">{title}</h2>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">{desc}</p>
            </div>
          ))}
        </div>

        <div className="mt-14 rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
          <div className="grid gap-6 md:grid-cols-3">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-teal-700">Sample Insight</p>
              <p className="mt-2 text-2xl font-bold tabular-nums text-slate-900">8.90% → 11.26%</p>
              <p className="mt-1 text-sm text-slate-600">
                How upfront origination + doc fees plus a balloon payment shift a stated APR into its true IRR cost.
              </p>
            </div>
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-teal-700">Human-in-the-Loop</p>
              <p className="mt-2 text-2xl font-bold text-slate-900">Full Audit Trail</p>
              <p className="mt-1 text-sm text-slate-600">
                Override any extracted term with a reason; TermLens immediately recomputes every metric and logs the edit.
              </p>
            </div>
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-teal-700">Pluggable AI</p>
              <p className="mt-2 text-2xl font-bold text-slate-900">Gemini / OpenAI / Local</p>
              <p className="mt-1 text-sm text-slate-600">
                Works out of the box with a deterministic offline fallback, or plug in Gemini, OpenAI, or Ollama.
              </p>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
