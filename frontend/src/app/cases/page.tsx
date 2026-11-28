"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Sparkles } from "lucide-react";
import { CASE_STATUS_META, apiFetch, formatIRR } from "@/lib/api";

interface CaseItem {
  id: string;
  case_number: number;
  origin_type: string;
  status: string;
  direction: string | null;
  confidence_score: number | null;
  amount: number | null;
  description: string | null;
  expense_category: string | null;
  created_at: string;
}

export default function CasesPage() {
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [matching, setMatching] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadCases() {
    setLoading(true);
    setError(null);
    try {
      const q = statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : "";
      const res = await apiFetch<{ total: number; items: CaseItem[] }>(`/api/v1/cases${q}`);
      setCases(res.items);
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در بارگذاری پرونده‌ها");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadCases();
  }, [statusFilter]);

  async function runBatchMatch() {
    setMatching(true);
    setError(null);
    try {
      await apiFetch("/api/v1/matching/batch", { method: "POST" });
      await loadCases();
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در تطبیق هوشمند");
    } finally {
      setMatching(false);
    }
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">پرونده‌های مالی (Financial Cases)</h2>
          <p className="mt-1 text-sm text-slate-500">
            هر رویداد مالی از لحظه دریافت تا تطبیق شواهد، صدور سند و تسویه در یک پرونده مستقل ردیابی می‌شود
          </p>
        </div>
        <button
          onClick={runBatchMatch}
          disabled={matching}
          className="inline-flex items-center gap-2 rounded-xl bg-teal-700 px-4 py-2.5 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-50"
        >
          <Sparkles className="h-4 w-4" />
          {matching ? "در حال تطبیق هوشمند..." : "اجرای تطبیق هوشمند گروهی"}
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</div>
      )}

      <div className="flex flex-wrap gap-2">
        {["", "new", "pending_approval", "needs_review", "mismatch", "confirmed", "partially_settled", "fully_settled"].map(
          (st) => (
            <button
              key={st || "all"}
              onClick={() => setStatusFilter(st)}
              className={`rounded-full px-3.5 py-1.5 text-xs font-medium ${
                statusFilter === st
                  ? "bg-slate-900 text-white"
                  : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              {st ? CASE_STATUS_META[st]?.label || st : "همه پرونده‌ها"}
            </button>
          )
        )}
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
        <table className="w-full text-right text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-600">
            <tr>
              <th className="px-4 py-3">شماره</th>
              <th className="px-4 py-3">منشأ / جهت</th>
              <th className="px-4 py-3">شرح</th>
              <th className="px-4 py-3">مبلغ</th>
              <th className="px-4 py-3">اطمینان AI</th>
              <th className="px-4 py-3">وضعیت</th>
              <th className="px-4 py-3">جزئیات</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading ? (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                  در حال بارگذاری...
                </td>
              </tr>
            ) : cases.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                  پرونده‌ای با این فیلتر یافت نشد.
                </td>
              </tr>
            ) : (
              cases.map((c) => {
                const meta = CASE_STATUS_META[c.status] || { label: c.status, color: "bg-slate-100 text-slate-700" };
                return (
                  <tr key={c.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 font-bold">#{c.case_number}</td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {c.origin_type === "employee_expense" ? "هزینه کارمند" : "تراکنش بانکی"} ·{" "}
                      {c.direction === "inbound" ? "ورودی" : "خروجی"}
                    </td>
                    <td className="max-w-xs truncate px-4 py-3 text-slate-700">{c.description || "—"}</td>
                    <td className="px-4 py-3 font-semibold">{formatIRR(c.amount)}</td>
                    <td className="px-4 py-3">
                      {c.confidence_score !== null ? (
                        <span className="font-bold text-teal-700">{c.confidence_score}%</span>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${meta.color}`}>
                        {meta.label}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <Link href={`/cases/${c.id}`} className="font-medium text-teal-700 hover:underline">
                        مشاهده گراف و شواهد
                      </Link>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
