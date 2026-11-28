export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

const TOKEN_KEY = "finops_access_token";
const USER_KEY = "finops_user";

export interface AuthUser {
  id: string;
  company_id: string | null;
  name: string;
  email: string;
  role: string;
}

export function getAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function getStoredUser(): AuthUser | null {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthUser;
  } catch {
    return null;
  }
}

export function setAuthSession(token: string, user: AuthUser): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearAuthSession(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getAuthToken();
  const headers = new Headers(init?.headers || {});
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });

  if (res.status === 401 && typeof window !== "undefined" && !path.includes("/auth/")) {
    clearAuthSession();
  }

  if (!res.ok) {
    let msg = `خطای سرور (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) {
        msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      const text = await res.text().catch(() => "");
      if (text) msg = text;
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export async function apiDownloadCsv(path: string, filename: string): Promise<void> {
  const token = getAuthToken();
  const headers = new Headers();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(`${API_BASE}${path}`, { headers, cache: "no-store" });
  if (!res.ok) throw new Error(`خطا در دانلود فایل (${res.status})`);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function formatIRR(amount?: number | null): string {
  if (amount === undefined || amount === null) return "—";
  return `${Math.round(amount).toLocaleString("fa-IR")} ریال`;
}

export function formatTomanApprox(amount?: number | null): string {
  if (amount === undefined || amount === null) return "—";
  return `${Math.round(amount / 10).toLocaleString("fa-IR")} تومان`;
}

export const CASE_STATUS_META: Record<string, { label: string; color: string }> = {
  new: { label: "جدید", color: "bg-slate-100 text-slate-700" },
  processing: { label: "در حال پردازش", color: "bg-sky-100 text-sky-700" },
  evidence_found: { label: "مدرک یافت شد", color: "bg-indigo-100 text-indigo-700" },
  matched: { label: "تطبیق‌یافته", color: "bg-teal-100 text-teal-800" },
  pending_approval: { label: "در انتظار تأیید", color: "bg-amber-100 text-amber-800" },
  confirmed: { label: "تأییدشده", color: "bg-emerald-100 text-emerald-800" },
  partially_settled: { label: "تسویه جزئی", color: "bg-cyan-100 text-cyan-800" },
  fully_settled: { label: "تسویه‌شده", color: "bg-green-100 text-green-800" },
  mismatch: { label: "مغایرت", color: "bg-rose-100 text-rose-800" },
  needs_review: { label: "نیازمند بررسی", color: "bg-orange-100 text-orange-800" },
  rejected: { label: "ردشده", color: "bg-zinc-200 text-zinc-700" },
};

export const EXCEPTION_TYPE_LABELS: Record<string, string> = {
  no_evidence: "تراکنش بدون مدرک",
  amount_mismatch: "مغایرت مبلغ",
  duplicate_invoice: "چند فاکتور مشابه",
  missing_payment: "عدم تطبیق پرداخت بانکی",
  unmatched_transaction: "تراکنش تطبیق‌نیافته",
  over_limit: "خارج از سقف مجاز",
  new_vendor: "فروشنده جدید",
  unusual_expense: "هزینه غیرعادی",
  currency_ambiguous: "ابهام در واحد پول (ریال/تومان)",
  unauthorized_source: "منبع غیرمجاز",
};

export interface DashboardData {
  summary: {
    total_cases: number;
    open_cases: number;
    confirmed_cases: number;
    needs_review: number;
    exceptions: number;
    total_inflow: number;
    total_outflow: number;
    cash_position: number;
    accounts_receivable: number;
    accounts_payable: number;
    unmatched_transactions: number;
    outstanding_invoices_count: number;
    pending_payments_amount: number;
    employee_expenses_amount: number;
  };
  cash_flow: { date: string; inflow: number; outflow: number; balance: number }[];
  recent_cases: {
    id: string;
    case_number: number;
    status: string;
    direction: string | null;
    amount: number | null;
    confidence_score: number | null;
    description: string | null;
    created_at: string;
  }[];
  recent_exceptions: {
    id: string;
    financial_case_id: string | null;
    exception_type: string;
    severity: string;
    description: string | null;
    status: string;
    created_at: string;
  }[];
  cost_center_breakdown: { name: string; amount: number }[];
}

export interface PnLData {
  sales_revenue: number;
  purchase_costs: number;
  direct_operating_expenses: number;
  total_expenses: number;
  net_profit: number;
  expense_by_category: Record<string, number>;
  period_comparison_30d: {
    current_inflow: number;
    current_outflow: number;
    current_net: number;
    previous_inflow: number;
    previous_outflow: number;
    previous_net: number;
    inflow_delta: number;
    outflow_delta: number;
  };
}

export interface PartyBalancesData {
  customers: {
    party_id: string;
    name: string;
    total_billed: number;
    total_paid: number;
    open_balance: number;
    open_invoices: number;
  }[];
  vendors: {
    party_id: string;
    name: string;
    total_billed: number;
    total_paid: number;
    open_balance: number;
    open_invoices: number;
  }[];
}
