"use client";

import React, { useEffect, useState } from "react";
import { Save } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const PRIORITIES = ["Critical", "High", "Medium", "Low"];

export default function SettingsPage() {
  const { user } = useAuth();
  const [rules, setRules] = useState<Record<string, string>>({});
  const [dupConfig, setDupConfig] = useState({
    time_window_hours: 12,
    min_similarity_threshold: 0.45,
    use_ai_semantic_similarity: true,
  });
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const isAdmin = user?.role.name === "admin";

  useEffect(() => {
    if (!user) return;
    api
      .getSettings()
      .then((res) => {
        setRules(res.priority_rules);
        setDupConfig(res.duplicate_config);
      })
      .catch((err) => setError(err.message));
  }, [user]);

  const handleSaveRules = async () => {
    setError(null);
    setMessage(null);
    try {
      const res = await api.updatePriorityRules(rules);
      setRules(res.priority_rules);
      setMessage("Priority rules saved.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save priority rules.");
    }
  };

  const handleSaveDup = async () => {
    setError(null);
    setMessage(null);
    try {
      await api.updateDuplicateConfig(dupConfig);
      setMessage("Duplicate detection configuration saved.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save duplicate config.");
    }
  };

  return (
    <AppShell
      title="System Settings"
      subtitle="Configure deterministic priority rules and duplicate detection thresholds"
    >
      {error && (
        <div className="mb-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}
      {message && (
        <div className="mb-4 rounded-md border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">
          {message}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Deterministic Priority Rules</CardTitle>
            <CardDescription>
              Safety issues are locked to Critical and cannot be downgraded by AI or configuration.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {Object.entries(rules).map(([cat, prio]) => (
              <div key={cat} className="flex items-center justify-between gap-4">
                <span className="text-sm font-medium text-slate-800">{cat}</span>
                <Select
                  value={prio}
                  disabled={!isAdmin || cat === "Safety"}
                  onChange={(e) => setRules({ ...rules, [cat]: e.target.value })}
                  className="w-40"
                >
                  {PRIORITIES.map((p) => (
                    <option key={p} value={p}>{p}</option>
                  ))}
                </Select>
              </div>
            ))}
            {isAdmin && (
              <Button className="mt-2" onClick={handleSaveRules}>
                <Save className="h-4 w-4" />
                Save Priority Rules
              </Button>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Duplicate Detection Configuration</CardTitle>
            <CardDescription>
              Control time-window matching, similarity threshold, and optional Nexus AI semantic scoring.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-slate-700">
                Time Window (Hours)
              </label>
              <Input
                type="number"
                min={1}
                max={168}
                disabled={!isAdmin}
                value={dupConfig.time_window_hours}
                onChange={(e) =>
                  setDupConfig({
                    ...dupConfig,
                    time_window_hours: Number(e.target.value) || 12,
                  })
                }
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-slate-700">
                Minimum Similarity Threshold (0.10 – 0.99)
              </label>
              <Input
                type="number"
                step="0.05"
                min={0.1}
                max={0.99}
                disabled={!isAdmin}
                value={dupConfig.min_similarity_threshold}
                onChange={(e) =>
                  setDupConfig({
                    ...dupConfig,
                    min_similarity_threshold: Number(e.target.value) || 0.45,
                  })
                }
              />
            </div>
            <label className="flex items-center gap-2 text-sm text-slate-700">
              <input
                type="checkbox"
                disabled={!isAdmin}
                checked={dupConfig.use_ai_semantic_similarity}
                onChange={(e) =>
                  setDupConfig({
                    ...dupConfig,
                    use_ai_semantic_similarity: e.target.checked,
                  })
                }
              />
              Enable optional Nexus AI semantic similarity
            </label>
            {isAdmin && (
              <Button onClick={handleSaveDup}>
                <Save className="h-4 w-4" />
                Save Duplicate Config
              </Button>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
