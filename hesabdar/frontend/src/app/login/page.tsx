"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Lock, UserPlus } from "lucide-react";
import { AuthUser, apiFetch, setAuthSession } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const endpoint = mode === "login" ? "/api/v1/auth/login" : "/api/v1/auth/register";
      const payload =
        mode === "login"
          ? { email, password }
          : { name, email, password, company_name: companyName };

      const res = await apiFetch<{ access_token: string; user: AuthUser }>(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      setAuthSession(res.access_token, res.user);
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "خطا در ورود به سیستم");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto mt-10 max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
      <div className="mb-6 flex gap-2 rounded-xl bg-slate-100 p-1 text-sm">
        <button
          type="button"
          onClick={() => setMode("login")}
          className={`flex-1 rounded-lg py-2 font-medium ${
            mode === "login" ? "bg-white text-slate-900 shadow-xs" : "text-slate-600"
          }`}
        >
          ورود به حساب
        </button>
        <button
          type="button"
          onClick={() => setMode("register")}
          className={`flex-1 rounded-lg py-2 font-medium ${
            mode === "register" ? "bg-white text-slate-900 shadow-xs" : "text-slate-600"
          }`}
        >
          ثبت‌نام شرکت جدید
        </button>
      </div>

      {error && (
        <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
          {error}
        </div>
      )}

      <form onSubmit={submit} className="space-y-4">
        {mode === "register" && (
          <>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">نام شرکت</label>
              <input
                required
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
                placeholder="مثلاً: شرکت فناوری پارس"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">نام و نام خانوادگی مدیر</label>
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="نام کامل"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
          </>
        )}

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700">ایمیل</label>
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="finance@company.ir"
            className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700">رمز عبور (حداقل ۶ کاراکتر)</label>
          <input
            type="password"
            required
            minLength={6}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
          />
        </div>

        <button
          type="submit"
          disabled={busy}
          className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-teal-700 py-2.5 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-50"
        >
          {mode === "login" ? <Lock className="h-4 w-4" /> : <UserPlus className="h-4 w-4" />}
          {busy ? "لطفاً صبر کنید..." : mode === "login" ? "ورود به سیستم" : "ساخت شرکت و ورود"}
        </button>
      </form>
    </div>
  );
}
