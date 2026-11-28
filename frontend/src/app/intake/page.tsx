"use client";

import { useEffect, useState } from "react";
import { Edit3, FileUp, MessageSquarePlus, Receipt, Save } from "lucide-react";
import { apiFetch, formatIRR } from "@/lib/api";

interface BankAccount {
  id: string;
  bank_name: string;
  account_number: string;
}

interface EvidenceItem {
  id: string;
  evidence_type: string;
  source: string;
  title: string | null;
  description: string | null;
  ocr_text: string | null;
  ai_model: string | null;
  normalized_amount_irr: number | null;
  detected_currency: string | null;
  is_verified: boolean;
  status: string;
  extracted_data: Record<string, unknown> | null;
}

export default function IntakePage() {
  const [bankAccounts, setBankAccounts] = useState<BankAccount[]>([]);
  const [evidenceList, setEvidenceList] = useState<EvidenceItem[]>([]);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [evDesc, setEvDesc] = useState("");
  const [senderName, setSenderName] = useState("");
  const [file, setFile] = useState<File | null>(null);

  const [msgText, setMsgText] = useState("");
  const [msgSource, setMsgSource] = useState("telegram");

  const [selectedBankId, setSelectedBankId] = useState("");
  const [csvFile, setCsvFile] = useState<File | null>(null);

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editAmount, setEditAmount] = useState("");
  const [editNote, setEditNote] = useState("");

  async function loadAll() {
    try {
      const [banks, evs] = await Promise.all([
        apiFetch<BankAccount[]>("/api/v1/org/bank-accounts"),
        apiFetch<{ items: EvidenceItem[] }>("/api/v1/evidence?limit=20"),
      ]);
      setBankAccounts(banks);
      if (banks[0] && !selectedBankId) setSelectedBankId(banks[0].id);
      setEvidenceList(evs.items);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در دریافت داده‌ها");
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function submitExpenseReceipt(e: React.FormEvent) {
    e.preventDefault();
    setStatusMsg(null);
    setErrorMsg(null);
    try {
      if (!file) {
        await apiFetch("/api/v1/evidence", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            evidence_type: "receipt",
            source: "upload",
            title: "ثبت هزینه کارمند",
            description: evDesc,
            sender_name: senderName || undefined,
            create_expense_case: true,
          }),
        });
      } else {
        const fd = new FormData();
        fd.append("evidence_type", "receipt");
        fd.append("source", "upload");
        fd.append("description", evDesc);
        if (senderName) fd.append("sender_name", senderName);
        fd.append("create_expense_case", "true");
        fd.append("file", file);
        await apiFetch("/api/v1/evidence/upload", { method: "POST", body: fd });
      }
      setEvDesc("");
      setFile(null);
      setStatusMsg("رسید هزینه با موفقیت پردازش شد و پرونده در انتظار تطبیق بانکی ایجاد گردید.");
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در ثبت رسید هزینه");
    }
  }

  async function submitMessageEvidence(e: React.FormEvent) {
    e.preventDefault();
    setStatusMsg(null);
    setErrorMsg(null);
    try {
      await apiFetch("/api/v1/evidence", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          evidence_type: "message",
          source: msgSource,
          title: `پیام از ${msgSource}`,
          description: msgText,
        }),
      });
      setMsgText("");
      setStatusMsg("شواهد متنی با استخراج هوشمند مبلغ و شماره فاکتور در صندوق شواهد ذخیره شد.");
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در ثبت پیام شواهد");
    }
  }

  async function submitBankCSV(e: React.FormEvent) {
    e.preventDefault();
    if (!csvFile || !selectedBankId) return;
    setStatusMsg(null);
    setErrorMsg(null);
    try {
      const fd = new FormData();
      fd.append("bank_account_id", selectedBankId);
      fd.append("auto_match", "true");
      fd.append("file", csvFile);
      const res = await apiFetch<{ imported_count: number }>("/api/v1/transactions/import-csv", {
        method: "POST",
        body: fd,
      });
      setCsvFile(null);
      setStatusMsg(`${res.imported_count} تراکنش بانکی ایمپورت و وارد موتور تطبیق شد.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در ایمپورت فایل بانکی");
    }
  }

  async function saveCorrection(id: string) {
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await apiFetch(`/api/v1/evidence/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          normalized_amount_irr: Number(editAmount),
          is_verified: true,
          correction_note: editNote || "اصلاح دستی مبلغ OCR",
        }),
      });
      setEditingId(null);
      setStatusMsg("اصلاح دستی مدرک با حفظ متن خام OCR در سیستم ثبت شد.");
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در اصلاح مدرک");
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-slate-900">صندوق شواهد، OCR و حساب مالی شرکت</h2>
        <p className="mt-1 text-sm text-slate-500">
          ارسال رسید هزینه، ثبت پیام کانال‌های مجاز، ایمپورت CSV و اصلاح دستی خروجی OCR با حفظ متن خام
        </p>
      </div>

      {errorMsg && <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{errorMsg}</div>}
      {statusMsg && <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">{statusMsg}</div>}

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <form onSubmit={submitExpenseReceipt} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center gap-2 font-bold text-slate-900">
            <Receipt className="h-4 w-4 text-teal-700" />
            ثبت رسید هزینه کارمند (با کنترل Hash فایل)
          </div>
          <input value={senderName} onChange={(e) => setSenderName(e.target.value)} placeholder="نام کارمند ثبت‌کننده (اختیاری)" className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm" />
          <textarea value={evDesc} onChange={(e) => setEvDesc(e.target.value)} rows={3} required placeholder="مثلاً: برای شعبه تهران، خرید لوازم اداری به مبلغ ۲۵ میلیون تومان" className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm" />
          <input type="file" onChange={(e) => setFile(e.target.files?.[0] || null)} className="block w-full text-xs text-slate-600" />
          <button type="submit" className="w-full rounded-xl bg-teal-700 py-2.5 text-sm font-medium text-white hover:bg-teal-800">
            ارسال و ایجاد پرونده Pending
          </button>
        </form>

        <form onSubmit={submitMessageEvidence} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center gap-2 font-bold text-slate-900">
            <MessageSquarePlus className="h-4 w-4 text-teal-700" />
            ثبت پیام کانال مالی مجاز
          </div>
          <select value={msgSource} onChange={(e) => setMsgSource(e.target.value)} className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm">
            <option value="telegram">Telegram Business</option>
            <option value="whatsapp">WhatsApp Business</option>
            <option value="email">Email</option>
          </select>
          <textarea value={msgText} onChange={(e) => setMsgText(e.target.value)} rows={4} required placeholder="مثلاً: ۵۰۰ میلیون تومان بابت فاکتور شماره ۱۲۵۴ توسط شرکت آلفا پرداخت شد" className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm" />
          <button type="submit" className="w-full rounded-xl bg-slate-900 py-2.5 text-sm font-medium text-white hover:bg-slate-800">
            استخراج هوشمند با Gemini و ذخیره مدرک
          </button>
        </form>
      </div>

      <form onSubmit={submitBankCSV} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5">
        <div className="flex items-center gap-2 font-bold text-slate-900">
          <FileUp className="h-4 w-4 text-teal-700" />
          ایمپورت سریع فایل صورتحساب بانکی (CSV)
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <select value={selectedBankId} onChange={(e) => setSelectedBankId(e.target.value)} className="rounded-xl border border-slate-200 px-3 py-2 text-sm">
            {bankAccounts.length === 0 && <option value="">ابتدا از اطلاعات پایه حساب بانکی بسازید</option>}
            {bankAccounts.map((ba) => (
              <option key={ba.id} value={ba.id}>{ba.bank_name} - {ba.account_number}</option>
            ))}
          </select>
          <input type="file" accept=".csv" onChange={(e) => setCsvFile(e.target.files?.[0] || null)} className="text-xs text-slate-600" />
        </div>
        <button type="submit" disabled={!selectedBankId || !csvFile} className="rounded-xl bg-teal-700 px-6 py-2.5 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-50">
          آپلود و اجرای تطبیق خودکار
        </button>
      </form>

      {/* Evidence Inbox with manual OCR correction */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5">
        <h3 className="text-sm font-bold text-slate-900">صندوق شواهد دریافتی و اصلاح OCR ({evidenceList.length})</h3>
        <div className="mt-4 space-y-3">
          {evidenceList.map((ev) => (
            <div key={ev.id} className="rounded-xl border border-slate-100 bg-slate-50 p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="font-bold text-slate-900">{ev.title || ev.evidence_type}</span>{" "}
                  <span className="rounded bg-white px-2 py-0.5 text-teal-700">{ev.source}</span>
                  {ev.ai_model && <span className="mr-1 rounded bg-indigo-50 px-2 py-0.5 text-indigo-700">{ev.ai_model}</span>}
                </div>
                <div className="flex items-center gap-2">
                  <span className="font-bold">{formatIRR(ev.normalized_amount_irr)}</span>
                  <button
                    onClick={() => {
                      setEditingId(ev.id);
                      setEditAmount(String(ev.normalized_amount_irr || ""));
                      setEditNote("");
                    }}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-slate-700"
                  >
                    <Edit3 className="h-3 w-3" /> اصلاح مبلغ
                  </button>
                </div>
              </div>
              {ev.description && <p className="mt-1.5 text-slate-700">{ev.description}</p>}
              {ev.ocr_text && (
                <pre className="mt-2 whitespace-pre-wrap rounded bg-white p-2 text-[11px] text-slate-500">
                  متن خام OCR: {ev.ocr_text}
                </pre>
              )}
              {editingId === ev.id && (
                <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-200 pt-3">
                  <input type="number" value={editAmount} onChange={(e) => setEditAmount(e.target.value)} placeholder="مبلغ صحیح (ریال)" className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5" />
                  <input value={editNote} onChange={(e) => setEditNote(e.target.value)} placeholder="دلیل اصلاح..." className="flex-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5" />
                  <button onClick={() => saveCorrection(ev.id)} className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-white">
                    <Save className="h-3 w-3" /> ذخیره اصلاح
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
