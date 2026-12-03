"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, ArrowRight, CheckCircle2, Clock, FilePlus2, RefreshCw } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { PriorityBadge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { AnalyticsSummary, ExtractedIssue, Handover, PendingAcknowledgement } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";

export default function DashboardPage() {
  const { user } = useAuth();
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [handovers, setHandovers] = useState<Handover[]>([]);
  const [issues, setIssues] = useState<ExtractedIssue[]>([]);
  const [pendingAcks, setPendingAcks] = useState<PendingAcknowledgement[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    Promise.all([
      api.getAnalyticsSummary(),
      api.listHandovers(),
      api.listAllIssues(),
      api.listPendingAcknowledgements(),
    ])
      .then(([sum, hList, iList, acks]) => {
        setSummary(sum);
        setHandovers(hList.slice(0, 5));
        setIssues(
          iList.filter((i) => i.status !== "Closed").slice(0, 10)
        );
        setPendingAcks(acks);
      })
      .catch((err) => setError(err.message || "Failed to load dashboard."));
  }, [user]);

  const kpis = summary?.kpis;

  return (
    <AppShell
      title="Operations Dashboard"
      subtitle="Real-time shift handover status, open incidents, and carry-over tracking"
    >
      {error && (
        <div className="mb-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {pendingAcks.length > 0 && (
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-300 bg-amber-50 p-4">
          <div className="flex items-center gap-3">
            <AlertTriangle className="h-5 w-5 shrink-0 text-amber-700" />
            <div>
              <p className="text-sm font-semibold text-amber-900">
                {pendingAcks.length} Critical / High Issue(s) Pending Supervisor Acknowledgement
              </p>
              <p className="text-xs text-amber-800">
                Incoming supervisor sign-off is required before resolution.
              </p>
            </div>
          </div>
          <Link href="/incoming">
            <Button size="sm" variant="outline">
              Review & Acknowledge
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </Link>
        </div>
      )}

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-6">
        <KpiCard label="Total Issues" value={kpis?.total_issues ?? 0} />
        <KpiCard label="Open Issues" value={kpis?.open_issues ?? 0} tone="amber" />
        <KpiCard label="Critical" value={kpis?.critical_issues ?? 0} tone="red" />
        <KpiCard label="Carried Over" value={kpis?.carried_over_issues ?? 0} tone="amber" />
        <KpiCard label="Pending Acks" value={kpis?.pending_acknowledgements ?? 0} tone="red" />
        <KpiCard label="Resolved" value={kpis?.resolved_issues ?? 0} tone="green" />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Active Operational Issues</CardTitle>
            {(user?.role.name === "outgoing_supervisor" || user?.role.name === "admin") && (
              <Link href="/handovers/new">
                <Button size="sm">
                  <FilePlus2 className="h-3.5 w-3.5" />
                  New Handover
                </Button>
              </Link>
            )}
          </CardHeader>
          <CardContent>
            {issues.length === 0 ? (
              <div className="py-8 text-center text-sm text-slate-500">
                No active issues recorded yet.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="py-2 pr-3">Code</th>
                      <th className="py-2 pr-3">Issue</th>
                      <th className="py-2 pr-3">Asset</th>
                      <th className="py-2 pr-3">Priority</th>
                      <th className="py-2 pr-3">Status</th>
                      <th className="py-2">Age</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {issues.map((issue) => (
                      <tr key={issue.id} className="hover:bg-slate-50">
                        <td className="py-2.5 pr-3 font-mono text-xs font-medium">
                          <Link
                            href={`/issues/${issue.id}`}
                            className="text-slate-900 underline"
                          >
                            {issue.issue_code}
                          </Link>
                        </td>
                        <td className="py-2.5 pr-3">
                          <div className="font-medium text-slate-900">{issue.title}</div>
                          <div className="text-xs text-slate-500">
                            {issue.category}
                            {issue.is_carried_over && (
                              <span className="ml-2 inline-flex items-center gap-0.5 text-amber-700 font-medium">
                                <RefreshCw className="h-3 w-3" /> Carried over ({issue.carried_over_count}x)
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="py-2.5 pr-3 font-mono text-xs text-slate-700">
                          {issue.machine_asset_raw || "—"}
                        </td>
                        <td className="py-2.5 pr-3">
                          <PriorityBadge priority={issue.priority} />
                        </td>
                        <td className="py-2.5 pr-3">
                          <StatusBadge status={issue.status} />
                        </td>
                        <td className="py-2.5 text-xs text-slate-600">
                          <span className="inline-flex items-center gap-1">
                            <Clock className="h-3 w-3" />
                            {issue.unresolved_hours.toFixed(1)}h
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Recent Shift Handovers</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {handovers.length === 0 ? (
              <p className="text-sm text-slate-500">No handovers created yet.</p>
            ) : (
              handovers.map((h) => (
                <div
                  key={h.id}
                  className="rounded-md border border-slate-200 p-3 hover:bg-slate-50"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-medium text-slate-900">
                      {h.shift ? `${h.shift.name} (${h.shift.shift_date})` : "Shift Handover"}
                    </span>
                    <StatusBadge status={h.status} />
                  </div>
                  <div className="mt-1 text-xs text-slate-500">
                    Updated: {formatDateTime(h.updated_at)}
                  </div>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {h.status === "draft" || h.status === "in_review" ? (
                      <>
                        <Link href={`/handovers/${h.id}/upload`}>
                          <Button size="sm" variant="outline">
                            Upload / Process
                          </Button>
                        </Link>
                        <Link href={`/handovers/${h.id}/review`}>
                          <Button size="sm" variant="outline">
                            Review Issues
                          </Button>
                        </Link>
                      </>
                    ) : (
                      <Link href={`/handovers/${h.id}/summary`}>
                        <Button size="sm" variant="outline">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          View Summary
                        </Button>
                      </Link>
                    )}
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}

function KpiCard({
  label,
  value,
  tone = "neutral",
}: {
  label: string;
  value: number;
  tone?: "neutral" | "red" | "amber" | "green";
}) {
  const accent: Record<string, string> = {
    neutral: "text-slate-900",
    red: "text-red-700",
    amber: "text-amber-700",
    green: "text-emerald-700",
  };
  return (
    <Card>
      <CardContent className="p-4">
        <div className="text-xs font-medium text-slate-500">{label}</div>
        <div className={`mt-1 text-2xl font-bold ${accent[tone]}`}>{value}</div>
      </CardContent>
    </Card>
  );
}
