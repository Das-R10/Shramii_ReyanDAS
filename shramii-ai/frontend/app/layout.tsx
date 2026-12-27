import type { Metadata } from "next";
import "./globals.css";
import { AppShell } from "@/components/AppShell";

export const metadata: Metadata = {
  title: "SHRAMII AI – Voice AI Repair Scheduling Dashboard",
  description: "Multi-agent LangGraph customer calling, Hindi/English detail extraction, technician scheduling, and RAG dashboard.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
