"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { CheckCircle2, Clock, FileText, MessageSquare, UserCheck } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { PriorityBadge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { AuditLogEntry, ExtractedIssue } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";

const STATUS_OPTIONS = ["Open", "Acknowledged", "In Progress", "Resolved", "Closed"];

export default function IssueDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const [issue, setIssue] = useState<ExtractedIssue | null>(null);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [assignee, setAssignee] = useState("");
  const [commentText, setCommentText] = useState("");
  const [newStatus, setNewStatus] = useState("In Progress");
  const [resolutionNotes, setResolutionNotes] = useState("");
  const [error, setError] = useState<string | null>(null);

  const loadIssue = useCallback(async () => {
    try {
      const [iss, logs] = await Promise.all([
        api.getIssue(id),
        api.listAuditLogs(id),
      ]);
      setIssue(iss);
      setNewStatus(iss.status);
      setAuditLogs(logs);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load issue.");
    }
  }, [id]);

  useEffect(() => {
    loadIssue();
  }, [loadIssue]);

  const canIncomingAct =
    user?.role.name === "incoming_supervisor" || user?.role.name === "admin";

  const handleAcknowledge = async () => {
    setError(null);
    try {
      await api.acknowledgeIssue(id, "Acknowledged on issue detail view");
      loadIssue();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Acknowledgement failed.");
    }
  };

  const handleAssign = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!assignee.trim()) return;
    setError(null);
    try {
      await api.assignIssue(id, assignee);
      setAssignee("");
      loadIssue();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Assignment failed.");
    }
  };

  const handleComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!commentText.trim()) return;
    setError(null);
    try {
      await api.addComment(id, commentText);
      setCommentText("");
      loadIssue();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to post comment.");
    }
  };

  const handleStatusUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api.updateIssueStatus(id, {
        status: newStatus,
        resolution_notes:
          newStatus === "Resolved" || newStatus === "Closed"
            ? resolutionNotes
            : undefined,
        reason: `Status updated to ${newStatus}`,
      });
      setResolutionNotes("");
      loadIssue();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update status.");
    }
  };

  const hasPendingAck = issue?.acknowledgements.some((a) => a.status === "pending");

  return (
    <AppShell
      title={issue ? `${issue.issue_code}: ${issue.title}` : "Issue Details"}
      subtitle="Full provenance, technician assignment, comments, and immutable audit history"
    >
      {error && (
        <div className="mb-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {issue && (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-6 lg:col-span-2">
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-center gap-2">
                  <PriorityBadge priority={issue.priority} />
                  <StatusBadge status={issue.status} />
                  <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
                    {issue.category}
                  </span>
                  <span className="inline-flex items-center gap-1 text-xs text-slate-500">
                    <Clock className="h-3.5 w-3.5" />
                    Unresolved: {issue.unresolved_hours.toFixed(1)}h
                  </span>
                </div>
                <CardTitle className="pt-2">{issue.title}</CardTitle>
                <CardDescription>
                  Asset: {issue.machine_asset_raw || "Unassigned"} · Batch:{" "}
                  {issue.production_batch || "—"} · Carried Over: {issue.carried_over_count}x
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <p className="whitespace-pre-wrap text-sm text-slate-800">
                  {issue.description}
                </p>
                {issue.resolution_notes && (
                  <div className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">
                    <strong>Resolution Notes:</strong> {issue.resolution_notes}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <FileText className="h-4 w-4" />
                  Original Source References ({issue.sources.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2.5">
                {issue.sources.map((src) => (
                  <div
                    key={src.id}
                    className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs"
                  >
                    <div className="font-semibold text-slate-800">
                      [{src.source_type}] {src.source_reference}
                    </div>
                    {src.raw_excerpt && (
                      <p className="mt-1 text-slate-600">&ldquo;{src.raw_excerpt}&rdquo;</p>
                    )}
                  </div>
                ))}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <MessageSquare className="h-4 w-4" />
                  Comments & Progress Updates ({issue.comments.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  {issue.comments.map((c) => (
                    <div key={c.id} className="rounded-md border border-slate-200 p-3 text-sm">
                      <p className="text-slate-800">{c.comment}</p>
                      <p className="mt-1 text-[11px] text-slate-400">
                        {formatDateTime(c.created_at)}
                      </p>
                    </div>
                  ))}
                </div>
                <form onSubmit={handleComment} className="flex gap-2">
                  <Input
                    placeholder="Add progress update or inspection note..."
                    value={commentText}
                    onChange={(e) => setCommentText(e.target.value)}
                    required
                  />
                  <Button type="submit" variant="outline">Post</Button>
                </form>
              </CardContent>
            </Card>
          </div>

          <div className="space-y-6">
            {canIncomingAct && (
              <Card>
                <CardHeader>
                  <CardTitle>Supervisor Actions</CardTitle>
                </CardHeader>
                <CardContent className="space-y-5">
                  {hasPendingAck && (
                    <Button className="w-full" onClick={handleAcknowledge}>
                      <CheckCircle2 className="h-4 w-4" />
                      Acknowledge Issue
                    </Button>
                  )}

                  <form onSubmit={handleAssign} className="space-y-2">
                    <label className="text-xs font-medium text-slate-700">
                      Assign Technician
                    </label>
                    <div className="flex gap-2">
                      <Input
                        placeholder="Technician name"
                        value={assignee}
                        onChange={(e) => setAssignee(e.target.value)}
                        required
                      />
                      <Button type="submit" size="sm" variant="outline">
                        <UserCheck className="h-3.5 w-3.5" />
                        Assign
                      </Button>
                    </div>
                    {issue.assignments.filter((a) => a.is_active).map((a) => (
                      <p key={a.id} className="text-xs text-slate-500">
                        Active owner: <strong>{a.assigned_to_name}</strong>
                      </p>
                    ))}
                  </form>

                  <form onSubmit={handleStatusUpdate} className="space-y-2 border-t border-slate-200 pt-4">
                    <label className="text-xs font-medium text-slate-700">
                      Update Status
                    </label>
                    <Select
                      value={newStatus}
                      onChange={(e) => setNewStatus(e.target.value)}
                    >
                      {STATUS_OPTIONS.map((s) => (
                        <option key={s} value={s}>{s}</option>
                      ))}
                    </Select>
                    {(newStatus === "Resolved" || newStatus === "Closed") && (
                      <Textarea
                        placeholder="Required explanation for resolving/closing..."
                        value={resolutionNotes}
                        onChange={(e) => setResolutionNotes(e.target.value)}
                        required
                      />
                    )}
                    <Button type="submit" className="w-full" variant="outline">
                      Save Status
                    </Button>
                  </form>
                </CardContent>
              </Card>
            )}

            <Card>
              <CardHeader>
                <CardTitle>Audit Activity Trail</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2.5">
                {auditLogs.map((log) => (
                  <div key={log.id} className="border-l-2 border-slate-300 pl-3 text-xs">
                    <div className="font-semibold text-slate-800">{log.action}</div>
                    <div className="text-slate-500">
                      By {log.user_name} · {formatDateTime(log.created_at)}
                    </div>
                  </div>
                ))}
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </AppShell>
  );
}
