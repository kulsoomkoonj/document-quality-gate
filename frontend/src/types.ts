export type Role = "admin" | "reviewer" | "operator";
export type Decision = "pass" | "review" | "reject";

export interface User {
  id: string;
  username: string;
  role: Role;
  is_active: boolean;
}

export interface Batch {
  id: string;
  name: string;
  status: string;
  page_count: number;
  processed_count: number;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
  created_by_id: string;
  threshold_profile_id: string;
}

export interface PageSummary {
  id: string;
  document_id: string;
  batch_id: string;
  page_number: number;
  width: number;
  height: number;
  machine_decision: Decision | null;
  final_decision: Decision | null;
  status: string;
  original_filename: string | null;
}

export interface QualityResult {
  metric: string;
  score: number;
  threshold: Record<string, number>;
  outcome: Decision;
  reason: string;
  details: Record<string, unknown>;
}

export interface ReviewRecord {
  id: string;
  reviewer_id: string;
  previous_decision: string | null;
  new_decision: Decision;
  comment: string;
  created_at: string;
}

export interface PageDetail extends PageSummary {
  dhash: string | null;
  ahash: string | null;
  quality_results: QualityResult[];
  reviews: ReviewRecord[];
}

export interface BatchDetail extends Batch {
  documents: Array<{
    id: string;
    original_filename: string;
    content_type: string;
    byte_size: number;
    page_count: number;
    sha256: string;
  }>;
  pages: PageSummary[];
  jobs: Array<{
    id: string;
    status: string;
    attempts: number;
    max_attempts: number;
    error: string | null;
  }>;
  threshold_snapshot: Record<string, unknown>;
}

export interface ThresholdProfile {
  id: string;
  name: string;
  version: number;
  is_active: boolean;
  thresholds: Record<string, Record<string, number>>;
  created_at: string;
  updated_at: string;
}

export interface AuditEvent {
  id: string;
  actor_id: string | null;
  actor_username: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  details: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
}

export interface BatchProgressEvent {
  batch_id: string;
  status: string;
  page_count: number;
  processed_count: number;
  job_status: string | null;
  error_message?: string | null;
  pages: PageSummary[];
}
