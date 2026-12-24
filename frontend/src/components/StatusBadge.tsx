import React from "react";
import clsx from "clsx";

const MAP: Record<string, string> = {
  resolved: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  accepted: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  APPROVED: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  ok: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  completed: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  passed: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  LOW: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  running: "bg-sky-500/15 text-sky-300 border-sky-500/40",
  pending: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  reverted: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  MEDIUM: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  failed: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  error: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  denied: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  REJECTED: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  reviewer_rejected: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  HIGH: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  cancelled: "bg-slate-500/20 text-slate-300 border-slate-500/40",
  SKIPPED: "bg-slate-500/20 text-slate-300 border-slate-500/40",
};

export const StatusBadge: React.FC<{ value: string; className?: string }> = ({ value, className }) => (
  <span
    className={clsx(
      "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium",
      MAP[value] || "bg-slate-500/20 text-slate-300 border-slate-500/40",
      className
    )}
  >
    {value}
  </span>
);

export const LoadingState: React.FC<{ label?: string }> = ({ label = "Loading..." }) => (
  <div className="flex items-center justify-center py-12 text-sm text-slate-400">
    <div className="mr-3 h-4 w-4 animate-spin rounded-full border-2 border-sky-400 border-t-transparent" />
    {label}
  </div>
);

export const ErrorState: React.FC<{ message: string }> = ({ message }) => (
  <div className="rounded-xl border border-rose-500/40 bg-rose-950/30 p-4 text-sm text-rose-200">
    {message}
  </div>
);
