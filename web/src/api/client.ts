// T010 typed client for the frozen T009 loopback API (PROJECT_BOOK §6.4).
//
// The UI only displays results returned by this API. It never computes
// timecode, frame counts, durations or boundaries itself (§9.4): exact
// fractions arrive as strings (e.g. "86400000/1001") and are rendered
// verbatim — never parsed to float, never rounded.
//
// All requests are same-origin relative fetches: when served by the
// Python loopback server the UI and /api/* share one origin
// (http://127.0.0.1:8765); under `vite dev` / `vite preview` the Vite
// proxy in vite.config.ts forwards /api/* to that same server. No other
// host is ever contacted (no fonts, CDN, third-party scripts or APIs).

export interface RateProfile {
  rate_id: string;
  display_name: string;
  picture_rate: string;
  nominal_label_rate: number;
  pictures_per_label: number;
  drop_count: number;
  allowed_modes: string[];
}

export interface LegalCombination {
  rate: string;
  mode: string;
}

export interface RatesResponse {
  rates: RateProfile[];
  legal_combinations: LegalCombination[];
  user_value_status: string;
}

export interface HealthResponse {
  status: string;
  project_id: string;
  spec_version: string;
  api_version: string;
  analysis_schema: string;
  edit_list_schema: string;
  canonical_version: string;
  offline: boolean;
  model_calls: number;
  user_value_status: string;
}

export interface Hypothesis {
  id: string;
  rate: string;
  mode: string;
  endpoint: string;
}

export interface SegmentResult {
  id: string;
  source_in_picture_frame: number;
  source_out_picture_frame: number;
  picture_frames: number;
  duration_seconds: string;
  cumulative_target_boundary: string;
  off_grid: boolean;
}

export interface HypothesisResult {
  segments: SegmentResult[];
  total_picture_frames: number;
  total_duration_seconds: string;
  final_target_boundary: string;
}

export interface ShortestWitness {
  prefix_segment_count: number;
  segment_id: string;
  hypothesis_a: string;
  hypothesis_b: string;
  timeline_boundary_a: string;
  timeline_boundary_b: string;
  delta_target_frames: string;
  first_different_picture_frame: number | null;
  subframe_boundary_divergence: boolean;
}

export interface ContinuityFinding {
  id: string;
  hypothesis_id: string;
  classification: string;
  actual_picture_frame_step: number;
  expected_picture_frame_step: number;
  missing_picture_frames: number;
  label_skip_labels: number;
}

export interface ExcludedHypothesis {
  hypothesis_id: string;
  error_code: string;
}

export type AnalysisStatus =
  | "AMBIGUOUS"
  | "UNAMBIGUOUS_WITHIN_MODEL"
  | "NO_VALID_HYPOTHESIS"
  | "INVALID_INPUT"
  | "BOUNDED_INCOMPLETE";

export interface AnalysisResult {
  schema: string;
  scenario_id: string;
  status: AnalysisStatus;
  user_value_status: string;
  hypothesis_count: number;
  valid_hypotheses: Hypothesis[];
  excluded_hypotheses: ExcludedHypothesis[];
  results: Record<string, HypothesisResult>;
  shortest_witness: ShortestWitness | null;
  continuity_findings: ContinuityFinding[];
  warnings: string[];
  error_code: string | null;
  segment_count: number;
  run_hash: string;
}

export interface ValidateResult {
  valid: boolean;
  status: AnalysisStatus;
  error_code: string | null;
  hypothesis_count: number;
  segment_count: number;
  warnings: string[];
  run_hash: string;
  scenario_id: string;
  schema: string;
  user_value_status: string;
}

export interface ApiErrorBody {
  code: string;
  message: string;
}

export class ApiError extends Error {
  readonly httpStatus: number;
  readonly code: string;
  constructor(httpStatus: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.httpStatus = httpStatus;
    this.code = code;
  }
}

async function requestJson<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch (cause) {
    throw new ApiError(
      0,
      "NETWORK_UNREACHABLE",
      `无法连接本地 API（${path}）。请确认本地服务正在运行：PYTHONPATH=src_py python3 -m frameshift serve --host 127.0.0.1 --port 8765。原始错误：${String(cause)}`,
    );
  }
  const text = await response.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = null;
  }
  if (!response.ok) {
    const err = (body as { error?: ApiErrorBody } | null)?.error;
    throw new ApiError(
      response.status,
      err?.code ?? `HTTP_${response.status}`,
      err?.message ?? `本地 API 返回 HTTP ${response.status}（${path}）。`,
    );
  }
  return body as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/api/health");
}

export function fetchRates(): Promise<RatesResponse> {
  return requestJson<RatesResponse>("/api/rates");
}

export function validateEditList(doc: unknown): Promise<ValidateResult> {
  return requestJson<ValidateResult>("/api/validate", {
    method: "POST",
    body: JSON.stringify(doc),
  });
}

export function analyzeEditList(doc: unknown): Promise<AnalysisResult> {
  return requestJson<AnalysisResult>("/api/analyze", {
    method: "POST",
    body: JSON.stringify(doc),
  });
}

export async function exportJson(doc: unknown): Promise<string> {
  const result = await requestJson<unknown>("/api/export", {
    method: "POST",
    body: JSON.stringify({ document: doc, format: "json" }),
  });
  return JSON.stringify(result, null, 2);
}

export async function exportScenario(doc: unknown): Promise<string> {
  // T011: /api/export?format=scenario returns the original scenario
  // document as deterministic JSON (not the analysis result).
  const result = await requestJson<unknown>("/api/export", {
    method: "POST",
    body: JSON.stringify({ document: doc, format: "scenario" }),
  });
  return JSON.stringify(result, null, 2);
}

export async function exportMarkdown(doc: unknown): Promise<string> {
  // /api/export?format=markdown returns raw text/markdown (not JSON).
  let response: Response;
  try {
    response = await fetch("/api/export?format=markdown", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ document: doc, format: "markdown" }),
    });
  } catch (cause) {
    throw new ApiError(
      0,
      "NETWORK_UNREACHABLE",
      `无法连接本地 API（/api/export）。原始错误：${String(cause)}`,
    );
  }
  const text = await response.text();
  if (!response.ok) {
    let code = `HTTP_${response.status}`;
    try {
      const parsed = JSON.parse(text) as { error?: ApiErrorBody };
      if (parsed.error) code = parsed.error.code;
    } catch {
      // Keep the HTTP fallback code.
    }
    throw new ApiError(response.status, code, text);
  }
  return text;
}
