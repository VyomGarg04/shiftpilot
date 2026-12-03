export type RoleName = "outgoing_supervisor" | "incoming_supervisor" | "admin";

export interface Role {
  id: string;
  name: RoleName | string;
  description?: string | null;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  factory_id?: string | null;
  role: Role;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface Shift {
  id: string;
  factory_id: string;
  name: string;
  shift_date: string;
  start_time: string;
  end_time: string;
}

export interface Machine {
  id: string;
  production_line_id: string;
  asset_code: string;
  name: string;
  machine_type?: string | null;
  status: string;
}

export interface UploadedFile {
  id: string;
  handover_id: string;
  uploaded_by: string;
  file_type: "audio" | "logbook_image" | "machine_screen" | "csv" | "text_note";
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  processing_status: "pending" | "processing" | "completed" | "failed";
  raw_extracted_text?: string | null;
  extraction_metadata?: Record<string, unknown> | null;
  error_message?: string | null;
  created_at: string;
}

export interface Handover {
  id: string;
  shift_id: string;
  outgoing_supervisor_id: string;
  incoming_supervisor_id?: string | null;
  status: "draft" | "in_review" | "submitted" | "acknowledged";
  notes?: string | null;
  submitted_at?: string | null;
  created_at: string;
  updated_at: string;
  shift?: Shift | null;
  uploaded_files: UploadedFile[];
}

export interface IssueSource {
  id: string;
  issue_id: string;
  uploaded_file_id?: string | null;
  source_type: string;
  source_reference: string;
  raw_excerpt?: string | null;
  created_at: string;
}

export interface IssueComment {
  id: string;
  issue_id: string;
  user_id: string;
  comment: string;
  created_at: string;
}

export interface IssueStatusHistory {
  id: string;
  issue_id: string;
  old_status?: string | null;
  new_status: string;
  changed_by: string;
  reason?: string | null;
  changed_at: string;
}

export interface IssueAssignment {
  id: string;
  issue_id: string;
  assigned_to_name: string;
  assigned_by: string;
  is_active: boolean;
  assigned_at: string;
}

export interface IssueAcknowledgement {
  id: string;
  issue_id: string;
  handover_id: string;
  supervisor_id?: string | null;
  status: "pending" | "acknowledged";
  comments?: string | null;
  acknowledged_at?: string | null;
  created_at: string;
}

export interface ExtractedIssue {
  id: string;
  issue_code: string;
  origin_handover_id: string;
  current_handover_id: string;
  origin_shift_id: string;
  machine_id?: string | null;
  machine_asset_raw?: string | null;
  title: string;
  description: string;
  category: string;
  priority: "Critical" | "High" | "Medium" | "Low";
  status: "Open" | "Acknowledged" | "In Progress" | "Resolved" | "Closed";
  production_batch?: string | null;
  detection_timestamp?: string | null;
  confidence_score: number;
  is_uncertain: boolean;
  uncertain_fields?: string[] | null;
  is_carried_over: boolean;
  carried_over_count: number;
  unresolved_hours: number;
  resolution_notes?: string | null;
  resolved_at?: string | null;
  created_at: string;
  updated_at: string;
  sources: IssueSource[];
  comments: IssueComment[];
  status_history: IssueStatusHistory[];
  assignments: IssueAssignment[];
  acknowledgements: IssueAcknowledgement[];
}

export interface DuplicateSuggestion {
  id: string;
  primary_issue_id: string;
  duplicate_issue_id: string;
  similarity_score: number;
  match_reasons: Record<string, unknown>;
  status: "pending" | "confirmed" | "rejected";
  reviewed_by?: string | null;
  reviewed_at?: string | null;
  created_at: string;
  primary_issue?: {
    id: string;
    issue_code: string;
    title: string;
    description: string;
    machine_asset_raw?: string | null;
    category: string;
    priority: string;
    status: string;
  } | null;
  duplicate_issue?: {
    id: string;
    issue_code: string;
    title: string;
    description: string;
    machine_asset_raw?: string | null;
    category: string;
    priority: string;
    status: string;
  } | null;
}

export interface PendingAcknowledgement {
  id: string;
  issue_id: string;
  handover_id: string;
  status: string;
  issue_code: string;
  title: string;
  category: string;
  priority: string;
  machine_asset_raw?: string | null;
  created_at: string;
}

export interface AnalyticsSummary {
  kpis: {
    total_issues: number;
    open_issues: number;
    critical_issues: number;
    resolved_issues: number;
    carried_over_issues: number;
    pending_acknowledgements: number;
  };
  by_category: { category: string; count: number }[];
  by_priority: { priority: string; count: number }[];
  by_shift: { shift: string; count: number }[];
  by_machine: { machine: string; count: number }[];
}

export interface AuditLogEntry {
  id: string;
  entity_type: string;
  entity_id: string;
  action: string;
  user_id?: string | null;
  user_name: string;
  details: Record<string, unknown>;
  created_at: string;
}
