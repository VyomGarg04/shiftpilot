"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { CheckCircle2, Send } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { PriorityBadge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { ExtractedIssue, Handover } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";

export default function HandoverSummaryPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { user } = useAuth();
  const [handover, setHandover] = useState<Handover | null>(null);
  const [issues, setIssues] = useState<ExtractedIssue[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(() => {
    Promise.all([api.getHandover(id), api.listHandoverIssues(id)])
      .then(([h, list]) => {
        setHandover(h);
        setIssues(list.filter((i) => i.status !== "Closed"));
      })
      .catch((err) => setError(err.message));
  }, [id]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleSubmitHandover = async () => {
    setSubmitting(true);
    setError(null);
    try {
      await api.submitHandover(id);
      loadData();
      router.refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to submit handover.");
    } finally {
      setSubmitting(false);
    }
  };

  const canSubmit =
    (user?.role.name === "outgoing_supervisor" || user?.role.name === "admin") &&
    handover &&
    (handover.status === "draft" || handover.status === "in_review");

  return (
    <AppShell
      title="Handover Summary"
      subtitle="Final verification before transferring shift responsibility to the incoming supervisor"
    >
      {error && (
        <div className="mb-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {handover && (
        <Card className="mb-6">
          <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle>
                {handover.shift
                  ? `${handover.shift.name} Shift — ${handover.shift.shift_date}`
                  : "Shift Handover"}
              </CardTitle>
              <CardDescription>
                Submitted: {formatDateTime(handover.submitted_at)} · Active Issues: {issues.length}
              </CardDescription>
            </div>
            <div className="flex items-center gap-3">
              <StatusBadge status={handover.status} />
              {canSubmit && (
                <Button onClick={handleSubmitHandover} disabled={submitting}>
                  <Send className="h-4 w-4" />
                  {submitting ? "Submitting..." : "Submit & Finalize Handover"}
                </Button>
              )}
              {handover.status === "submitted" && (
                <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-700">
                  <CheckCircle2 className="h-4 w-4" /> Submitted for Incoming Review
                </span>
              )}
            </div>
          </CardHeader>
          {handover.notes && (
            <CardContent>
              <p className="rounded bg-slate-50 p-3 text-sm text-slate-700 border border-slate-100">
                {handover.notes}
              </p>
            </CardContent>
          )}
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Consolidated Shift Issues ({issues.length})</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {issues.map((issue) => (
            <div
              key={issue.id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-slate-200 p-3.5"
            >
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    href={`/issues/${issue.id}`}
                    className="font-mono text-xs font-semibold text-slate-900 underline"
                  >
                    {issue.issue_code}
                  </Link>
                  <PriorityBadge priority={issue.priority} />
                  <StatusBadge status={issue.status} />
                  {issue.is_carried_over && (
                    <span className="rounded bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium text-amber-800">
                      Carried Over ({issue.carried_over_count}x)
                    </span>
                  )}
                </div>
                <div className="mt-1 text-sm font-medium text-slate-900">{issue.title}</div>
                <div className="text-xs text-slate-500">
                  Asset: {issue.machine_asset_raw || "—"} · Category: {issue.category} · Sources:{" "}
                  {issue.sources.length}
                </div>
              </div>
              <Link href={`/issues/${issue.id}`}>
                <Button size="sm" variant="outline">Inspect</Button>
              </Link>
            </div>
          ))}
        </CardContent>
      </Card>
    </AppShell>
  );
}
