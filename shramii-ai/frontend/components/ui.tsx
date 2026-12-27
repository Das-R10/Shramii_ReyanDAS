import React from "react";
import { clsx } from "clsx";

export function Card({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={clsx(
        "rounded-xl border border-slate-200 bg-white shadow-sm",
        className
      )}
    >
      {children}
    </div>
  );
}

export function CardHeader({
  title,
  subtitle,
  action,
}: {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 px-5 py-4">
      <div>
        <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
        {subtitle && <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

export function CardBody({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return <div className={clsx("p-5", className)}>{children}</div>;
}

const BADGE_VARIANTS: Record<string, string> = {
  CONFIRMED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  RESCHEDULED: "bg-blue-50 text-blue-700 border-blue-200",
  ASSIGNED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  ALLOCATED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  PASS: "bg-emerald-50 text-emerald-700 border-emerald-200",
  RESOLVED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  APPROVED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  PENDING: "bg-amber-50 text-amber-700 border-amber-200",
  WAITING: "bg-amber-50 text-amber-700 border-amber-200",
  NEEDS_RESCHEDULE: "bg-amber-50 text-amber-700 border-amber-200",
  OPEN: "bg-amber-50 text-amber-700 border-amber-200",
  NO_ANSWER: "bg-slate-100 text-slate-700 border-slate-200",
  CANCELLED: "bg-slate-100 text-slate-600 border-slate-200",
  REJECTED: "bg-slate-100 text-slate-600 border-slate-200",
  URGENT_ESCALATED: "bg-rose-50 text-rose-700 border-rose-200",
  urgent: "bg-rose-50 text-rose-700 border-rose-200",
  FAIL: "bg-rose-50 text-rose-700 border-rose-200",
  HUMAN_HANDOFF: "bg-purple-50 text-purple-700 border-purple-200",
  DO_NOT_CALL: "bg-rose-50 text-rose-700 border-rose-200",
};

export function StatusBadge({ value }: { value: string }) {
  const cls =
    BADGE_VARIANTS[value] ||
    "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span
      className={clsx(
        "inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-medium whitespace-nowrap",
        cls
      )}
    >
      {value}
    </span>
  );
}

export function Button({
  children,
  variant = "primary",
  size = "md",
  className,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "danger" | "ghost";
  size?: "sm" | "md";
}) {
  const variants = {
    primary: "bg-blue-600 text-white hover:bg-blue-700 disabled:bg-blue-300",
    secondary: "bg-white text-slate-700 border border-slate-300 hover:bg-slate-50 disabled:opacity-50",
    danger: "bg-rose-600 text-white hover:bg-rose-700 disabled:bg-rose-300",
    ghost: "text-slate-600 hover:bg-slate-100",
  };
  const sizes = {
    sm: "px-2.5 py-1.5 text-xs",
    md: "px-3.5 py-2 text-sm",
  };
  return (
    <button
      {...props}
      className={clsx(
        "inline-flex items-center justify-center gap-1.5 rounded-lg font-medium transition-colors cursor-pointer disabled:cursor-not-allowed",
        variants[variant],
        sizes[size],
        className
      )}
    >
      {children}
    </button>
  );
}
