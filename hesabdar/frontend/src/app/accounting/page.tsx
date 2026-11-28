"use client";

import { useEffect, useState } from "react";
import { Download, FileCheck2 } from "lucide-react";
import { apiDownloadCsv, apiFetch, formatIRR } from "@/lib/api";

interface EntryItem {
  id: string;
  entry_number: string | null;
  entry_type: string;
  debit_account: string;
  credit_account: string;
  amount: number;
  description: string | null;
  is_posted: boolean;
  posted_to_erp: boolean;
  erp_system: string | null;
  erp_reference: string | null;
}

export default function AccountingPage() {
  const [entries, setEntries] = useState<EntryItem[]>([]);
  const [erp, setErp] = useState("sepidar");
  const [error, setError] = useState<string | null>(null);

  async function loadEntries() {
    setError(null);
    try {
      const res = await apiFetch<EntryItem[]>("/api/v1/accounting/entries");
      setEntries(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در دریافت اسناد حسابداری");
    }
  }

  useEffect(() => {
    loadEntries();
  }, []);

  async function postToErp(id: string) {
    setError(null);
    try {
      await apiFetch(`/api/v1/accounting/entries/${id}/post?erp_system=${erp}`, { method: "POST" });
      await loadEntries();
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در ارسال سند به ERP");
    }
  }

  async function downloadExcelCsv() {
    setError(null);
    try {
      await apiDownloadCsv("/api/v1/accounting/export/excel", "accounting_entries.csv");
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در دانلود خروجی اکسل");
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">اسناد حسابداری و همگام‌سازی ERP</h2>
          <p className="mt-1 text-sm text-slate-500">
            تأیید و ارسال اسناد به نرم‌افزارهای سپیدار، هلو یا دریافت خروجی اکسل
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={erp}
            onChange={(e) => setErp(e.target.value)}
            className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
          >
            <option value="sepidar">سپیدار (Sepidar)</option>
            <option value="holoo">هلو (Holoo)</option>
          </select>
          <button
            onClick={downloadExcelCsv}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-4 w-4" />
            خروجی CSV اکسل
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</div>
      )}

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
        <table className="w-full text-right text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-600">
            <tr>
              <th className="px-4 py-3">شماره سند</th>
              <th className="px-4 py-3">بدهکار</th>
              <th className="px-4 py-3">بستانکار</th>
              <th className="px-4 py-3">مبلغ</th>
              <th className="px-4 py-3">وضعیت ERP</th>
              <th className="px-4 py-3">عملیات</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {entries.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                  هنوز سند حسابداری ایجاد نشده است.
                </td>
              </tr>
            ) : (
              entries.map((en) => (
                <tr key={en.id}>
                  <td className="px-4 py-3 font-bold">{en.entry_number}</td>
                  <td className="px-4 py-3 text-xs">{en.debit_account}</td>
                  <td className="px-4 py-3 text-xs">{en.credit_account}</td>
                  <td className="px-4 py-3 font-semibold">{formatIRR(en.amount)}</td>
                  <td className="px-4 py-3 text-xs">
                    {en.posted_to_erp ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-emerald-800">
                        <FileCheck2 className="h-3.5 w-3.5" />
                        {en.erp_reference}
                      </span>
                    ) : (
                      <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-amber-800">پیش‌نویس</span>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    {!en.posted_to_erp && (
                      <button
                        onClick={() => postToErp(en.id)}
                        className="rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-teal-800"
                      >
                        ثبت و ارسال به {erp === "sepidar" ? "سپیدار" : "هلو"}
                      </button>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
