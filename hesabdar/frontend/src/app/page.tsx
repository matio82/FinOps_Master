"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowDownLeft,
  ArrowUpRight,
  Bot,
  CheckCircle2,
  LogIn,
  RefreshCw,
  Send,
  TrendingUp,
  Wallet,
} from "lucide-react";
import {
  CASE_STATUS_META,
  DashboardData,
  EXCEPTION_TYPE_LABELS,
  PartyBalancesData,
  PnLData,
  apiFetch,
  formatIRR,
  formatTomanApprox,
  getAuthToken,
} from "@/lib/api";

const PRESET_QUESTIONS = [
  "وضعیت جریان نقدی و مانده مطالبات شرکت چطور است؟",
  "چرا موجودی نقدی در ۳۰ روز اخیر تغییر کرده است؟",
  "بیشترین هزینه در کدام مرکز هزینه ثبت شده است؟",
];

export default function DashboardPage() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [pnl, setPnl] = useState<PnLData | null>(null);
  const [balances, setBalances] = useState<PartyBalancesData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [needsAuth, setNeedsAuth] = useState(false);
  const [loading, setLoading] = useState(true);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);

  async function loadDashboard() {
    setLoading(true);
    setError(null);
    if (!getAuthToken()) {
      setNeedsAuth(true);
      setLoading(false);
      return;
    }
    setNeedsAuth(false);
    try {
      const [dashRes, pnlRes, balRes] = await Promise.all([
        apiFetch<DashboardData>("/api/v1/dashboard"),
        apiFetch<PnLData>("/api/v1/dashboard/pnl"),
        apiFetch<PartyBalancesData>("/api/v1/dashboard/balances"),
      ]);
      setData(dashRes);
      setPnl(pnlRes);
      setBalances(balRes);
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در اتصال به سرور بک‌اند");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadDashboard();
  }, []);

  async function handleAsk(qText?: string) {
    const q = (qText ?? question).trim();
    if (!q) return;
    setQuestion(q);
    setAsking(true);
    try {
      const res = await apiFetch<{ answer: string }>("/api/v1/dashboard/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: q }),
      });
      setAnswer(res.answer);
    } catch (e) {
      setAnswer(e instanceof Error ? `خطا: ${e.message}` : "خطا در دریافت پاسخ تحلیلی");
    } finally {
      setAsking(false);
    }
  }

  const s = data?.summary;

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">داشبورد عملیاتی و مالی</h2>
          <p className="mt-1 text-sm text-slate-500">
            رصد لحظه‌ای جریان نقد، سود و زیان، مانده طرف‌حساب‌ها و مغایرت‌ها
          </p>
        </div>
        <button
          onClick={loadDashboard}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          بروزرسانی
        </button>
      </div>

      {needsAuth && (
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-teal-200 bg-teal-50 p-5 text-sm text-teal-900">
          <div>
            <p className="font-bold">برای مشاهده داده‌های مالی شرکت وارد حساب کاربری خود شوید.</p>
            <p className="mt-1 text-xs text-teal-700">
              دسترسی به پرونده‌ها و گزارش‌های هر شرکت از طریق احراز هویت JWT ایزوله شده است.
            </p>
          </div>
          <Link
            href="/login"
            className="inline-flex items-center gap-2 rounded-xl bg-teal-700 px-4 py-2 text-xs font-medium text-white hover:bg-teal-800"
          >
            <LogIn className="h-4 w-4" />
            ورود یا ثبت شرکت جدید
          </Link>
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-900">{error}</div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>خالص وضعیت نقدی (Cash Position)</span>
            <Wallet className="h-4 w-4 text-teal-600" />
          </div>
          <p className="mt-3 text-xl font-bold text-slate-900">{formatIRR(s?.cash_position)}</p>
          <p className="mt-1 text-xs text-slate-500">{formatTomanApprox(s?.cash_position)}</p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>حساب‌های دریافتنی (AR)</span>
            <ArrowDownLeft className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="mt-3 text-xl font-bold text-emerald-700">{formatIRR(s?.accounts_receivable)}</p>
          <p className="mt-1 text-xs text-slate-500">
            {s?.outstanding_invoices_count ?? 0} فاکتور باز در انتظار تسویه
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>حساب‌های پرداختنی (AP)</span>
            <ArrowUpRight className="h-4 w-4 text-sky-600" />
          </div>
          <p className="mt-3 text-xl font-bold text-sky-700">{formatIRR(s?.accounts_payable)}</p>
          <p className="mt-1 text-xs text-slate-500">
            هزینه کارمندان: {formatIRR(s?.employee_expenses_amount)}
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>استثناها و نیازمند بررسی</span>
            <AlertTriangle className="h-4 w-4 text-rose-600" />
          </div>
          <p className="mt-3 text-xl font-bold text-rose-700">
            {(s?.exceptions ?? 0).toLocaleString("fa-IR")} هشدار باز
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {s?.unmatched_transactions ?? 0} تراکنش بدون تطبیق · {s?.confirmed_cases ?? 0} پرونده تأییدشده
          </p>
        </div>
      </div>

      {/* Natural Language Financial Intelligence */}
      <div className="rounded-2xl border border-teal-200 bg-gradient-to-l from-teal-50/80 to-white p-6 shadow-xs">
        <div className="flex items-center gap-2 text-teal-900">
          <Bot className="h-5 w-5 text-teal-700" />
          <h3 className="text-base font-bold">دستیار تحلیلی مالی (پرسش بر اساس داده‌های واقعی)</h3>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          {PRESET_QUESTIONS.map((q) => (
            <button
              key={q}
              onClick={() => handleAsk(q)}
              className="rounded-full border border-teal-200 bg-white px-3 py-1 text-xs text-teal-800 hover:bg-teal-50"
            >
              {q}
            </button>
          ))}
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleAsk();
          }}
          className="mt-4 flex gap-2"
        >
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="سؤال مالی خود را بپرسید (مثلاً: چرا موجودی نقدی این ماه کمتر شده؟)"
            className="flex-1 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm outline-none focus:border-teal-600"
          />
          <button
            type="submit"
            disabled={asking}
            className="inline-flex items-center gap-2 rounded-xl bg-teal-700 px-5 py-2.5 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
            {asking ? "در حال تحلیل..." : "تحلیل"}
          </button>
        </form>
        {answer && (
          <div className="mt-4 rounded-xl border border-teal-100 bg-white p-4 text-sm leading-7 text-slate-800">
            {answer}
          </div>
        )}
      </div>

      {/* Profit & Loss and Customer/Vendor Balances */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
            <TrendingUp className="h-4 w-4 text-teal-700" />
            خلاصه سود و زیان (Profit & Loss)
          </h3>
          {!pnl ? (
            <p className="mt-6 text-center text-sm text-slate-400">داده‌ای برای محاسبه سود و زیان نیست.</p>
          ) : (
            <div className="mt-4 space-y-2.5 text-sm">
              <div className="flex justify-between rounded-lg bg-emerald-50/70 px-3 py-2">
                <span className="text-emerald-900">درآمد فروش (فاکتورهای فروش)</span>
                <span className="font-bold text-emerald-800">{formatIRR(pnl.sales_revenue)}</span>
              </div>
              <div className="flex justify-between rounded-lg bg-rose-50/70 px-3 py-2">
                <span className="text-rose-900">کل هزینه‌ها و خریدها</span>
                <span className="font-bold text-rose-800">{formatIRR(pnl.total_expenses)}</span>
              </div>
              <div className="flex justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5">
                <span className="font-bold text-slate-900">سود / زیان خالص</span>
                <span className={`font-extrabold ${pnl.net_profit >= 0 ? "text-emerald-700" : "text-rose-700"}`}>
                  {formatIRR(pnl.net_profit)}
                </span>
              </div>
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <h3 className="text-sm font-bold text-slate-900">مانده حساب مشتریان و تأمین‌کنندگان</h3>
          {!balances || (balances.customers.length === 0 && balances.vendors.length === 0) ? (
            <p className="mt-6 text-center text-sm text-slate-400">طرف حساب فعالی ثبت نشده است.</p>
          ) : (
            <div className="mt-4 space-y-2 text-xs">
              {balances.customers.slice(0, 4).map((c) => (
                <div key={c.party_id} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2">
                  <span>مشتری: <strong>{c.name}</strong></span>
                  <span className="font-bold text-emerald-700">مانده: {formatIRR(c.open_balance)}</span>
                </div>
              ))}
              {balances.vendors.slice(0, 4).map((v) => (
                <div key={v.party_id} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2">
                  <span>فروشنده: <strong>{v.name}</strong></span>
                  <span className="font-bold text-rose-700">بدهی: {formatIRR(v.open_balance)}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Recent Cases & Exceptions */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900">آخرین پرونده‌های مالی</h3>
            <Link href="/cases" className="text-xs font-medium text-teal-700 hover:underline">
              مشاهده همه
            </Link>
          </div>
          <div className="mt-4 space-y-2.5">
            {!data?.recent_cases?.length ? (
              <p className="py-6 text-center text-sm text-slate-400">پرونده‌ای یافت نشد.</p>
            ) : (
              data.recent_cases.map((c) => {
                const meta = CASE_STATUS_META[c.status] || { label: c.status, color: "bg-slate-100 text-slate-700" };
                return (
                  <Link
                    key={c.id}
                    href={`/cases/${c.id}`}
                    className="flex items-center justify-between rounded-xl border border-slate-100 p-3 hover:bg-slate-50"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-bold text-slate-900">پرونده #{c.case_number}</span>
                        <span className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${meta.color}`}>
                          {meta.label}
                        </span>
                      </div>
                      <p className="mt-1 line-clamp-1 text-xs text-slate-500">{c.description || "بدون شرح"}</p>
                    </div>
                    <div className="text-left">
                      <p className="text-sm font-bold text-slate-900">{formatIRR(c.amount)}</p>
                      <p className="text-[11px] text-slate-500">
                        اطمینان: {c.confidence_score !== null ? `${c.confidence_score}%` : "—"}
                      </p>
                    </div>
                  </Link>
                );
              })
            )}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900">مغایرت‌ها و استثناهای باز</h3>
            <Link href="/exceptions" className="text-xs font-medium text-teal-700 hover:underline">
              مدیریت استثناها
            </Link>
          </div>
          <div className="mt-4 space-y-2.5">
            {!data?.recent_exceptions?.length ? (
              <div className="flex flex-col items-center py-6 text-sm text-emerald-700">
                <CheckCircle2 className="mb-1 h-6 w-6" />
                <span>همه موارد تحت کنترل است؛ استثنای بازی وجود ندارد.</span>
              </div>
            ) : (
              data.recent_exceptions.map((ex) => (
                <div key={ex.id} className="rounded-xl border border-rose-100 bg-rose-50/40 p-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-rose-800">
                      {EXCEPTION_TYPE_LABELS[ex.exception_type] || ex.exception_type}
                    </span>
                    <span className="rounded bg-white px-2 py-0.5 text-[11px] font-medium text-rose-700">
                      {ex.severity}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-700">{ex.description}</p>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
