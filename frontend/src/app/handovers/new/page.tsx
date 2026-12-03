"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, RefreshCw } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select, Textarea } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import type { Shift } from "@/lib/types";

export default function NewHandoverPage() {
  const router = useRouter();
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [shiftId, setShiftId] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    api
      .listShifts()
      .then((list) => {
        setShifts(list);
        if (list.length > 0) setShiftId(list[0].id);
      })
      .catch((err) => setError(err.message));
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!shiftId) return;
    setSubmitting(true);
    setError(null);
    try {
      const handover = await api.createHandover(shiftId, notes || undefined);
      router.push(`/handovers/${handover.id}/upload`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create handover.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AppShell
      title="Create Shift Handover"
      subtitle="Start a new handover and automatically carry over unresolved issues from prior shifts"
    >
      <Card className="max-w-2xl">
        <CardHeader>
          <CardTitle>Shift Selection & Notes</CardTitle>
          <CardDescription>
            Unresolved issues from previous shifts will be carried over automatically without creating duplicates.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreate} className="space-y-4">
            {error && (
              <div className="rounded-md border border-red-200 bg-red-50 p-3 text-xs text-red-700">
                {error}
              </div>
            )}
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-slate-700" htmlFor="shift">
                Production Shift
              </label>
              <Select
                id="shift"
                value={shiftId}
                onChange={(e) => setShiftId(e.target.value)}
                required
              >
                {shifts.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} — {s.shift_date} ({s.start_time} to {s.end_time})
                  </option>
                ))}
              </Select>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-slate-700" htmlFor="notes">
                General Shift Summary Notes (Optional)
              </label>
              <Textarea
                id="notes"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Overall line throughput, staffing notes, or handover context..."
              />
            </div>

            <div className="flex items-center gap-2 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
              <RefreshCw className="h-4 w-4 shrink-0 text-slate-700" />
              <span>
                Any Open, Acknowledged, or In Progress issues from previous shifts will be linked to this handover automatically.
              </span>
            </div>

            <Button type="submit" disabled={submitting || !shiftId}>
              {submitting ? "Creating Handover..." : "Create & Continue to Multimodal Upload"}
              <ArrowRight className="h-4 w-4" />
            </Button>
          </form>
        </CardContent>
      </Card>
    </AppShell>
  );
}
