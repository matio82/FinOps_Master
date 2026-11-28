import type { Metadata } from "next";
import AppShell from "@/components/AppShell";
import "./globals.css";

export const metadata: Metadata = {
  title: "FinOps | لایه هوشمند عملیات مالی و حسابداری",
  description: "سیستم هوشمند جمع‌آوری شواهد مالی، تطبیق بانکی، کنترل مغایرت و زنجیره حسابرسی",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fa" dir="rtl">
      <body className="min-h-screen bg-slate-50 text-slate-900 antialiased">
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
