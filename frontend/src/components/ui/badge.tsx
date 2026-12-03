import * as React from "react";
import { cn } from "@/lib/utils";

export function Badge({
  className,
  children,
}: {
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium",
        className
      )}
    >
      {children}
    </span>
  );
}

export function PriorityBadge({ priority }: { priority: string }) {
  const styles: Record<string, string> = {
    Critical: "border-red-200 bg-red-50 text-red-700",
    High: "border-amber-200 bg-amber-50 text-amber-800",
    Medium: "border-sky-200 bg-sky-50 text-sky-700",
    Low: "border-slate-200 bg-slate-100 text-slate-700",
  };
  return (
    <Badge className={styles[priority] || styles.Low}>{priority}</Badge>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    Open: "border-amber-200 bg-amber-50 text-amber-800",
    Acknowledged: "border-sky-200 bg-sky-50 text-sky-700",
    "In Progress": "border-indigo-200 bg-indigo-50 text-indigo-700",
    Resolved: "border-emerald-200 bg-emerald-50 text-emerald-700",
    Closed: "border-slate-200 bg-slate-100 text-slate-600",
    submitted: "border-sky-200 bg-sky-50 text-sky-700",
    acknowledged: "border-emerald-200 bg-emerald-50 text-emerald-700",
    in_review: "border-amber-200 bg-amber-50 text-amber-800",
    draft: "border-slate-200 bg-slate-100 text-slate-700",
  };
  return (
    <Badge className={styles[status] || "border-slate-200 bg-slate-100 text-slate-700"}>
      {status}
    </Badge>
  );
}
