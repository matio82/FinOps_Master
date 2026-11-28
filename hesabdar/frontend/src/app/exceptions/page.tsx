"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, CheckCircle2, SearchCheck } from "lucide-react";
import { EXCEPTION_TYPE_LABELS, apiFetch } from "@/lib/api";

interface ExceptionItem {
  id: string;
  financial_case_id: string | null;
  exception_type: string;
  severity: string;
  description: string | null;
  status: string;
  resolution_note: string | null;
  created_at: string;
}

export default function ExceptionsPage() {
  const [items, setItems] = useState<ExceptionItem[]>([]);
  const [statusFilter, setStatusFilter] = useState("open");
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  async function loadExceptions() {
    setError(null);
    try {
      const q = statusFilter ? `?status=${statusFilter}` : "";
      const res = await apiFetch<{ items: ExceptionItem[] }>(`/api/v1/exceptions${q}`);
      setItems(res.items);
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در دریافت مغایرت‌ها");
    }
  }

  useEffect(() => {
    loadExceptions();
  }, [statusFilter]);

  async function resolve(id: string) {
    setError(null);
    try {
      await apiFetch(`/api/v1/exceptions/${id}/resolve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ resolution_note: notes[id] || "بررسی و تأیید توسط حسابدار" }),
      });
      await loadExceptions();
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در ثبت بررسی مغایرت");
    }
  }

  async function scanMissing() {
    setError(null);
    try {
      await apiFetch("/api/v1/exceptions/scan-missing-payments", { method: "POST" });
      await loadExceptions();
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در اسکن رسیدها");
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">مدیریت استثناها و مغایرت‌ها</h2>
          <p className="mt-1 text-sm text-slate-500">
            موارد عادی خودکار پردازش می‌شوند و موارد مشکوک برای تصمیم حسابدار اینجا صف می‌شوند
          </p>
        </div>
        <button
          onClick={scanMissing}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <SearchCheck className="h-4 w-4 text-teal-700" />
          اسکن رسیدهای بدون پرداخت بانکی
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</div>
      )}

      <div className="flex gap-2">
        {[
          { k: "open", label: "باز" },
          { k: "resolved", label: "حل‌شده" },
          { k: "", label: "همه" },
        ].map((t) => (
          <button
            key={t.k || "all"}
            onClick={() => setStatusFilter(t.k)}
            className={`rounded-full px-4 py-1.5 text-xs font-medium ${
              statusFilter === t.k ? "bg-slate-900 text-white" : "border border-slate-200 bg-white text-slate-700"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="space-y-3">
        {items.length === 0 ? (
          <div className="flex flex-col items-center rounded-2xl border border-slate-200 bg-white py-12 text-sm text-emerald-700">
            <CheckCircle2 className="mb-2 h-8 w-8" />
            موردی در این بخش وجود ندارد.
          </div>
        ) : (
          items.map((ex) => (
            <div key={ex.id} className="rounded-2xl border border-slate-200 bg-white p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 text-rose-600" />
                  <span className="font-bold text-slate-900">
                    {EXCEPTION_TYPE_LABELS[ex.exception_type] || ex.exception_type}
                  </span>
                  <span className="rounded-full bg-rose-50 px-2.5 py-0.5 text-xs font-medium text-rose-700">
                    {ex.severity}
                  </span>
                </div>
                {ex.financial_case_id && (
                  <Link href={`/cases/${ex.financial_case_id}`} className="text-xs font-medium text-teal-700 hover:underline">
                    مشاهده پرونده مرتبط
                  </Link>
                )}
              </div>
              <p className="mt-2 text-sm text-slate-700">{ex.description}</p>
              {ex.status === "open" ? (
                <div className="mt-4 flex flex-wrap gap-2">
                  <input
                    value={notes[ex.id] || ""}
                    onChange={(e) => setNotes({ ...notes, [ex.id]: e.target.value })}
                    placeholder="یادداشت رفع مغایرت..."
                    className="flex-1 rounded-xl border border-slate-200 px-3 py-2 text-xs outline-none focus:border-teal-600"
                  />
                  <button
                    onClick={() => resolve(ex.id)}
                    className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-700"
                  >
                    ثبت بررسی و رفع استثنا
                  </button>
                </div>
              ) : (
                ex.resolution_note && (
                  <p className="mt-2 text-xs text-emerald-700">توضیح رفع مغایرت: {ex.resolution_note}</p>
                )
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
