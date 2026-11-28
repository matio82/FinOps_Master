"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  Check,
  CheckCircle2,
  GitBranch,
  HelpCircle,
  ShieldCheck,
  Sparkles,
  X,
  XCircle,
} from "lucide-react";
import { CASE_STATUS_META, EXCEPTION_TYPE_LABELS, apiFetch, formatIRR } from "@/lib/api";

interface CaseDetail {
  id: string;
  case_number: number;
  origin_type: string;
  status: string;
  direction: string | null;
  confidence_score: number | null;
  ai_interpretation: string | null;
  amount: number | null;
  description: string | null;
  expense_category: string | null;
  confidence_details: {
    score: number;
    factors: { name: string; weight: number; passed: boolean | null; detail: string }[];
    reasons: string[];
    warnings: string[];
  } | null;
  evidence_items: {
    id: string;
    evidence_type: string;
    source: string;
    title: string | null;
    description: string | null;
    ocr_text: string | null;
  }[];
  accounting_entries: {
    id: string;
    entry_number: string | null;
    debit_account: string;
    credit_account: string;
    amount: number;
    is_posted: boolean;
  }[];
  exceptions: {
    id: string;
    exception_type: string;
    severity: string;
    description: string | null;
    status: string;
  }[];
  audit_logs: {
    id: string;
    action: string;
    actor_type: string;
    confidence_score: number | null;
    reasoning: string | null;
    created_at: string;
  }[];
  evidence_graph: {
    nodes: { id: string; type: string; label: string }[];
    edges: { from: string; to: string; relation: string }[];
  } | null;
}

export default function CaseDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadDetail() {
    setError(null);
    try {
      const res = await apiFetch<CaseDetail>(`/api/v1/cases/${id}`);
      setDetail(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در دریافت پرونده");
    }
  }

  useEffect(() => {
    loadDetail();
  }, [id]);

  async function runMatching() {
    setBusy(true);
    setError(null);
    try {
      await apiFetch("/api/v1/matching/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ case_id: id }),
      });
      await loadDetail();
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در اجرای تطبیق");
    } finally {
      setBusy(false);
    }
  }

  async function transitionStatus(targetStatus: string) {
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/api/v1/cases/${id}/transition`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ target_status: targetStatus, create_accounting_entry: true }),
      });
      await loadDetail();
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در تغییر وضعیت پرونده");
    } finally {
      setBusy(false);
    }
  }

  async function reopenCase() {
    const reason = window.prompt("دلیل بازگشایی پرونده بسته چیست؟");
    if (!reason || !reason.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/api/v1/cases/${id}/reopen`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reason: reason.trim() }),
      });
      await loadDetail();
    } catch (e) {
      setError(e instanceof Error ? e.message : "خطا در بازگشایی پرونده");
    } finally {
      setBusy(false);
    }
  }

  if (error && !detail) {
    return (
      <div className="mx-auto max-w-4xl rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800">
        {error}
      </div>
    );
  }

  if (!detail) {
    return <div className="p-8 text-center text-sm text-slate-500">در حال بارگذاری پرونده...</div>;
  }

  const meta = CASE_STATUS_META[detail.status] || { label: detail.status, color: "bg-slate-100 text-slate-700" };

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Link href="/cases" className="rounded-lg border border-slate-200 bg-white p-2 hover:bg-slate-50">
            <ArrowRight className="h-4 w-4" />
          </Link>
          <div>
            <div className="flex items-center gap-2.5">
              <h2 className="text-2xl font-bold text-slate-900">پرونده مالی #{detail.case_number}</h2>
              <span className={`rounded-full px-3 py-1 text-xs font-medium ${meta.color}`}>{meta.label}</span>
            </div>
            <p className="mt-1 text-sm text-slate-500">{detail.description || "بدون توضیح اولیه"}</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={runMatching}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-xl border border-teal-200 bg-teal-50 px-4 py-2 text-sm font-medium text-teal-800 hover:bg-teal-100"
          >
            <Sparkles className="h-4 w-4" />
            تطبیق هوشمند
          </button>
          {["needs_review", "pending_approval", "matched", "mismatch"].includes(detail.status) && (
            <>
              <button
                onClick={() => transitionStatus("confirmed")}
                disabled={busy}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700"
              >
                <CheckCircle2 className="h-4 w-4" />
                تأیید انسانی و صدور سند
              </button>
              <button
                onClick={() => transitionStatus("rejected")}
                disabled={busy}
                className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-4 py-2 text-sm font-medium text-white hover:bg-rose-700"
              >
                <XCircle className="h-4 w-4" />
                رد پرونده
              </button>
            </>
          )}
          {["fully_settled", "rejected"].includes(detail.status) && (
            <button
              onClick={reopenCase}
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-xl border border-amber-300 bg-amber-50 px-4 py-2 text-sm font-medium text-amber-900 hover:bg-amber-100"
            >
              بازگشایی پرونده با ثبت دلیل
            </button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <ShieldCheck className="h-4 w-4 text-teal-700" />
              امتیاز اطمینان (Confidence)
            </h3>
            <span className="text-2xl font-extrabold text-teal-700">
              {detail.confidence_score !== null ? `${detail.confidence_score}%` : "—"}
            </span>
          </div>
          <p className="mt-2 text-lg font-bold text-slate-900">{formatIRR(detail.amount)}</p>
          <div className="mt-4 space-y-2">
            {detail.confidence_details?.factors?.map((f) => (
              <div key={f.name} className="flex items-start gap-2 rounded-lg bg-slate-50 p-2.5 text-xs">
                {f.passed === true && <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />}
                {f.passed === false && <X className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />}
                {f.passed === null && <HelpCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />}
                <div>
                  <p className="font-semibold text-slate-800">{f.name}</p>
                  <p className="text-slate-600">{f.detail || "بررسی نشده"}</p>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 lg:col-span-2">
          <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
            <GitBranch className="h-4 w-4 text-teal-700" />
            گراف شواهد مالی (Financial Evidence Graph)
          </h3>
          <div className="mt-4 flex flex-wrap gap-3">
            {detail.evidence_graph?.nodes.map((node) => (
              <div key={node.id} className="rounded-xl border border-teal-200 bg-teal-50/50 px-3.5 py-2.5 text-xs">
                <span className="block text-[10px] font-semibold uppercase text-teal-700">{node.type}</span>
                <span className="mt-0.5 block font-bold text-slate-900">{node.label}</span>
              </div>
            ))}
          </div>
          {detail.evidence_graph && detail.evidence_graph.edges.length > 0 && (
            <div className="mt-4 space-y-1.5 border-t border-slate-100 pt-4 text-xs text-slate-600">
              <p className="font-semibold text-slate-800">زنجیره ارتباطات ثبت‌شده:</p>
              {detail.evidence_graph.edges.map((edge, idx) => {
                const fromLabel = detail.evidence_graph?.nodes.find((n) => n.id === edge.from)?.label || edge.from;
                const toLabel = detail.evidence_graph?.nodes.find((n) => n.id === edge.to)?.label || edge.to;
                return (
                  <div key={idx} className="flex flex-wrap items-center gap-2">
                    <span className="rounded bg-slate-100 px-2 py-0.5 font-medium">{fromLabel}</span>
                    <span className="text-teal-700">← [{edge.relation}] ←</span>
                    <span className="rounded bg-slate-100 px-2 py-0.5 font-medium">{toLabel}</span>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <h3 className="text-sm font-bold text-slate-900">شواهد و مدارک متصل ({detail.evidence_items.length})</h3>
          <div className="mt-3 space-y-3">
            {detail.evidence_items.length === 0 ? (
              <p className="text-sm text-slate-400">هیچ مدرکی به این پرونده متصل نشده است.</p>
            ) : (
              detail.evidence_items.map((ev) => (
                <div key={ev.id} className="rounded-xl border border-slate-100 bg-slate-50 p-3 text-xs">
                  <div className="flex justify-between font-bold text-slate-800">
                    <span>{ev.title || ev.evidence_type}</span>
                    <span className="text-teal-700">منبع: {ev.source}</span>
                  </div>
                  {ev.description && <p className="mt-1 text-slate-700">{ev.description}</p>}
                  {ev.ocr_text && (
                    <pre className="mt-2 whitespace-pre-wrap rounded bg-white p-2 text-[11px] text-slate-600">
                      {ev.ocr_text}
                    </pre>
                  )}
                </div>
              ))
            )}
          </div>
        </div>

        <div className="space-y-6">
          <div className="rounded-2xl border border-slate-200 bg-white p-5">
            <h3 className="text-sm font-bold text-slate-900">اسناد حسابداری پیشنهادی/ثبت‌شده</h3>
            <div className="mt-3 space-y-2">
              {detail.accounting_entries.length === 0 ? (
                <p className="text-sm text-slate-400">هنوز سند حسابداری صادر نشده است.</p>
              ) : (
                detail.accounting_entries.map((en) => (
                  <div key={en.id} className="rounded-xl border border-emerald-100 bg-emerald-50/40 p-3 text-xs">
                    <div className="flex justify-between font-bold">
                      <span>{en.entry_number}</span>
                      <span>{formatIRR(en.amount)}</span>
                    </div>
                    <p className="mt-1">بدهکار: {en.debit_account}</p>
                    <p>بستانکار: {en.credit_account}</p>
                  </div>
                ))
              )}
            </div>
          </div>

          {detail.exceptions.length > 0 && (
            <div className="rounded-2xl border border-rose-200 bg-rose-50/50 p-5">
              <h3 className="text-sm font-bold text-rose-900">هشدارها و مغایرت‌های پرونده</h3>
              <div className="mt-3 space-y-2">
                {detail.exceptions.map((ex) => (
                  <div key={ex.id} className="rounded-lg bg-white p-3 text-xs">
                    <span className="font-bold text-rose-800">
                      {EXCEPTION_TYPE_LABELS[ex.exception_type] || ex.exception_type}
                    </span>
                    <p className="mt-1 text-slate-700">{ex.description}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-5">
        <h3 className="text-sm font-bold text-slate-900">زنجیره حسابرسی (Audit Trail)</h3>
        <div className="mt-4 space-y-3">
          {detail.audit_logs.map((al) => (
            <div key={al.id} className="flex flex-wrap items-start justify-between gap-2 border-r-2 border-teal-500 pr-3 text-xs">
              <div>
                <span className="font-bold text-slate-900">{al.action}</span>{" "}
                <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px]">{al.actor_type}</span>
                {al.reasoning && <p className="mt-1 whitespace-pre-line text-slate-600">{al.reasoning}</p>}
              </div>
              <span className="text-slate-400">{new Date(al.created_at).toLocaleString("fa-IR")}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
