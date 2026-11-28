"use client";

import { useEffect, useState } from "react";
import { Shield, Sliders, UserPlus } from "lucide-react";
import { apiFetch, formatIRR } from "@/lib/api";

interface CompanyCfg {
  id: string;
  name: string;
  auto_confirm_threshold: number;
  review_threshold: number;
  expense_approval_limit: number;
}

interface UserRow {
  id: string;
  name: string;
  email: string;
  role: string;
  is_active: boolean;
}

interface AuditRow {
  id: string;
  action: string;
  actor_type: string;
  ai_model: string | null;
  confidence_score: number | null;
  reasoning: string | null;
  created_at: string;
}

export default function SettingsPage() {
  const [company, setCompany] = useState<CompanyCfg | null>(null);
  const [users, setUsers] = useState<UserRow[]>([]);
  const [audits, setAudits] = useState<AuditRow[]>([]);
  const [autoThresh, setAutoThresh] = useState("85");
  const [revThresh, setRevThresh] = useState("60");
  const [expLimit, setExpLimit] = useState("500000000");

  const [uName, setUName] = useState("");
  const [uEmail, setUEmail] = useState("");
  const [uPass, setUPass] = useState("");
  const [uRole, setURole] = useState("accountant");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function loadAll() {
    setErr(null);
    try {
      const [comps, uList, aList] = await Promise.all([
        apiFetch<CompanyCfg[]>("/api/v1/org/companies"),
        apiFetch<UserRow[]>("/api/v1/org/users"),
        apiFetch<AuditRow[]>("/api/v1/org/audit-logs"),
      ]);
      if (comps[0]) {
        setCompany(comps[0]);
        setAutoThresh(String(comps[0].auto_confirm_threshold));
        setRevThresh(String(comps[0].review_threshold));
        setExpLimit(String(comps[0].expense_approval_limit));
      }
      setUsers(uList);
      setAudits(aList);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "خطا در بارگذاری تنظیمات");
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function savePolicies(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    setErr(null);
    try {
      await apiFetch("/api/v1/org/company", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          auto_confirm_threshold: Number(autoThresh),
          review_threshold: Number(revThresh),
          expense_approval_limit: Number(expLimit),
        }),
      });
      setMsg("سیاست‌های تطبیق و سقف مجاز با ثبت در Audit Trail ذخیره شدند.");
      await loadAll();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "خطا در ذخیره سیاست‌ها");
    }
  }

  async function addUser(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    setErr(null);
    try {
      await apiFetch("/api/v1/auth/users", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: uName, email: uEmail, password: uPass, role: uRole }),
      });
      setUName("");
      setUEmail("");
      setUPass("");
      setMsg("کاربر جدید اضافه شد.");
      await loadAll();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "خطا در افزودن کاربر");
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-900">تنظیمات سازمان، نقش‌ها و Audit Trail</h2>
        <p className="mt-1 text-sm text-slate-500">
          پیکربندی آستانه‌های اطمینان تطبیق، سقف مجاز هزینه، مدیریت کاربران و مشاهده تاریخچه حسابرسی
        </p>
      </div>

      {err && <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{err}</div>}
      {msg && <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">{msg}</div>}

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <form onSubmit={savePolicies} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center gap-2 font-bold text-slate-900">
            <Sliders className="h-4 w-4 text-teal-700" />
            سیاست‌ها و آستانه‌های تطبیق ({company?.name || "—"})
          </div>
          <label className="block text-xs text-slate-600">آستانه تأیید خودکار (٪)</label>
          <input type="number" step="0.5" value={autoThresh} onChange={(e) => setAutoThresh(e.target.value)} className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm" />
          <label className="block text-xs text-slate-600">آستانه بررسی انسانی (٪)</label>
          <input type="number" step="0.5" value={revThresh} onChange={(e) => setRevThresh(e.target.value)} className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm" />
          <label className="block text-xs text-slate-600">سقف هزینه مجاز خودکار ({formatIRR(Number(expLimit))})</label>
          <input type="number" value={expLimit} onChange={(e) => setExpLimit(e.target.value)} className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm" />
          <button type="submit" className="w-full rounded-xl bg-teal-700 py-2 text-sm font-medium text-white">
            ذخیره سیاست‌ها
          </button>
        </form>

        <form onSubmit={addUser} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center gap-2 font-bold text-slate-900">
            <UserPlus className="h-4 w-4 text-teal-700" />
            کاربران شرکت ({users.length})
          </div>
          <div className="grid grid-cols-2 gap-2">
            <input required value={uName} onChange={(e) => setUName(e.target.value)} placeholder="نام" className="rounded-xl border border-slate-200 px-3 py-2 text-sm" />
            <select value={uRole} onChange={(e) => setURole(e.target.value)} className="rounded-xl border border-slate-200 px-3 py-2 text-sm">
              <option value="accountant">حسابدار (accountant)</option>
              <option value="employee">کارمند (employee)</option>
              <option value="viewer">مشاهده‌گر (viewer)</option>
              <option value="admin">مدیر (admin)</option>
            </select>
          </div>
          <input type="email" required value={uEmail} onChange={(e) => setUEmail(e.target.value)} placeholder="ایمیل" className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm" />
          <input type="password" required minLength={6} value={uPass} onChange={(e) => setUPass(e.target.value)} placeholder="رمز عبور" className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm" />
          <button type="submit" className="w-full rounded-xl bg-slate-900 py-2 text-sm font-medium text-white">
            ایجاد کاربر
          </button>
          <div className="max-h-24 overflow-y-auto text-xs text-slate-600">
            {users.map((u) => (
              <div key={u.id} className="flex justify-between border-t border-slate-100 py-1">
                <span>{u.name} ({u.email})</span>
                <span className="font-bold">{u.role}</span>
              </div>
            ))}
          </div>
        </form>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-5">
        <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
          <Shield className="h-4 w-4 text-teal-700" />
          رویدادهای حسابرسی (Append-only Audit Trail)
        </h3>
        <div className="mt-3 max-h-80 space-y-2 overflow-y-auto text-xs">
          {audits.map((a) => (
            <div key={a.id} className="flex flex-wrap justify-between gap-2 rounded-lg bg-slate-50 p-2.5">
              <div>
                <span className="font-bold text-slate-900">{a.action}</span>{" "}
                <span className="rounded bg-white px-1.5 py-0.5 text-[11px]">{a.actor_type}</span>
                {a.ai_model && <span className="mr-1 rounded bg-teal-50 px-1.5 py-0.5 text-[11px] text-teal-800">{a.ai_model}</span>}
                {a.reasoning && <p className="mt-1 text-slate-600">{a.reasoning}</p>}
              </div>
              <span className="text-slate-400">{new Date(a.created_at).toLocaleString("fa-IR")}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
