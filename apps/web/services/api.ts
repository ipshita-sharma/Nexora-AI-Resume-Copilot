import type {
  AnalyticsOverview,
  InterviewAnswerFeedback,
  InterviewFeedback,
  InterviewHistoryItem,
  InterviewStart,
  JobMatch,
  LearningRoadmap,
  ResumeAnalysis,
  ResumeExtraction,
  ResumeGeneration,
  UserProfile
} from "@/services/types";

// Keep the local-development fallback in one place. Deployments should provide
// NEXT_PUBLIC_API_URL so browser requests target the deployed API service.
export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL?.trim() || "http://localhost:8000"
).replace(/\/+$/, "");

function buildHeaders(init: RequestInit, token?: string | null) {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  return headers;
}

async function requestError(response: Response): Promise<never> {
  let detail = "";
  const body = await response.text();
  if (body) {
    try {
      const payload = JSON.parse(body) as { detail?: string | unknown[] };
      if (typeof payload.detail === "string") detail = payload.detail;
    } catch {
      // Keep the client-facing message generic when the API does not return JSON.
    }
  }

  if (response.status === 401) {
    throw new Error("Authentication expired. Please sign in again.");
  }
  if (response.status === 422) {
    throw new Error(detail || "Please check the submitted fields and try again.");
  }
  throw new Error(detail || `Request failed with ${response.status}`);
}

export async function request<T>(
  path: string,
  init: RequestInit = {},
  token?: string | null
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: buildHeaders(init, token),
    cache: "no-store"
  });

  if (!response.ok) {
    return requestError(response);
  }
  return response.json() as Promise<T>;
}

export async function requestBlob(
  path: string,
  init: RequestInit = {},
  token?: string | null
): Promise<Blob> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: buildHeaders(init, token),
    cache: "no-store"
  });

  if (!response.ok) {
    return requestError(response);
  }
  return response.blob();
}

export async function fetchAnalytics(
token?: string | null
): Promise<AnalyticsOverview> {

return request<AnalyticsOverview>(
"/api/v1/analytics/overview",
{},
token
);

}

export function analyzeResume(formData: FormData, token?: string | null) {
  return request<ResumeAnalysis>("/api/v1/resumes/analyze", { method: "POST", body: formData }, token);
}

export function fetchResume(resumeId: string, token?: string | null) {
  return request<ResumeAnalysis>(`/api/v1/resumes/${resumeId}`, {}, token);
}

export function extractResume(formData: FormData, token?: string | null) {
  return request<ResumeExtraction>("/api/v1/resumes/extract", { method: "POST", body: formData }, token);
}

export function generateResume(payload: Record<string, unknown>, token?: string | null) {
  return request<ResumeGeneration>(
    "/api/v1/resumes/generate",
    { method: "POST", body: JSON.stringify(payload) },
    token
  );
}

export function exportResume(payload: Record<string, unknown>, token?: string | null) {
  return requestBlob(
    "/api/v1/resumes/export",
    { method: "POST", body: JSON.stringify(payload) },
    token
  );
}

export function analyzeJobMatch(payload: Record<string, unknown>, token?: string | null) {
  return request<JobMatch>(
    "/api/v1/job-matches/analyze",
    { method: "POST", body: JSON.stringify(payload) },
    token
  );
}

export function startInterview(payload: Record<string, unknown>, token?: string | null) {
  return request<InterviewStart>("/api/v1/interviews/start", { method: "POST", body: JSON.stringify(payload) }, token);
}

export function answerInterview(payload: Record<string, unknown>, token?: string | null) {
  return request<InterviewAnswerFeedback>(
    "/api/v1/interviews/answer",
    { method: "POST", body: JSON.stringify(payload) },
    token
  );
}

export function finalizeInterview(interviewId: string, token?: string | null) {
  return request<InterviewFeedback>(
    `/api/v1/interviews/${interviewId}/feedback`,
    { method: "POST" },
    token
  );
}

export function fetchInterviewHistory(token?: string | null) {
  return request<InterviewHistoryItem[]>("/api/v1/interviews/history", {}, token);
}

export async function createRoadmap(
payload: Record<string, unknown>,
token?: string | null
): Promise<LearningRoadmap> {

return request<LearningRoadmap>(
"/api/v1/learning/roadmap",
{
method:"POST",
body:JSON.stringify(payload)
},
token
);

}

export function updateProfile(payload: Record<string, unknown>, token?: string | null) {
  return request<Record<string, unknown>>(
    "/api/v1/users/me",
    { method: "PATCH", body: JSON.stringify(payload) },
    token
  );
}

export function getProfile(token?: string | null) {
  return request<UserProfile>("/api/v1/users/me", {}, token);
}

export async function exportReport(token?: string | null) {
  return requestBlob("/api/v1/reports/export", { method: "POST" }, token);
}
