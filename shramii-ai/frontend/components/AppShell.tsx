"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Calendar,
  FlaskConical,
  LayoutDashboard,
  Menu,
  PhoneCall,
  Sparkles,
  UserCheck,
  X,
} from "lucide-react";
import { clsx } from "clsx";
import { apiFetch } from "@/lib/api";
import { SystemHealth } from "@/types/shramii";

const PRIMARY_NAV = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/campaigns", label: "Calling Campaign", icon: PhoneCall },
  { href: "/appointments", label: "Appointments", icon: Calendar },
  { href: "/handoffs", label: "Human Review", icon: UserCheck },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [health, setHealth] = useState<SystemHealth | null>(null);

  useEffect(() => {
    apiFetch<SystemHealth>("/api/health")
      .then(setHealth)
      .catch(() => setHealth(null));
  }, [pathname]);

  const activeTitle =
    PRIMARY_NAV.find((n) =>
      n.href === "/" ? pathname === "/" : pathname.startsWith(n.href)
    )?.label ||
    (pathname.startsWith("/developer-demo") ? "Developer Demo" : "SHRAMII AI");

  const sidebarContent = (
    <div className="flex h-full flex-col bg-[#0B132B] text-slate-200">
      <div className="flex items-center justify-between border-b border-slate-800/80 px-5 py-5">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-600 text-white shadow-sm">
            <Sparkles className="h-4 w-4" />
          </div>
          <div>
            <div className="text-sm font-bold tracking-wide text-white">SHRAMII AI</div>
            <div className="text-[11px] text-slate-400">Repair Call Automation</div>
          </div>
        </div>
        <button
          onClick={() => setMobileOpen(false)}
          className="rounded p-1 text-slate-400 hover:text-white lg:hidden"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav className="flex-1 space-y-1 px-3 py-5">
        {PRIMARY_NAV.map((item) => {
          const Icon = item.icon;
          const active =
            item.href === "/"
              ? pathname === "/"
              : pathname.startsWith(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setMobileOpen(false)}
              className={clsx(
                "flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-colors",
                active
                  ? "bg-blue-600 text-white shadow-sm"
                  : "text-slate-300 hover:bg-[#1C294E] hover:text-white"
              )}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-slate-800/80 p-3 space-y-2">
        <Link
          href="/developer-demo"
          onClick={() => setMobileOpen(false)}
          className={clsx(
            "flex items-center justify-between rounded-lg px-3 py-2 text-xs font-medium transition-colors",
            pathname.startsWith("/developer-demo")
              ? "bg-[#1C294E] text-white"
              : "text-slate-400 hover:bg-[#111C3A] hover:text-slate-200"
          )}
        >
          <span className="flex items-center gap-2">
            <FlaskConical className="h-3.5 w-3.5" />
            Developer Demo
          </span>
          <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
            8 Tests & RAG
          </span>
        </Link>

        <div className="px-3 py-1 text-[11px] text-slate-400 flex items-center justify-between">
          <span>{health?.demo_mode ? "DEMO MODE" : "LLM LIVE"}</span>
          <span className="inline-block h-2 w-2 rounded-full bg-emerald-400" />
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#F8FAFC] lg:flex">
      <aside className="hidden lg:block lg:w-64 lg:shrink-0 lg:sticky lg:top-0 lg:h-screen">
        {sidebarContent}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-64 shrink-0">{sidebarContent}</div>
          <div
            className="flex-1 bg-slate-900/50"
            onClick={() => setMobileOpen(false)}
          />
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center justify-between border-b border-slate-200 bg-white/95 px-4 py-3.5 backdrop-blur lg:px-8">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-slate-200 p-1.5 text-slate-600 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div>
              <h1 className="text-sm font-semibold text-slate-900">{activeTitle}</h1>
              <p className="text-[11px] text-slate-500">
                SHRAMII AI · Automated repair confirmations, detail collection & technician scheduling
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 text-xs">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-blue-50 px-3 py-1 font-medium text-blue-700">
              {health?.demo_mode ? "DEMO MODE · Simulated Calls" : `LLM: ${health?.llm_model}`}
            </span>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-8 max-w-7xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
