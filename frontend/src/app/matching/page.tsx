"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, Sparkles, XCircle } from "lucide-react";
import { CASE_STATUS_META, apiFetch, formatIRR } from "@/lib/api";

interface ReviewCase {
  id: string;
  case_number: number;
  status: string;
  direction: string | null;
  amount: number | null;
  confidence_score: number | null;
  ai_interpretation: string | null;
  description: string | null;
}

export default function MatchingReviewPage() {
  const [cases, setCases] = useState<ReviewCase[]>([]);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  async function loadReviewQueue() {
    setError(null);
    try {
      const [r1, r2, r3] = await Promise.all([
        apiFetch<{ items: ReviewCase[] }>("/api/v1/cases?status=needs_review"),
        apiFetch<{ items: ReviewCase[] }>("/api/v1/cases?status=pending_approval"),
        apiFetch<{ items: ReviewCase[] }>("/api/v1/cases?status=mismatch"),
      ]);
      setCases([...r1.items, ...r2.items, ...r3.items]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در بارگذاری صف بررسی تطبیق");
    }
  }

  useEffect(() => {
    loadReviewQueue();
  }, []);

  async function decide(caseId: string, target: "confirmed" | "rejected") {
    setError(null);
    try {
      await apiFetch(`/api/v1/cases/${caseId}/transition`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          target_status: target,
          notes: notes[caseId] || (target === "confirmed" ? "تأیید تطبیق توسط کاربر" : "رد تطبیق توسط کاربر"),
          create_accounting_entry: target === "confirmed",
        }),
      });
      await loadReviewQueue();
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در ثبت تصمیم");
    }
  }

  async function rerunMatch(caseId: string) {
    setError(null);
    try {
      await apiFetch("/api/v1/matching/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ case_id: caseId }),
      });
      await loadReviewQueue();
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در تطبیق مجدد");
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-900">صف بررسی و تأیید تطبیق (Matching Review)</h2>
        <p className="mt-1 text-sm text-slate-500">
          پیشنهادهای تطبیق نیازمند تصمیم انسانی همراه با امتیاز اطمینان، دلایل سیستم و ثبت دلیل کاربر
        </p>
      </div>

      {error && <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</div>}

      {cases.length === 0 ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center text-sm text-emerald-700">
          همه موارد بررسی شده‌اند؛ صف بررسی خالی است.
        </div>
      ) : (
        <div className="space-y-4">
          {cases.map((c) => {
            const meta = CASE_STATUS_META[c.status] || { label: c.status, color: "bg-slate-100 text-slate-700" };
            return (
              <div key={c.id} className="rounded-2xl border border-slate-200 bg-white p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Link href={`/cases/${c.id}`} className="text-base font-bold text-teal-800 hover:underline">
                      پرونده #{c.case_number}
                    </Link>
                    <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${meta.color}`}>{meta.label}</span>
                    <span className="text-xs font-bold text-slate-700">
                      اطمینان: {c.confidence_score !== null ? `${c.confidence_score}%` : "—"}
                    </span>
                  </div>
                  <span className="text-sm font-bold text-slate-900">{formatIRR(c.amount)}</span>
                </div>

                {c.ai_interpretation && (
                  <pre className="whitespace-pre-wrap rounded-xl bg-slate-50 p-3 text-xs leading-6 text-slate-700">
                    {c.ai_interpretation}
                  </pre>
                )}

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <input
                    value={notes[c.id] || ""}
                    onChange={(e) => setNotes({ ...notes, [c.id]: e.target.value })}
                    placeholder="دلیل تصمیم شما برای ثبت در Audit Trail..."
                    className="flex-1 rounded-xl border border-slate-200 px-3 py-2 text-xs"
                  />
                  <button
                    onClick={() => rerunMatch(c.id)}
                    className="inline-flex items-center gap-1 rounded-xl border border-teal-200 bg-teal-50 px-3 py-2 text-xs font-medium text-teal-800"
                  >
                    <Sparkles className="h-3.5 w-3.5" /> تحلیل مجدد
                  </button>
                  <button
                    onClick={() => decide(c.id, "confirmed")}
                    className="inline-flex items-center gap-1 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-medium text-white"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" /> تأیید
                  </button>
                  <button
                    onClick={() => decide(c.id, "rejected")}
                    className="inline-flex items-center gap-1 rounded-xl bg-rose-600 px-4 py-2 text-xs font-medium text-white"
                  >
                    <XCircle className="h-3.5 w-3.5" /> رد
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
