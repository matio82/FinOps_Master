"use client";

import { useEffect, useState } from "react";
import { ArrowDownLeft, ArrowUpRight, FileUp, PlusCircle } from "lucide-react";
import { apiFetch, formatIRR } from "@/lib/api";

interface TxItem {
  id: string;
  bank_account_id: string;
  amount: number;
  transaction_type: string;
  description: string | null;
  reference_number: string | null;
  counterparty_name: string | null;
  counterparty_account: string | null;
  transaction_date: string;
  channel: string | null;
}

interface BankAcc {
  id: string;
  bank_name: string;
  account_number: string;
}

export default function TransactionsPage() {
  const [items, setItems] = useState<TxItem[]>([]);
  const [banks, setBanks] = useState<BankAcc[]>([]);
  const [typeFilter, setTypeFilter] = useState("");
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [okMsg, setOkMsg] = useState<string | null>(null);

  // Manual entry
  const [bankId, setBankId] = useState("");
  const [txType, setTxType] = useState("credit");
  const [amount, setAmount] = useState("");
  const [txDate, setTxDate] = useState("2026-11-28");
  const [refNum, setRefNum] = useState("");
  const [cpName, setCpName] = useState("");
  const [desc, setDesc] = useState("");

  // CSV Mapper
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [colDate, setColDate] = useState("تاریخ");
  const [colCredit, setColCredit] = useState("بستانکار");
  const [colDebit, setColDebit] = useState("بدهکار");
  const [colRef, setColRef] = useState("شماره پیگیری");
  const [colDesc, setColDesc] = useState("شرح");

  async function loadData() {
    setError(null);
    try {
      const q = typeFilter ? `?transaction_type=${typeFilter}` : "";
      const [txRes, baRes] = await Promise.all([
        apiFetch<{ items: TxItem[] }>(`/api/v1/transactions${q}`),
        apiFetch<BankAcc[]>("/api/v1/org/bank-accounts"),
      ]);
      setItems(txRes.items);
      setBanks(baRes);
      if (baRes[0] && !bankId) setBankId(baRes[0].id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در دریافت تراکنش‌ها");
    }
  }

  useEffect(() => {
    loadData();
  }, [typeFilter]);

  async function addTransaction(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setOkMsg(null);
    try {
      await apiFetch("/api/v1/transactions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          bank_account_id: bankId,
          amount: Number(amount),
          transaction_type: txType,
          transaction_date: txDate,
          reference_number: refNum || null,
          counterparty_name: cpName || null,
          description: desc || null,
          channel: "manual",
          auto_match: true,
        }),
      });
      setAmount("");
      setRefNum("");
      setCpName("");
      setDesc("");
      setOkMsg("تراکنش ثبت شد و موتور تطبیق پرونده آن را بررسی کرد.");
      await loadData();
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در ثبت تراکنش");
    }
  }

  async function importCsv(e: React.FormEvent) {
    e.preventDefault();
    if (!csvFile || !bankId) return;
    setError(null);
    setOkMsg(null);
    try {
      const fd = new FormData();
      fd.append("bank_account_id", bankId);
      fd.append("auto_match", "true");
      fd.append(
        "column_mapping",
        JSON.stringify({
          date: colDate,
          credit: colCredit,
          debit: colDebit,
          reference: colRef,
          description: colDesc,
        })
      );
      fd.append("file", csvFile);
      const res = await apiFetch<{ imported_count: number }>("/api/v1/transactions/import-csv", {
        method: "POST",
        body: fd,
      });
      setCsvFile(null);
      setOkMsg(`${res.imported_count} تراکنش از فایل CSV ایمپورت و پردازش شد.`);
      await loadData();
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در ایمپورت CSV");
    }
  }

  const filtered = items.filter((t) => {
    if (!search.trim()) return true;
    const s = search.trim().toLowerCase();
    return (
      (t.description || "").toLowerCase().includes(s) ||
      (t.counterparty_name || "").toLowerCase().includes(s) ||
      (t.reference_number || "").toLowerCase().includes(s)
    );
  });

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-900">تراکنش‌های بانکی (Transactions)</h2>
        <p className="mt-1 text-sm text-slate-500">
          مشاهده گردش حساب‌ها با ماسک اطلاعات حساس، ثبت دستی و Import فایل CSV با نگاشت ستون‌ها
        </p>
      </div>

      {error && <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</div>}
      {okMsg && <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">{okMsg}</div>}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <form onSubmit={addTransaction} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center gap-2 font-bold text-slate-900">
            <PlusCircle className="h-4 w-4 text-teal-700" />
            ثبت تراکنش بانکی جدید
          </div>
          <div className="grid grid-cols-2 gap-2">
            <select value={bankId} onChange={(e) => setBankId(e.target.value)} className="rounded-xl border border-slate-200 px-3 py-2 text-sm">
              {banks.map((b) => (
                <option key={b.id} value={b.id}>{b.bank_name} - {b.account_number}</option>
              ))}
            </select>
            <select value={txType} onChange={(e) => setTxType(e.target.value)} className="rounded-xl border border-slate-200 px-3 py-2 text-sm">
              <option value="credit">واریز (Credit)</option>
              <option value="debit">برداشت (Debit)</option>
            </select>
          </div>
          <div className="grid grid-cols-3 gap-2">
            <input type="number" required value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="مبلغ (ریال)" className="rounded-xl border border-slate-200 px-3 py-2 text-sm" />
            <input type="date" required value={txDate} onChange={(e) => setTxDate(e.target.value)} className="rounded-xl border border-slate-200 px-3 py-2 text-sm" />
            <input value={refNum} onChange={(e) => setRefNum(e.target.value)} placeholder="شماره پیگیری" className="rounded-xl border border-slate-200 px-3 py-2 text-sm" />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <input value={cpName} onChange={(e) => setCpName(e.target.value)} placeholder="نام طرف حساب" className="rounded-xl border border-slate-200 px-3 py-2 text-sm" />
            <input value={desc} onChange={(e) => setDesc(e.target.value)} placeholder="شرح تراکنش" className="rounded-xl border border-slate-200 px-3 py-2 text-sm" />
          </div>
          <button type="submit" disabled={!bankId} className="w-full rounded-xl bg-teal-700 py-2 text-sm font-medium text-white disabled:opacity-50">
            ثبت و اجرای تطبیق هوشمند
          </button>
        </form>

        <form onSubmit={importCsv} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center gap-2 font-bold text-slate-900">
            <FileUp className="h-4 w-4 text-teal-700" />
            ایمپورت CSV با نگاشت ستون‌ها (Column Mapping)
          </div>
          <div className="grid grid-cols-5 gap-2 text-xs">
            <input value={colDate} onChange={(e) => setColDate(e.target.value)} placeholder="ستون تاریخ" className="rounded-lg border border-slate-200 px-2 py-1.5" />
            <input value={colCredit} onChange={(e) => setColCredit(e.target.value)} placeholder="ستون واریز" className="rounded-lg border border-slate-200 px-2 py-1.5" />
            <input value={colDebit} onChange={(e) => setColDebit(e.target.value)} placeholder="ستون برداشت" className="rounded-lg border border-slate-200 px-2 py-1.5" />
            <input value={colRef} onChange={(e) => setColRef(e.target.value)} placeholder="ستون پیگیری" className="rounded-lg border border-slate-200 px-2 py-1.5" />
            <input value={colDesc} onChange={(e) => setColDesc(e.target.value)} placeholder="ستون شرح" className="rounded-lg border border-slate-200 px-2 py-1.5" />
          </div>
          <input type="file" accept=".csv" onChange={(e) => setCsvFile(e.target.files?.[0] || null)} className="block w-full text-xs text-slate-600" />
          <button type="submit" disabled={!bankId || !csvFile} className="w-full rounded-xl bg-slate-900 py-2 text-sm font-medium text-white disabled:opacity-50">
            ایمپورت و تطبیق خودکار تراکنش‌ها
          </button>
        </form>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-2">
          {[{ k: "", l: "همه" }, { k: "credit", l: "واریزی‌ها" }, { k: "debit", l: "برداشتی‌ها" }].map((f) => (
            <button
              key={f.k || "all"}
              onClick={() => setTypeFilter(f.k)}
              className={`rounded-full px-4 py-1.5 text-xs font-medium ${typeFilter === f.k ? "bg-slate-900 text-white" : "border border-slate-200 bg-white text-slate-700"}`}
            >
              {f.l}
            </button>
          ))}
        </div>
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="جست‌وجو بر اساس شرح، طرف حساب یا پیگیری..."
          className="w-full max-w-xs rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs"
        />
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
        <table className="w-full text-right text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-600">
            <tr>
              <th className="px-4 py-3">تاریخ</th>
              <th className="px-4 py-3">نوع</th>
              <th className="px-4 py-3">مبلغ</th>
              <th className="px-4 py-3">طرف حساب / حساب ماسک‌شده</th>
              <th className="px-4 py-3">پیگیری</th>
              <th className="px-4 py-3">شرح</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {filtered.map((t) => (
              <tr key={t.id} className="hover:bg-slate-50/70">
                <td className="px-4 py-3 text-xs">{t.transaction_date}</td>
                <td className="px-4 py-3">
                  {t.transaction_type === "credit" ? (
                    <span className="inline-flex items-center gap-1 text-xs font-bold text-emerald-700">
                      <ArrowDownLeft className="h-3.5 w-3.5" /> واریز
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-xs font-bold text-rose-700">
                      <ArrowUpRight className="h-3.5 w-3.5" /> برداشت
                    </span>
                  )}
                </td>
                <td className="px-4 py-3 font-bold">{formatIRR(t.amount)}</td>
                <td className="px-4 py-3 text-xs">
                  {t.counterparty_name || "—"}
                  {t.counterparty_account && <span className="block text-[11px] text-slate-400">{t.counterparty_account}</span>}
                </td>
                <td className="px-4 py-3 text-xs font-mono">{t.reference_number || "—"}</td>
                <td className="px-4 py-3 text-xs text-slate-600">{t.description || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
