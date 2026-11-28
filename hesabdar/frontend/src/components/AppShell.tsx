"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeftRight,
  BarChart3,
  Bell,
  CheckSquare,
  Database,
  FolderKanban,
  LayoutDashboard,
  LogIn,
  LogOut,
  PlugZap,
  Settings,
  UploadCloud,
} from "lucide-react";
import { AuthUser, apiFetch, clearAuthSession, getAuthToken, getStoredUser } from "@/lib/api";

const NAV_ITEMS = [
  { href: "/", label: "داشبورد مدیریتی", icon: LayoutDashboard },
  { href: "/transactions", label: "تراکنش‌های بانکی", icon: ArrowLeftRight },
  { href: "/intake", label: "صندوق شواهد و OCR", icon: UploadCloud },
  { href: "/cases", label: "پرونده‌های مالی", icon: FolderKanban },
  { href: "/matching", label: "بررسی و تأیید تطبیق", icon: CheckSquare },
  { href: "/master-data", label: "فاکتورها و اشخاص", icon: Database },
  { href: "/integrations", label: "اتصال‌ها و ERP", icon: PlugZap },
  { href: "/exceptions", label: "مغایرت‌ها و استثناها", icon: AlertTriangle },
  { href: "/reports", label: "گزارش‌ها و خروجی", icon: BarChart3 },
  { href: "/settings", label: "تنظیمات و حسابرسی", icon: Settings },
];

interface NotifItem {
  id: string;
  title: string;
  message: string;
  severity: string;
  related_case_id: string | null;
  is_read: boolean;
}

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [unreadCount, setUnreadCount] = useState(0);
  const [notifs, setNotifs] = useState<NotifItem[]>([]);
  const [showNotifs, setShowNotifs] = useState(false);

  useEffect(() => {
    setUser(getStoredUser());
    if (getAuthToken()) {
      apiFetch<{ unread_count: number; items: NotifItem[] }>("/api/v1/notifications?limit=8")
        .then((res) => {
          setUnreadCount(res.unread_count);
          setNotifs(res.items);
        })
        .catch(() => {});
    }
  }, [pathname]);

  async function markRead(id: string) {
    try {
      await apiFetch(`/api/v1/notifications/${id}/read`, { method: "POST" });
      setNotifs((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
      setUnreadCount((c) => Math.max(0, c - 1));
    } catch {}
  }

  function handleLogout() {
    clearAuthSession();
    setUser(null);
    router.push("/login");
  }

  const isDemoAccount = user?.email?.endsWith("@pars-finops.ir");

  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <aside className="flex w-full flex-col justify-between border-b border-slate-200 bg-white md:w-64 md:border-b-0 md:border-l">
        <div>
          <div className="border-b border-slate-100 p-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-700 text-sm font-bold text-white">
                  FO
                </div>
                <div>
                  <div className="flex items-center gap-1.5">
                    <h1 className="text-sm font-bold text-slate-900">FinOps Engine</h1>
                    {isDemoAccount && (
                      <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold text-amber-800">
                        DEMO
                      </span>
                    )}
                  </div>
                  <p className="text-[11px] text-slate-500">لایه هوشمند عملیات مالی</p>
                </div>
              </div>
              {user && (
                <button
                  onClick={() => setShowNotifs(!showNotifs)}
                  className="relative rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50"
                  title="اعلان‌ها"
                >
                  <Bell className="h-4 w-4" />
                  {unreadCount > 0 && (
                    <span className="absolute -top-1 -left-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-600 px-1 text-[10px] font-bold text-white">
                      {unreadCount}
                    </span>
                  )}
                </button>
              )}
            </div>

            {showNotifs && (
              <div className="mt-3 max-h-60 space-y-2 overflow-y-auto rounded-xl border border-slate-200 bg-slate-50 p-2.5 text-xs">
                {notifs.length === 0 ? (
                  <p className="text-center text-slate-400">اعلانی وجود ندارد.</p>
                ) : (
                  notifs.map((n) => (
                    <div
                      key={n.id}
                      onClick={() => !n.is_read && markRead(n.id)}
                      className={`cursor-pointer rounded-lg p-2 ${
                        n.is_read ? "bg-white text-slate-500" : "border border-teal-200 bg-teal-50/70 text-slate-800"
                      }`}
                    >
                      <p className="font-bold">{n.title}</p>
                      <p className="mt-0.5 text-[11px]">{n.message}</p>
                    </div>
                  ))
                )}
              </div>
            )}
          </div>

          <nav className="flex flex-wrap gap-1 p-3 md:flex-col">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-xs font-medium transition ${
                    active
                      ? "bg-teal-50 font-bold text-teal-800"
                      : "text-slate-700 hover:bg-teal-50 hover:text-teal-800"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="border-t border-slate-100 p-4 space-y-3">
          {user ? (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
              <p className="font-bold text-slate-900">{user.name}</p>
              <p className="text-slate-500">{user.email}</p>
              <div className="mt-2 flex items-center justify-between">
                <span className="rounded bg-teal-100 px-2 py-0.5 font-medium text-teal-800">
                  {user.role}
                </span>
                <button
                  onClick={handleLogout}
                  className="inline-flex items-center gap-1 text-rose-700 hover:underline"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  خروج
                </button>
              </div>
            </div>
          ) : (
            <Link
              href="/login"
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-teal-700 px-3 py-2 text-xs font-medium text-white hover:bg-teal-800"
            >
              <LogIn className="h-4 w-4" />
              ورود / ثبت شرکت
            </Link>
          )}
        </div>
      </aside>
      <main className="flex-1 p-4 md:p-8">{children}</main>
    </div>
  );
}
