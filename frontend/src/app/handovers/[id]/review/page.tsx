"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { AlertCircle, ArrowRight, Check, Plus, Save } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { PriorityBadge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import type { ExtractedIssue } from "@/lib/types";

const CATEGORIES = [
  "Safety",
  "Quality Hold",
  "Breakdown",
  "Maintenance",
  "Production Delay",
  "Schedule Change",
  "Other",
];

export default function ExtractedIssuesReviewPage() {
  const { id } = useParams<{ id: string }>();
  const [issues, setIssues] = useState<ExtractedIssue[]>([]);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editForm, setEditForm] = useState<{
    title: string;
    description: string;
    machine_asset_raw: string;
    category: string;
    production_batch: string;
  }>({ title: "", description: "", machine_asset_raw: "", category: "Other", production_batch: "" });

  const [newForm, setNewForm] = useState({
    title: "",
    description: "",
    machine_asset_raw: "",
    category: "Maintenance",
    production_batch: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const loadIssues = useCallback(() => {
    api
      .listHandoverIssues(id)
      .then(setIssues)
      .catch((err) => setError(err.message));
  }, [id]);

  useEffect(() => {
    loadIssues();
  }, [loadIssues]);

  const startEdit = (issue: ExtractedIssue) => {
    setEditingId(issue.id);
    setEditForm({
      title: issue.title,
      description: issue.description,
      machine_asset_raw: issue.machine_asset_raw || "",
      category: issue.category,
      production_batch: issue.production_batch || "",
    });
  };

  const saveEdit = async (issueId: string, markVerified: boolean) => {
    setSaving(true);
    setError(null);
    try {
      await api.updateIssue(issueId, {
        ...editForm,
        mark_verified: markVerified,
      });
      setEditingId(null);
      loadIssues();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save changes.");
    } finally {
      setSaving(false);
    }
  };

  const handleManualCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await api.createManualIssue(id, {
        ...newForm,
        machine_asset_raw: newForm.machine_asset_raw || undefined,
        production_batch: newForm.production_batch || undefined,
      });
      setNewForm({
        title: "",
        description: "",
        machine_asset_raw: "",
        category: "Maintenance",
        production_batch: "",
      });
      loadIssues();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add issue.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <AppShell
      title="Extracted Issues Review"
      subtitle="Verify uncertain fields, correct extraction errors, and review deterministic priority assignments"
    >
      {error && (
        <div className="mb-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="text-sm text-slate-600">
          Total issues in handover: <span className="font-semibold text-slate-900">{issues.length}</span>
        </div>
        <div className="flex gap-2">
          <Link href={`/handovers/${id}/upload`}>
            <Button variant="outline">Back to Uploads</Button>
          </Link>
          <Link href={`/handovers/${id}/duplicates`}>
            <Button>
              Duplicate Detection Review
              <ArrowRight className="h-4 w-4" />
            </Button>
          </Link>
        </div>
      </div>

      <div className="space-y-4">
        {issues.map((issue) => (
          <Card key={issue.id}>
            <CardContent className="p-5">
              {editingId === issue.id ? (
                <div className="space-y-3">
                  <div className="grid gap-3 sm:grid-cols-2">
                    <Input
                      value={editForm.title}
                      onChange={(e) => setEditForm({ ...editForm, title: e.target.value })}
                      placeholder="Issue title"
                    />
                    <Select
                      value={editForm.category}
                      onChange={(e) => setEditForm({ ...editForm, category: e.target.value })}
                    >
                      {CATEGORIES.map((c) => (
                        <option key={c} value={c}>{c}</option>
                      ))}
                    </Select>
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <Input
                      value={editForm.machine_asset_raw}
                      onChange={(e) =>
                        setEditForm({ ...editForm, machine_asset_raw: e.target.value })
                      }
                      placeholder="Machine / Asset ID (e.g. P-04)"
                    />
                    <Input
                      value={editForm.production_batch}
                      onChange={(e) =>
                        setEditForm({ ...editForm, production_batch: e.target.value })
                      }
                      placeholder="Production Batch (optional)"
                    />
                  </div>
                  <Textarea
                    value={editForm.description}
                    onChange={(e) =>
                      setEditForm({ ...editForm, description: e.target.value })
                    }
                  />
                  <div className="flex flex-wrap gap-2">
                    <Button size="sm" onClick={() => saveEdit(issue.id, true)} disabled={saving}>
                      <Check className="h-3.5 w-3.5" />
                      Save & Verify
                    </Button>
                    <Button size="sm" variant="outline" onClick={() => saveEdit(issue.id, false)} disabled={saving}>
                      <Save className="h-3.5 w-3.5" />
                      Save Only
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setEditingId(null)}>
                      Cancel
                    </Button>
                  </div>
                </div>
              ) : (
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-slate-600">
                        {issue.issue_code}
                      </span>
                      <PriorityBadge priority={issue.priority} />
                      <StatusBadge status={issue.status} />
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-700">
                        {issue.category}
                      </span>
                      {issue.is_uncertain && (
                        <span className="inline-flex items-center gap-1 rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800">
                          <AlertCircle className="h-3 w-3" />
                          Verify ({issue.uncertain_fields?.join(", ") || "low confidence"})
                        </span>
                      )}
                    </div>
                    <h3 className="text-base font-semibold text-slate-900">{issue.title}</h3>
                    <p className="text-sm text-slate-700">{issue.description}</p>
                    <div className="flex flex-wrap gap-4 text-xs text-slate-500">
                      <span>Asset: <strong>{issue.machine_asset_raw || "Unassigned"}</strong></span>
                      <span>Batch: <strong>{issue.production_batch || "—"}</strong></span>
                      <span>Confidence: <strong>{Math.round(issue.confidence_score * 100)}%</strong></span>
                      <span>Sources: <strong>{issue.sources.length}</strong></span>
                    </div>
                  </div>
                  <div className="flex shrink-0 gap-2">
                    <Button size="sm" variant="outline" onClick={() => startEdit(issue)}>
                      Edit / Verify
                    </Button>
                    <Link href={`/issues/${issue.id}`}>
                      <Button size="sm" variant="ghost">Details</Button>
                    </Link>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        ))}
      </div>

      <Card className="mt-6">
        <CardHeader>
          <CardTitle>Add Manual Issue</CardTitle>
          <CardDescription>
            Record any additional issue not captured by uploaded files.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleManualCreate} className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-3">
              <Input
                required
                placeholder="Issue title"
                value={newForm.title}
                onChange={(e) => setNewForm({ ...newForm, title: e.target.value })}
              />
              <Select
                value={newForm.category}
                onChange={(e) => setNewForm({ ...newForm, category: e.target.value })}
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </Select>
              <Input
                placeholder="Machine Asset (e.g. P-04)"
                value={newForm.machine_asset_raw}
                onChange={(e) => setNewForm({ ...newForm, machine_asset_raw: e.target.value })}
              />
            </div>
            <Textarea
              required
              placeholder="Detailed operational description..."
              value={newForm.description}
              onChange={(e) => setNewForm({ ...newForm, description: e.target.value })}
            />
            <Button type="submit" variant="outline" disabled={saving}>
              <Plus className="h-4 w-4" />
              Add Issue
            </Button>
          </form>
        </CardContent>
      </Card>
    </AppShell>
  );
}
