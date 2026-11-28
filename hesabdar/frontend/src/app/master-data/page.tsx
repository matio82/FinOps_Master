"use client";

import { useEffect, useState } from "react";
import { Building2, FileText, Landmark, Users } from "lucide-react";
import { apiFetch, formatIRR, getStoredUser } from "@/lib/api";

interface PartyItem {
  id: string;
  name: string;
  type: string;
  phone: string | null;
}

interface BankItem {
  id: string;
  bank_name: string;
  account_number: string;
}

interface InvoiceItem {
  id: string;
  invoice_number: string;
  invoice_type: string;
  total_amount: number;
  remaining_amount: number;
  status: string;
}

export default function MasterDataPage() {
  const [parties, setParties] = useState<PartyItem[]>([]);
  const [banks, setBanks] = useState<BankItem[]>([]);
  const [invoices, setInvoices] = useState<InvoiceItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [okMsg, setOkMsg] = useState<string | null>(null);

  // Forms
  const [bankName, setBankName] = useState("");
  const [accountNumber, setAccountNumber] = useState("");
  const [partyName, setPartyName] = useState("");
  const [partyType, setPartyType] = useState("customer");
  const [partyPhone, setPartyPhone] = useState("");
  const [invNumber, setInvNumber] = useState("");
  const [invType, setInvType] = useState("sales");
  const [invPartyId, setInvPartyId] = useState("");
  const [invAmount, setInvAmount] = useState("");
  const [invDate, setInvDate] = useState("2026-11-28");
  const [botId, setBotId] = useState("");

  async function loadAll() {
    setError(null);
    try {
      const [p, b, i] = await Promise.all([
        apiFetch<{ items: PartyItem[] }>("/api/v1/parties"),
        apiFetch<BankItem[]>("/api/v1/org/bank-accounts"),
        apiFetch<{ items: InvoiceItem[] }>("/api/v1/invoices"),
      ]);
      setParties(p.items);
      setBanks(b);
      setInvoices(i.items);
      if (p.items[0] && !invPartyId) setInvPartyId(p.items[0].id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در دریافت اطلاعات پایه");
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function createBank(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setOkMsg(null);
    try {
      await apiFetch("/api/v1/org/bank-accounts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ bank_name: bankName, account_number: accountNumber }),
      });
      setBankName("");
      setAccountNumber("");
      setOkMsg("حساب بانکی شرکت ثبت شد.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "خطا در ثبت حساب بانکی");
    }
  }

  async function createParty(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setOkMsg(null);
    try {
      await apiFetch("/api/v1/parties", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: partyName, type: partyType, phone: partyPhone || null }),
      });
      setPartyName("");
      setPartyPhone("");
      setOkMsg("طرف حساب جدید ثبت شد.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "خطا در ثبت طرف حساب");
    }
  }

  async function createInvoice(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setOkMsg(null);
    try {
      await apiFetch("/api/v1/invoices", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          invoice_number: invNumber,
          invoice_type: invType,
          party_id: invPartyId || null,
          issue_date: invDate,
          total_amount: Number(invAmount),
        }),
      });
      setInvNumber("");
      setInvAmount("");
      setOkMsg("فاکتور جدید ثبت شد.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "خطا در ثبت فاکتور");
    }
  }

  async function createFinanceBot(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setOkMsg(null);
    try {
      const user = getStoredUser();
      if (!user?.company_id) throw new Error("ابتدا با حساب مدیر شرکت وارد شوید.");
      await apiFetch("/api/v1/org/finance-accounts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          company_id: user.company_id,
          channel_type: "telegram",
          account_identifier: botId,
          display_name: `ربات تلگرام ${botId}`,
          is_authorized: true,
        }),
      });
      setBotId("");
      setOkMsg("کانال/ربات مالی مجاز تلگرام ثبت شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "خطا در ثبت کانال مالی");
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-900">اطلاعات پایه و حساب‌های شرکت</h2>
        <p className="mt-1 text-sm text-slate-500">
          تعریف حساب‌های بانکی، طرف حساب‌ها (مشتریان/فروشندگان)، فاکتورها و کانال‌های مالی مجاز
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</div>
      )}
      {okMsg && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">{okMsg}</div>
      )}

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <form onSubmit={createBank} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center gap-2 font-bold text-slate-900">
            <Landmark className="h-4 w-4 text-teal-700" />
            ثبت حساب بانکی ({banks.length})
          </div>
          <input
            required
            value={bankName}
            onChange={(e) => setBankName(e.target.value)}
            placeholder="نام بانک (مثلاً ملت)"
            className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
          />
          <input
            required
            value={accountNumber}
            onChange={(e) => setAccountNumber(e.target.value)}
            placeholder="شماره حساب"
            className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
          />
          <button type="submit" className="w-full rounded-xl bg-teal-700 py-2 text-sm font-medium text-white">
            افزودن حساب بانکی
          </button>
        </form>

        <form onSubmit={createParty} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center gap-2 font-bold text-slate-900">
            <Users className="h-4 w-4 text-teal-700" />
            ثبت مشتری / فروشنده ({parties.length})
          </div>
          <div className="grid grid-cols-2 gap-2">
            <input
              required
              value={partyName}
              onChange={(e) => setPartyName(e.target.value)}
              placeholder="نام طرف حساب"
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            />
            <select
              value={partyType}
              onChange={(e) => setPartyType(e.target.value)}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            >
              <option value="customer">مشتری (AR)</option>
              <option value="vendor">فروشنده (AP)</option>
              <option value="employee">کارمند</option>
            </select>
          </div>
          <input
            value={partyPhone}
            onChange={(e) => setPartyPhone(e.target.value)}
            placeholder="شماره تماس (اختیاری)"
            className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
          />
          <button type="submit" className="w-full rounded-xl bg-slate-900 py-2 text-sm font-medium text-white">
            ثبت طرف حساب
          </button>
        </form>

        <form onSubmit={createInvoice} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center gap-2 font-bold text-slate-900">
            <FileText className="h-4 w-4 text-teal-700" />
            ثبت فاکتور فروش / خرید ({invoices.length})
          </div>
          <div className="grid grid-cols-2 gap-2">
            <input
              required
              value={invNumber}
              onChange={(e) => setInvNumber(e.target.value)}
              placeholder="شماره فاکتور (مثلاً ۱۲۵۴)"
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            />
            <select
              value={invType}
              onChange={(e) => setInvType(e.target.value)}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            >
              <option value="sales">فروش (دریافتنی)</option>
              <option value="purchase">خرید (پرداختنی)</option>
            </select>
          </div>
          <select
            value={invPartyId}
            onChange={(e) => setInvPartyId(e.target.value)}
            className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
          >
            <option value="">انتخاب طرف حساب</option>
            {parties.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.type})
              </option>
            ))}
          </select>
          <div className="grid grid-cols-2 gap-2">
            <input
              type="number"
              required
              value={invAmount}
              onChange={(e) => setInvAmount(e.target.value)}
              placeholder="مبلغ کل (ریال)"
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            />
            <input
              type="date"
              required
              value={invDate}
              onChange={(e) => setInvDate(e.target.value)}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <button type="submit" className="w-full rounded-xl bg-teal-700 py-2 text-sm font-medium text-white">
            ثبت فاکتور
          </button>
        </form>

        <form onSubmit={createFinanceBot} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center gap-2 font-bold text-slate-900">
            <Building2 className="h-4 w-4 text-teal-700" />
            مجوزدهی به کانال مالی تلگرام (Finance Account)
          </div>
          <input
            required
            value={botId}
            onChange={(e) => setBotId(e.target.value)}
            placeholder="شناسه ربات تلگرام (مثلاً pars_finance_bot)"
            className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
          />
          <button type="submit" className="w-full rounded-xl bg-slate-900 py-2 text-sm font-medium text-white">
            ثبت منبع مالی مجاز
          </button>
          <div className="mt-3 max-h-28 overflow-y-auto text-xs text-slate-600">
            {invoices.slice(0, 5).map((inv) => (
              <div key={inv.id} className="flex justify-between border-t border-slate-100 py-1.5">
                <span>فاکتور #{inv.invoice_number}</span>
                <span>مانده: {formatIRR(inv.remaining_amount)}</span>
              </div>
            ))}
          </div>
        </form>
      </div>
    </div>
  );
}
