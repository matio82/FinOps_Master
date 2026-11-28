"use client";

import { useEffect, useState } from "react";
import { Eye, PlugZap, RefreshCw } from "lucide-react";
import { apiFetch, formatIRR } from "@/lib/api";

interface SyncJobItem {
  id: string;
  accounting_entry_id: string;
  erp_system: string;
  idempotency_key: string;
  status: string;
  external_reference: string | null;
  error_message: string | null;
  retry_count: number;
  created_at: string;
}

interface EntryItem {
  id: string;
  entry_number: string | null;
  debit_account: string;
  credit_account: string;
  amount: number;
  posted_to_erp: boolean;
}

export default function IntegrationsPage() {
  const [jobs, setJobs] = useState<SyncJobItem[]>([]);
  const [entries, setEntries] = useState<EntryItem[]>([]);
  const [erp, setErp] = useState("sepidar");
  const [preview, setPreview] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function loadAll() {
    setError(null);
    try {
      const [j, e] = await Promise.all([
        apiFetch<SyncJobItem[]>("/api/v1/accounting/sync-jobs"),
        apiFetch<EntryItem[]>("/api/v1/accounting/entries"),
      ]);
      setJobs(j);
      setEntries(e);
    } catch (err) {
      setError(err instanceof Error ? err.message : "خطا در دریافت وضعیت اتصال‌ها");
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function showPreview(entryId: string) {
    setError(null);
    try {
      const res = await apiFetch<Record<string, unknown>>(
        `/api/v1/accounting/entries/${entryId}/preview?erp_system=${erp}`
      );
      setPreview(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "خطا در پیش‌نمایش سند");
    }
  }

  async function runSync(entryId: string) {
    setError(null);
    try {
      await apiFetch(`/api/v1/accounting/entries/${entryId}/post?erp_system=${erp}`, { method: "POST" });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "خطا در اجرای همگام‌سازی");
    }
  }

  async function retryJob(jobId: string) {
    setError(null);
    try {
      await apiFetch(`/api/v1/accounting/sync-jobs/${jobId}/retry`, { method: "POST" });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "خطا در تلاش مجدد");
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">اتصال‌ها و همگام‌سازی ERP</h2>
          <p className="mt-1 text-sm text-slate-500">
            پیش‌نمایش اسناد پیش از ارسال و اجرای Idempotent Sync برای سپیدار، هلو و خروجی اکسل
          </p>
        </div>
        <select value={erp} onChange={(e) => setErp(e.target.value)} className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm">
          <option value="sepidar">آداپتور سپیدار (Sepidar)</option>
          <option value="holoo">آداپتور هلو (Holoo)</option>
        </select>
      </div>

      {error && <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</div>}

      <div className="rounded-2xl border border-slate-200 bg-white p-5">
        <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
          <PlugZap className="h-4 w-4 text-teal-700" />
          اسناد آماده پیش‌نمایش و ارسال
        </h3>
        <div className="mt-3 space-y-2">
          {entries.map((en) => (
            <div key={en.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-100 bg-slate-50 p-3 text-xs">
              <div>
                <span className="font-bold text-slate-900">{en.entry_number}</span> · {formatIRR(en.amount)}
                <p className="text-slate-500">{en.debit_account} / {en.credit_account}</p>
              </div>
              <div className="flex gap-2">
                <button onClick={() => showPreview(en.id)} className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-slate-700">
                  <Eye className="h-3.5 w-3.5" /> پیش‌نمایش
                </button>
                <button onClick={() => runSync(en.id)} className="rounded-lg bg-teal-700 px-3 py-1.5 font-medium text-white">
                  ارسال Idempotent
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>

      {preview && (
        <div className="rounded-2xl border border-teal-200 bg-teal-50/40 p-5">
          <h3 className="text-sm font-bold text-teal-900">پیش‌نمایش خروجی استاندارد ERP</h3>
          <pre className="mt-2 overflow-x-auto rounded-xl bg-white p-3 text-xs text-slate-800" dir="ltr">
            {JSON.stringify(preview, null, 2)}
          </pre>
        </div>
      )}

      <div className="rounded-2xl border border-slate-200 bg-white p-5">
        <h3 className="text-sm font-bold text-slate-900">تاریخچه SyncJobها</h3>
        <div className="mt-3 space-y-2 text-xs">
          {jobs.length === 0 ? (
            <p className="text-slate-400">هنوز SyncJob ثبت نشده است.</p>
          ) : (
            jobs.map((j) => (
              <div key={j.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-100 p-3">
                <div>
                  <span className="font-bold">{j.erp_system.toUpperCase()}</span> · کلید یکتا:{" "}
                  <span className="font-mono text-[11px]">{j.idempotency_key}</span>
                  {j.external_reference && <span className="mr-2 text-emerald-700">({j.external_reference})</span>}
                </div>
                <div className="flex items-center gap-2">
                  <span className={`rounded-full px-2 py-0.5 ${j.status === "succeeded" ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"}`}>
                    {j.status}
                  </span>
                  <button onClick={() => retryJob(j.id)} className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1">
                    <RefreshCw className="h-3 w-3" /> Retry امن
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
