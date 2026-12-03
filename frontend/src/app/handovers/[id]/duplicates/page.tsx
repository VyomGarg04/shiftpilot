"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowRight, Check, GitMerge, Search, X } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { PriorityBadge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, ApiError } from "@/lib/api";
import type { DuplicateSuggestion } from "@/lib/types";

export default function DuplicateReviewPage() {
  const { id } = useParams<{ id: string }>();
  const [suggestions, setSuggestions] = useState<DuplicateSuggestion[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadSuggestions = useCallback(() => {
    api
      .listDuplicates(id)
      .then(setSuggestions)
      .catch((err) => setError(err.message));
  }, [id]);

  useEffect(() => {
    loadSuggestions();
  }, [loadSuggestions]);

  const handleDetect = async () => {
    setRunning(true);
    setError(null);
    try {
      const res = await api.detectDuplicates(id);
      setSuggestions(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Duplicate detection failed.");
    } finally {
      setRunning(false);
    }
  };

  const handleConfirm = async (suggestionId: string) => {
    setError(null);
    try {
      await api.confirmDuplicate(suggestionId);
      loadSuggestions();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Merge failed.");
    }
  };

  const handleReject = async (suggestionId: string) => {
    setError(null);
    try {
      await api.rejectDuplicate(suggestionId);
      loadSuggestions();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Rejection failed.");
    }
  };

  return (
    <AppShell
      title="Duplicate Detection Review"
      subtitle="Identify related reports across voice, logbook, and CSV sources and merge without losing evidence"
    >
      {error && (
        <div className="mb-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <Button onClick={handleDetect} disabled={running}>
          <Search className="h-4 w-4" />
          {running ? "Scanning Handover..." : "Run Duplicate Detection"}
        </Button>
        <div className="flex gap-2">
          <Link href={`/handovers/${id}/review`}>
            <Button variant="outline">Back to Issues</Button>
          </Link>
          <Link href={`/handovers/${id}/summary`}>
            <Button>
              Handover Summary & Submit
              <ArrowRight className="h-4 w-4" />
            </Button>
          </Link>
        </div>
      </div>

      {suggestions.length === 0 ? (
        <Card>
          <CardContent className="py-10 text-center text-sm text-slate-500">
            No duplicate suggestions found yet. Click &ldquo;Run Duplicate Detection&rdquo; to scan issues in this handover.
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {suggestions.map((sug) => (
            <Card key={sug.id}>
              <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="flex items-center gap-2">
                    <GitMerge className="h-4 w-4 text-slate-700" />
                    Similarity Score: {Math.round(sug.similarity_score * 100)}%
                  </CardTitle>
                  <CardDescription>
                    Asset Match: {String(sug.match_reasons.asset_match)} · Category Match:{" "}
                    {String(sug.match_reasons.category_match)} · Text Sim:{" "}
                    {Math.round(Number(sug.match_reasons.text_similarity || 0) * 100)}%
                  </CardDescription>
                </div>
                <StatusBadge status={sug.status} />
              </CardHeader>
              <CardContent>
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="rounded-md border border-slate-200 bg-slate-50 p-3.5">
                    <div className="mb-1 flex items-center gap-2 text-xs font-semibold text-slate-600">
                      <span>PRIMARY: {sug.primary_issue?.issue_code}</span>
                      {sug.primary_issue && <PriorityBadge priority={sug.primary_issue.priority} />}
                    </div>
                    <div className="font-medium text-slate-900">{sug.primary_issue?.title}</div>
                    <p className="mt-1 text-xs text-slate-600">{sug.primary_issue?.description}</p>
                  </div>
                  <div className="rounded-md border border-slate-200 bg-slate-50 p-3.5">
                    <div className="mb-1 flex items-center gap-2 text-xs font-semibold text-slate-600">
                      <span>CANDIDATE DUPLICATE: {sug.duplicate_issue?.issue_code}</span>
                      {sug.duplicate_issue && <PriorityBadge priority={sug.duplicate_issue.priority} />}
                    </div>
                    <div className="font-medium text-slate-900">{sug.duplicate_issue?.title}</div>
                    <p className="mt-1 text-xs text-slate-600">{sug.duplicate_issue?.description}</p>
                  </div>
                </div>

                {sug.status === "pending" && (
                  <div className="mt-4 flex flex-wrap gap-2">
                    <Button size="sm" onClick={() => handleConfirm(sug.id)}>
                      <Check className="h-3.5 w-3.5" />
                      Confirm & Merge Sources
                    </Button>
                    <Button size="sm" variant="outline" onClick={() => handleReject(sug.id)}>
                      <X className="h-3.5 w-3.5" />
                      Reject (Keep Separate)
                    </Button>
                  </div>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </AppShell>
  );
}
