"use client";

import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { DashboardData, EXCEPTION_TYPE_LABELS, PnLData, apiDownloadCsv, apiFetch, formatIRR } from "@/lib/api";

interface InvoiceRow {
  id: string;
  invoice_number: string;
  invoice_type: string;
  total_amount: number;
  remaining_amount: number;
  status: string;
  issue_date: string;
}

export default function ReportsPage() {
  const [dash, setDash] = useState<DashboardData | null>(null);
  const [pnl, setPnl] = useState<PnLData | null>(null);
  const [invoices, setInvoices] = useState<InvoiceRow[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiFetch<DashboardData>("/api/v1/dashboard"),
      apiFetch<PnLData>("/api/v1/dashboard/pnl"),
      apiFetch<{ items: InvoiceRow[] }>("/api/v1/invoices"),
    ])
      .then(([d, p, i]) => {
        setDash(d);
        setPnl(p);
        setInvoices(i.items);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "خطا در دریافت گزارش‌ها"));
  }, []);

  const unsettled = invoices.filter((i) => i.status !== "paid" && i.status !== "cancelled");

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">گزارش‌های مالی و مدیریتی</h2>
          <p className="mt-1 text-sm text-slate-500">
            گزارش دریافت و پرداخت، فاکتورهای تسویه‌نشده، مغایرت‌ها و خروجی استاندارد اکسل
          </p>
        </div>
        <button
          onClick={() => apiDownloadCsv("/api/v1/accounting/export/excel", "finops_report.csv")}
          className="inline-flex items-center gap-2 rounded-xl bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800"
        >
          <Download className="h-4 w-4" />
          خروجی CSV اسناد
        </button>
      </div>

      {error && <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</div>}

      {dash && pnl && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
          <div className="rounded-2xl border border-slate-200 bg-white p-4">
            <p className="text-xs text-slate-500">جمع دریافت‌ها</p>
            <p className="mt-2 text-lg font-bold text-emerald-700">{formatIRR(dash.summary.total_inflow)}</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4">
            <p className="text-xs text-slate-500">جمع پرداخت‌ها</p>
            <p className="mt-2 text-lg font-bold text-rose-700">{formatIRR(dash.summary.total_outflow)}</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4">
            <p className="text-xs text-slate-500">تراکنش‌های بدون تطبیق</p>
            <p className="mt-2 text-lg font-bold text-slate-900">{dash.summary.unmatched_transactions}</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4">
            <p className="text-xs text-slate-500">سود/زیان خالص</p>
            <p className="mt-2 text-lg font-bold text-teal-800">{formatIRR(pnl.net_profit)}</p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <h3 className="text-sm font-bold text-slate-900">فاکتورهای تسویه‌نشده ({unsettled.length})</h3>
          <div className="mt-3 space-y-2 text-xs">
            {unsettled.map((inv) => (
              <div key={inv.id} className="flex justify-between rounded-lg bg-slate-50 px-3 py-2">
                <span>فاکتور #{inv.invoice_number} ({inv.invoice_type === "sales" ? "فروش" : "خرید"})</span>
                <span className="font-bold text-amber-800">مانده: {formatIRR(inv.remaining_amount)}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <h3 className="text-sm font-bold text-slate-900">خلاصه مغایرت‌های باز</h3>
          <div className="mt-3 space-y-2 text-xs">
            {(dash?.recent_exceptions || []).map((ex) => (
              <div key={ex.id} className="rounded-lg bg-rose-50/50 p-2.5">
                <p className="font-bold text-rose-800">{EXCEPTION_TYPE_LABELS[ex.exception_type] || ex.exception_type}</p>
                <p className="text-slate-600">{ex.description}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
