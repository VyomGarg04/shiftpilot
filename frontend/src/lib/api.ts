import type {
  AnalyticsSummary,
  AuditLogEntry,
  DuplicateSuggestion,
  ExtractedIssue,
  Handover,
  Machine,
  PendingAcknowledgement,
  Role,
  Shift,
  TokenResponse,
  UploadedFile,
  User,
} from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("shiftpilot_token");
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  tokenOverride?: string | null
): Promise<T> {
  const token = tokenOverride ?? getStoredToken();
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") detail = body.detail;
      else if (typeof body?.error === "string") detail = body.error;
    } catch {
      // ignore JSON parse failure
    }
    throw new ApiError(detail, res.status);
  }

  return (await res.json()) as T;
}

export const api = {
  login: (email: string, password: string) =>
    request<TokenResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  register: (payload: {
    email: string;
    full_name: string;
    password: string;
    role_name: string;
  }) =>
    request<TokenResponse>("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  me: (token?: string) => request<User>("/api/v1/auth/me", {}, token),

  listRoles: () => request<Role[]>("/api/v1/users/roles"),
  listUsers: () => request<User[]>("/api/v1/users"),
  updateUserRole: (userId: string, role_name: string) =>
    request<User>(`/api/v1/users/${userId}/role`, {
      method: "PATCH",
      body: JSON.stringify({ role_name }),
    }),
  updateUserStatus: (userId: string, is_active: boolean) =>
    request<User>(`/api/v1/users/${userId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ is_active }),
    }),

  listShifts: () => request<Shift[]>("/api/v1/shifts"),
  listMachines: () => request<Machine[]>("/api/v1/machines"),

  listHandovers: (status?: string) =>
    request<Handover[]>(
      status ? `/api/v1/handovers?status=${encodeURIComponent(status)}` : "/api/v1/handovers"
    ),
  getLatestHandover: () => request<Handover>("/api/v1/handovers/latest"),
  getHandover: (id: string) => request<Handover>(`/api/v1/handovers/${id}`),
  createHandover: (shift_id: string, notes?: string) =>
    request<Handover>("/api/v1/handovers", {
      method: "POST",
      body: JSON.stringify({ shift_id, notes }),
    }),
  submitHandover: (id: string) =>
    request<Handover>(`/api/v1/handovers/${id}/submit`, { method: "POST" }),

  uploadFile: (handoverId: string, fileType: string, file: File) => {
    const formData = new FormData();
    formData.append("file_type", fileType);
    formData.append("file", file);
    return request<UploadedFile>(`/api/v1/handovers/${handoverId}/uploads`, {
      method: "POST",
      body: formData,
    });
  },
  addTextNote: (handoverId: string, title: string, content: string) =>
    request<UploadedFile>(`/api/v1/handovers/${handoverId}/notes`, {
      method: "POST",
      body: JSON.stringify({ title, content }),
    }),
  processUpload: (handoverId: string, fileId: string) =>
    request<UploadedFile>(
      `/api/v1/handovers/${handoverId}/uploads/${fileId}/process`,
      { method: "POST" }
    ),

  extractIssues: (handoverId: string) =>
    request<ExtractedIssue[]>(`/api/v1/handovers/${handoverId}/extract`, {
      method: "POST",
    }),
  listHandoverIssues: (handoverId: string) =>
    request<ExtractedIssue[]>(`/api/v1/handovers/${handoverId}/issues`),
  listAllIssues: (params?: {
    status?: string;
    priority?: string;
    category?: string;
    carried_over?: boolean;
  }) => {
    const q = new URLSearchParams();
    if (params?.status) q.set("status", params.status);
    if (params?.priority) q.set("priority", params.priority);
    if (params?.category) q.set("category", params.category);
    if (params?.carried_over !== undefined)
      q.set("carried_over", String(params.carried_over));
    const qs = q.toString();
    return request<ExtractedIssue[]>(`/api/v1/issues${qs ? `?${qs}` : ""}`);
  },
  createManualIssue: (
    handoverId: string,
    payload: {
      title: string;
      description: string;
      machine_asset_raw?: string;
      category: string;
      production_batch?: string;
    }
  ) =>
    request<ExtractedIssue>(`/api/v1/handovers/${handoverId}/issues`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getIssue: (id: string) => request<ExtractedIssue>(`/api/v1/issues/${id}`),
  updateIssue: (
    id: string,
    payload: {
      title?: string;
      description?: string;
      machine_asset_raw?: string;
      category?: string;
      production_batch?: string;
      mark_verified?: boolean;
    }
  ) =>
    request<ExtractedIssue>(`/api/v1/issues/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  detectDuplicates: (handoverId: string) =>
    request<DuplicateSuggestion[]>(
      `/api/v1/handovers/${handoverId}/duplicates/detect`,
      { method: "POST" }
    ),
  listDuplicates: (handoverId: string) =>
    request<DuplicateSuggestion[]>(`/api/v1/handovers/${handoverId}/duplicates`),
  confirmDuplicate: (suggestionId: string) =>
    request<DuplicateSuggestion>(`/api/v1/duplicates/${suggestionId}/confirm`, {
      method: "POST",
    }),
  rejectDuplicate: (suggestionId: string) =>
    request<DuplicateSuggestion>(`/api/v1/duplicates/${suggestionId}/reject`, {
      method: "POST",
    }),

  listPendingAcknowledgements: () =>
    request<PendingAcknowledgement[]>("/api/v1/acknowledgements/pending"),
  acknowledgeIssue: (issueId: string, comments?: string) =>
    request(`/api/v1/issues/${issueId}/acknowledge`, {
      method: "POST",
      body: JSON.stringify({ comments }),
    }),
  assignIssue: (issueId: string, assigned_to_name: string) =>
    request(`/api/v1/issues/${issueId}/assign`, {
      method: "POST",
      body: JSON.stringify({ assigned_to_name }),
    }),
  addComment: (issueId: string, comment: string) =>
    request(`/api/v1/issues/${issueId}/comments`, {
      method: "POST",
      body: JSON.stringify({ comment }),
    }),
  updateIssueStatus: (
    issueId: string,
    payload: { status: string; reason?: string; resolution_notes?: string }
  ) =>
    request<ExtractedIssue>(`/api/v1/issues/${issueId}/status`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  getAnalyticsSummary: () => request<AnalyticsSummary>("/api/v1/analytics/summary"),
  listAuditLogs: (entityId?: string) =>
    request<AuditLogEntry[]>(
      entityId
        ? `/api/v1/audit-logs?entity_id=${encodeURIComponent(entityId)}`
        : "/api/v1/audit-logs"
    ),

  getSettings: () =>
    request<{
      priority_rules: Record<string, string>;
      duplicate_config: {
        time_window_hours: number;
        min_similarity_threshold: number;
        use_ai_semantic_similarity: boolean;
      };
    }>("/api/v1/settings"),
  updatePriorityRules: (rules: Record<string, string>) =>
    request<{ priority_rules: Record<string, string> }>(
      "/api/v1/settings/priority-rules",
      {
        method: "PATCH",
        body: JSON.stringify({ rules }),
      }
    ),
  updateDuplicateConfig: (config: {
    time_window_hours: number;
    min_similarity_threshold: number;
    use_ai_semantic_similarity: boolean;
  }) =>
    request("/api/v1/settings/duplicate-config", {
      method: "PATCH",
      body: JSON.stringify(config),
    }),
};
