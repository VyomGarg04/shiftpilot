"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, CheckCircle2, Clock, RefreshCw } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { PriorityBadge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import type { ExtractedIssue, Handover, PendingAcknowledgement } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";

export default function IncomingShiftPage() {
  const [latestHandover, setLatestHandover] = useState<Handover | null>(null);
  const [issues, setIssues] = useState<ExtractedIssue[]>([]);
  const [pendingAcks, setPendingAcks] = useState<PendingAcknowledgement[]>([]);
  const [ackComments, setAckComments] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setError(null);
    try {
      const [acks, handover] = await Promise.all([
        api.listPendingAcknowledgements(),
        api.getLatestHandover().catch(() => null),
      ]);
      setPendingAcks(acks);
      setLatestHandover(handover);
      if (handover) {
        const list = await api.listHandoverIssues(handover.id);
        setIssues(list.filter((i) => i.status !== "Closed"));
      } else {
        const all = await api.listAllIssues();
        setIssues(all.filter((i) => i.status !== "Closed"));
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load incoming shift.");
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleAcknowledge = async (issueId: string) => {
    setError(null);
    try {
      await api.acknowledgeIssue(issueId, ackComments[issueId] || undefined);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Acknowledgement failed.");
    }
  };

  return (
    <AppShell
      title="Incoming Shift Dashboard"
      subtitle="Acknowledge Critical & High priority issues, assign technicians, and manage shift handoff"
    >
      {error && (
        <div className="mb-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {pendingAcks.length > 0 && (
        <Card className="mb-6 border-red-300 bg-red-50/40">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-red-800">
              <AlertTriangle className="h-5 w-5" />
              Pending Critical & High Acknowledgements ({pendingAcks.length})
            </CardTitle>
            <CardDescription className="text-red-700">
              Explicit incoming supervisor sign-off is required before these issues can be resolved.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {pendingAcks.map((ack) => (
              <div
                key={ack.id}
                className="flex flex-col gap-3 rounded-md border border-red-200 bg-white p-4 sm:flex-row sm:items-center sm:justify-between"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <Link
                      href={`/issues/${ack.issue_id}`}
                      className="font-mono text-xs font-semibold text-slate-900 underline"
                    >
                      {ack.issue_code}
                    </Link>
                    <PriorityBadge priority={ack.priority} />
                    <span className="text-xs text-slate-500">{ack.category}</span>
                  </div>
                  <div className="mt-1 font-medium text-slate-900">{ack.title}</div>
                  <div className="text-xs text-slate-500">
                    Asset: {ack.machine_asset_raw || "—"}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Input
                    placeholder="Acknowledgement note (optional)"
                    value={ackComments[ack.issue_id] || ""}
                    onChange={(e) =>
                      setAckComments({ ...ackComments, [ack.issue_id]: e.target.value })
                    }
                    className="w-56"
                  />
                  <Button size="sm" onClick={() => handleAcknowledge(ack.issue_id)}>
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Acknowledge
                  </Button>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle>
              {latestHandover?.shift
                ? `Latest Handover: ${latestHandover.shift.name} (${latestHandover.shift.shift_date})`
                : "Active Operational Issues"}
            </CardTitle>
            <CardDescription>
              {latestHandover
                ? `Submitted: ${formatDateTime(latestHandover.submitted_at)}`
                : "Showing all active issues across shifts."}
            </CardDescription>
          </div>
          {latestHandover && <StatusBadge status={latestHandover.status} />}
        </CardHeader>
        <CardContent className="space-y-3">
          {issues.length === 0 ? (
            <p className="py-6 text-center text-sm text-slate-500">
              No active issues in the latest handover.
            </p>
          ) : (
            issues.map((issue) => (
              <div
                key={issue.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-slate-200 p-4 hover:bg-slate-50"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-slate-700">
                      {issue.issue_code}
                    </span>
                    <PriorityBadge priority={issue.priority} />
                    <StatusBadge status={issue.status} />
                    {issue.is_carried_over && (
                      <span className="inline-flex items-center gap-1 rounded bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium text-amber-800">
                        <RefreshCw className="h-3 w-3" /> Carried Over ({issue.carried_over_count}x)
                      </span>
                    )}
                  </div>
                  <div className="font-medium text-slate-900">{issue.title}</div>
                  <div className="flex flex-wrap gap-4 text-xs text-slate-500">
                    <span>Asset: {issue.machine_asset_raw || "—"}</span>
                    <span>Category: {issue.category}</span>
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3 w-3" /> Unresolved: {issue.unresolved_hours.toFixed(1)}h
                    </span>
                  </div>
                </div>
                <Link href={`/issues/${issue.id}`}>
                  <Button size="sm" variant="outline">Manage Issue</Button>
                </Link>
              </div>
            ))
          )}
        </CardContent>
      </Card>
    </AppShell>
  );
}
