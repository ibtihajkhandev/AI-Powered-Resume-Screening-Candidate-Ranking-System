export type UserRole = "recruiter" | "candidate";

export interface Profile {
  id: string;
  email: string | null;
  role: UserRole;
}

export interface AuthResponse {
  user: Profile;
  access_token: string | null;
  refresh_token: string | null;
  expires_in: number | null;
  token_type: string | null;
}

export interface ResumeListItem {
  id: string;
  original_filename: string;
  name: string;
  email: string | null;
  phone: string | null;
  skills: string[];
  experience: string;
  education: string[];
  created_at: string;
}

export interface ResumeDetail extends ResumeListItem {
  raw_text: string;
}

export interface Job {
  id: string;
  recruiter_id: string;
  title: string;
  description: string;
  required_skills: string[];
  status: "draft" | "open" | "paused" | "closed";
  created_at: string;
  updated_at: string;
}

export interface JobListItem {
  id: string;
  title: string;
  description: string;
  required_skills: string[];
  created_at: string;
  recruiter_id: string;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isJobListItem(value: unknown): value is JobListItem {
  return (
    isRecord(value) &&
    typeof value.id === "string" &&
    typeof value.title === "string" &&
    typeof value.description === "string" &&
    Array.isArray(value.required_skills) &&
    value.required_skills.every((skill) => typeof skill === "string") &&
    typeof value.created_at === "string" &&
    typeof value.recruiter_id === "string"
  );
}

export function parseJobListResponse(value: unknown): JobListItem[] {
  let items: unknown[] | undefined;
  if (Array.isArray(value)) {
    items = value;
  } else if (isRecord(value) && Array.isArray(value.jobs)) {
    items = value.jobs;
  } else if (isRecord(value) && Array.isArray(value.items)) {
    items = value.items;
  } else {
    throw new Error("The jobs response had an unexpected format.");
  }

  if (!items || !items.every(isJobListItem)) {
    throw new Error("The jobs response contained an invalid job.");
  }
  return items;
}

export interface AnalysisResult {
  id?: string | null;
  job_id: string;
  resume_id: string;
  resume_name: string;
  semantic_score: number;
  skill_score: number;
  final_score: number;
  skill_gaps: string[];
}

export interface ResumeImprovementSuggestions {
  strengths: string[];
  weaknesses: string[];
  improvement_suggestions: string[];
  missing_keywords: string[];
  rewritten_bullet_points: string[];
}

export interface AnalysisSuggestionsResponse {
  suggestions: ResumeImprovementSuggestions;
  skill_gap_explanation: string;
}

export interface InterviewStartResponse {
  session_id: string;
  questions: string[];
}

export interface ManualInterviewJob {
  title: string;
  description: string;
  required_skills: string[];
}

export interface PerQuestionFeedback {
  question: string;
  answer: string;
  score: number;
  feedback: string;
  model_answer: string;
}

export interface OverallFeedback {
  overall_score: number;
  summary: string;
  strengths: string[];
  weaknesses: string[];
}

export interface InterviewFeedback {
  per_question: PerQuestionFeedback[];
  overall: OverallFeedback;
}

export interface InterviewSessionSummary {
  id: string;
  job_id: string | null;
  job_title: string;
  created_at: string;
  has_feedback: boolean;
}

export interface InterviewSessionDetail {
  id: string;
  job_id: string | null;
  job_title: string;
  questions: string[];
  answers: string[] | null;
  feedback: InterviewFeedback | null;
  created_at: string;
}

const apiBaseUrl = (
  import.meta.env.VITE_API_URL ?? "http://localhost:8000/api/v1"
).replace(/\/+$/, "");
const REQUEST_TIMEOUT_MS = 60_000;
const RETRY_DELAY_MS = 3_000;

export interface BackendStatus {
  isRetrying: boolean;
  needsManualRetry: boolean;
}

type StatusListener = () => void;
type ManualRetry = () => Promise<void>;

const statusListeners = new Set<StatusListener>();
const manualRetries = new Set<ManualRetry>();
let automaticRetryCount = 0;
let manualRetryCount = 0;
let backendStatus: BackendStatus = {
  isRetrying: false,
  needsManualRetry: false,
};

class RetryableBackendError extends Error {}

function updateBackendStatus() {
  backendStatus = {
    isRetrying: automaticRetryCount + manualRetryCount > 0,
    needsManualRetry: manualRetries.size > 0,
  };
  statusListeners.forEach((listener) => listener());
}

export function subscribeBackendStatus(listener: StatusListener): () => void {
  statusListeners.add(listener);
  return () => statusListeners.delete(listener);
}

export function getBackendStatus(): BackendStatus {
  return backendStatus;
}

export async function retryPendingBackendRequests(): Promise<void> {
  await Promise.all([...manualRetries].map((retry) => retry()));
}

function makeApiUrl(path: string): string {
  return `${apiBaseUrl}/${path.replace(/^\/+/, "")}`;
}

function makeHealthUrl(): string {
  return `${apiBaseUrl.replace(/\/api\/v1$/i, "")}/health`;
}

async function requestOnce<T>(url: string, options: RequestInit): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body instanceof FormData) {
    headers.delete("Content-Type");
  } else if (!headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  let response: Response;
  try {
    response = await fetch(url, {
      ...options,
      headers,
      signal: controller.signal,
    });
  } catch (error) {
    if (controller.signal.aborted || error instanceof TypeError) {
      throw new RetryableBackendError("Backend request failed or timed out.");
    }
    throw error;
  } finally {
    clearTimeout(timeoutId);
  }

  if (response.status === 503 || response.status === 504) {
    throw new RetryableBackendError("Backend is temporarily unavailable.");
  }

  if (!response.ok) {
    if (response.status === 413) {
      throw new Error(
        "The upload is too large for the server. Upload fewer PDFs or smaller files (max 5 MB each).",
      );
    }
    const body = (await response.json().catch(() => null)) as
      | { detail?: string }
      | null;
    throw new Error(body?.detail ?? `Request failed (${response.status}).`);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

function waitForManualRetry<T>(
  runRequest: () => Promise<T>,
): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    let inFlight = false;
    const retry: ManualRetry = async () => {
      if (inFlight) return;
      inFlight = true;
      manualRetryCount += 1;
      updateBackendStatus();
      try {
        const result = await runRequest();
        manualRetries.delete(retry);
        resolve(result);
      } catch (error) {
        if (!(error instanceof RetryableBackendError)) {
          manualRetries.delete(retry);
          reject(error);
        }
      } finally {
        inFlight = false;
        manualRetryCount -= 1;
        updateBackendStatus();
      }
    };
    manualRetries.add(retry);
    updateBackendStatus();
  });
}

async function requestWithRetry<T>(url: string, options: RequestInit): Promise<T> {
  try {
    return await requestOnce<T>(url, options);
  } catch (error) {
    if (!(error instanceof RetryableBackendError)) throw error;
  }

  automaticRetryCount += 1;
  updateBackendStatus();
  let automaticRetryFailed = false;
  try {
    await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY_MS));
    try {
      return await requestOnce<T>(url, options);
    } catch (error) {
      if (!(error instanceof RetryableBackendError)) throw error;
      automaticRetryFailed = true;
    }
  } finally {
    automaticRetryCount -= 1;
    updateBackendStatus();
  }

  if (automaticRetryFailed) {
    return waitForManualRetry(() => requestOnce<T>(url, options));
  }
  throw new Error("The backend request could not be completed.");
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  accessToken?: string,
): Promise<T> {
  const headers = new Headers(options.headers);
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);

  return requestWithRetry<T>(makeApiUrl(path), { ...options, headers });
}

export function prewarmBackend(): Promise<{ status: string }> {
  return requestWithRetry<{ status: string }>(makeHealthUrl(), {});
}
