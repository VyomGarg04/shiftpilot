"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ArrowRight, CheckCircle2, FileAudio, FileSpreadsheet, Image as ImageIcon, Loader2, Play, Sparkles, Upload } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import type { Handover } from "@/lib/types";

export default function UploadProcessingPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [handover, setHandover] = useState<Handover | null>(null);
  const [fileType, setFileType] = useState("audio");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [noteTitle, setNoteTitle] = useState("");
  const [noteContent, setNoteContent] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [extracting, setExtracting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadHandover = useCallback(() => {
    api
      .getHandover(id)
      .then(setHandover)
      .catch((err) => setError(err.message));
  }, [id]);

  useEffect(() => {
    loadHandover();
  }, [loadHandover]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) return;
    setError(null);
    setBusyId("uploading");
    try {
      await api.uploadFile(id, fileType, selectedFile);
      setSelectedFile(null);
      loadHandover();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed.");
    } finally {
      setBusyId(null);
    }
  };

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!noteContent.trim()) return;
    setError(null);
    setBusyId("note");
    try {
      await api.addTextNote(id, noteTitle || "Operational Note", noteContent);
      setNoteTitle("");
      setNoteContent("");
      loadHandover();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save note.");
    } finally {
      setBusyId(null);
    }
  };

  const handleProcess = async (fileId: string) => {
    setError(null);
    setBusyId(fileId);
    try {
      await api.processUpload(id, fileId);
      loadHandover();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Processing failed.");
      loadHandover();
    } finally {
      setBusyId(null);
    }
  };

  const handleExtractIssues = async () => {
    setError(null);
    setExtracting(true);
    try {
      await api.extractIssues(id);
      router.push(`/handovers/${id}/review`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Extraction failed.");
    } finally {
      setExtracting(false);
    }
  };

  return (
    <AppShell
      title="Multimodal Intake & Processing"
      subtitle="Upload voice recordings, logbook photos, machine screens, equipment CSVs, and operational notes"
    >
      {error && (
        <div className="mb-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Upload Multimodal File</CardTitle>
            <CardDescription>
              Supports MP3/WAV/M4A audio, PNG/JPG/JPEG images, and equipment alert CSVs (max 25 MB).
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleUpload} className="space-y-4">
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-700" htmlFor="fileType">
                  Input Source Type
                </label>
                <Select
                  id="fileType"
                  value={fileType}
                  onChange={(e) => setFileType(e.target.value)}
                >
                  <option value="audio">Supervisor Voice Recording (MP3/WAV/M4A)</option>
                  <option value="logbook_image">Handwritten Logbook Photo (PNG/JPG)</option>
                  <option value="machine_screen">Machine Screen Photo (PNG/JPG)</option>
                  <option value="csv">Equipment Alert CSV</option>
                </Select>
              </div>
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-700" htmlFor="fileInput">
                  Select File
                </label>
                <Input
                  id="fileInput"
                  type="file"
                  onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                  required
                />
              </div>
              <Button type="submit" disabled={!selectedFile || busyId === "uploading"}>
                <Upload className="h-4 w-4" />
                {busyId === "uploading" ? "Uploading..." : "Upload File"}
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Manual Operational Note</CardTitle>
            <CardDescription>
              Enter observations directly for immediate structured extraction.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleAddNote} className="space-y-4">
              <Input
                placeholder="Note title (e.g., Line 1 Observation)"
                value={noteTitle}
                onChange={(e) => setNoteTitle(e.target.value)}
              />
              <Textarea
                placeholder="Describe machine faults, quality holds, safety hazards, or schedule changes..."
                value={noteContent}
                onChange={(e) => setNoteContent(e.target.value)}
                required
              />
              <Button type="submit" variant="outline" disabled={busyId === "note"}>
                {busyId === "note" ? "Saving..." : "Add Operational Note"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>

      <Card className="mt-6">
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
          <div>
            <CardTitle>Uploaded Inputs ({handover?.uploaded_files.length ?? 0})</CardTitle>
            <CardDescription>
              Process each file (Nexus AI for audio/images, deterministic parser for CSV), then extract structured issues.
            </CardDescription>
          </div>
          <div className="flex gap-2">
            <Button onClick={handleExtractIssues} disabled={extracting}>
              {extracting ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Sparkles className="h-4 w-4" />
              )}
              {extracting ? "Extracting Issues..." : "Extract Structured Issues"}
            </Button>
            <Link href={`/handovers/${id}/review`}>
              <Button variant="outline">
                Go to Review
                <ArrowRight className="h-4 w-4" />
              </Button>
            </Link>
          </div>
        </CardHeader>
        <CardContent>
          {!handover || handover.uploaded_files.length === 0 ? (
            <p className="py-6 text-center text-sm text-slate-500">
              No files or notes uploaded yet.
            </p>
          ) : (
            <div className="space-y-3">
              {handover.uploaded_files.map((uf) => (
                <div
                  key={uf.id}
                  className="rounded-md border border-slate-200 p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      {uf.file_type === "audio" && <FileAudio className="h-4 w-4 text-slate-600" />}
                      {(uf.file_type === "logbook_image" || uf.file_type === "machine_screen") && (
                        <ImageIcon className="h-4 w-4 text-slate-600" />
                      )}
                      {uf.file_type === "csv" && <FileSpreadsheet className="h-4 w-4 text-slate-600" />}
                      <span className="text-sm font-medium text-slate-900">
                        {uf.original_filename}
                      </span>
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
                        {uf.file_type}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusBadge status={uf.processing_status} />
                      {uf.file_type !== "text_note" && uf.processing_status !== "completed" && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => handleProcess(uf.id)}
                          disabled={busyId === uf.id}
                        >
                          <Play className="h-3.5 w-3.5" />
                          {busyId === uf.id ? "Processing..." : "Process"}
                        </Button>
                      )}
                      {uf.processing_status === "completed" && (
                        <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                      )}
                    </div>
                  </div>
                  {uf.error_message && (
                    <p className="mt-2 text-xs text-red-600">{uf.error_message}</p>
                  )}
                  {uf.raw_extracted_text && (
                    <pre className="mt-2 whitespace-pre-wrap rounded bg-slate-50 p-2.5 text-xs text-slate-700 border border-slate-100">
                      {uf.raw_extracted_text}
                    </pre>
                  )}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </AppShell>
  );
}
