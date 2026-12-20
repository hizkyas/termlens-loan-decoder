"use client";

import { FormEvent, useState } from "react";
import { CheckCircle2, Loader2, MessageSquareText, Send } from "lucide-react";
import { api } from "@/lib/api";
import type { ChatMessage } from "@/lib/types";

const SUGGESTED = [
  "What is the true effective APR and why does it differ from stated APR?",
  "Is there a prepayment penalty if I pay off early?",
  "What are the late fees and grace period?",
  "Does this agreement have a balloon payment or arbitration clause?",
];

export function AgreementQA({
  agreementId,
  initialMessages,
  onJumpToPage,
}: {
  agreementId: string;
  initialMessages: ChatMessage[];
  onJumpToPage: (page: number) => void;
}) {
  const [messages, setMessages] = useState<ChatMessage[]>(initialMessages);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function ask(q: string) {
    const trimmed = q.trim();
    if (!trimmed || loading) return;
    setLoading(true);
    setError("");
    setQuestion("");
    try {
      const res = await api.ask(agreementId, trimmed);
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not answer question.");
    } finally {
      setLoading(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    ask(question);
  }

  return (
    <div className="flex flex-col rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div className="border-b border-slate-200 px-6 py-4">
        <div className="flex items-center gap-2">
          <MessageSquareText className="h-4 w-4 text-teal-700" />
          <h3 className="text-sm font-semibold text-slate-900">Ask the Agreement (Cited RAG)</h3>
        </div>
        <p className="mt-0.5 text-xs text-slate-500">
          Answers are strictly grounded in parsed document chunks and deterministic financial calculations.
        </p>
      </div>

      <div className="max-h-[460px] space-y-4 overflow-y-auto px-6 py-5">
        {messages.length === 0 && (
          <div className="space-y-2">
            <p className="text-xs font-medium text-slate-500">Try asking:</p>
            <div className="flex flex-wrap gap-2">
              {SUGGESTED.map((s) => (
                <button
                  key={s}
                  onClick={() => ask(s)}
                  className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-left text-xs text-slate-700 hover:border-teal-300 hover:bg-teal-50 hover:text-teal-800"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m) => (
          <div
            key={m.id}
            className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}
          >
            <div
              className={`max-w-3xl rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                m.role === "user"
                  ? "bg-teal-700 text-white"
                  : "border border-slate-200 bg-slate-50 text-slate-800"
              }`}
            >
              <p className="whitespace-pre-wrap">{m.content}</p>
              {m.role === "assistant" && m.citations_json && m.citations_json.length > 0 && (
                <div className="mt-3 space-y-1.5 border-t border-slate-200 pt-2.5">
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    Sources ({m.provider_used})
                  </p>
                  {m.citations_json.map((c, idx) => (
                    <button
                      key={`${c.chunk_index}-${idx}`}
                      onClick={() => onJumpToPage(c.page_number)}
                      className="block w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-left text-xs hover:border-teal-300"
                    >
                      <span className="inline-flex items-center gap-1.5 font-semibold text-teal-800">
                        Page {c.page_number} · {c.heading}
                        {c.verified && (
                          <CheckCircle2 className="h-3 w-3 text-emerald-600" />
                        )}
                      </span>
                      <span className="mt-0.5 block text-[11px] italic text-slate-600">
                        &ldquo;{c.quote}&rdquo;
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        ))}
        {loading && (
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <Loader2 className="h-4 w-4 animate-spin text-teal-700" />
            Searching clauses & verifying quotes...
          </div>
        )}
      </div>

      {error && (
        <div className="mx-6 mb-3 rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">{error}</div>
      )}

      <form onSubmit={onSubmit} className="flex gap-2 border-t border-slate-200 p-4">
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about fees, penalties, resets, or total cost..."
          className="flex-1 rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-100"
        />
        <button
          type="submit"
          disabled={loading || question.trim().length < 3}
          className="inline-flex items-center gap-1.5 rounded-xl bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
        >
          <Send className="h-4 w-4" />
          Ask
        </button>
      </form>
    </div>
  );
}
