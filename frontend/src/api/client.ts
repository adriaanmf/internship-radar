import type {
  Application,
  ApplicationStatus,
  AuthResponse,
  CandidateProfile,
  HealthResponse,
  JobImportPayload,
  JobListResponse,
  JobMatchSummary,
  JobOffer,
  ProfileUpdatePayload,
  RegisterResponse,
  User,
} from "../types/api";

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

const ACCESS_TOKEN_KEY = "ir_access_token";
const REFRESH_TOKEN_KEY = "ir_refresh_token";

export function getStoredTokens(): { accessToken: string | null; refreshToken: string | null } {
  return {
    accessToken: localStorage.getItem(ACCESS_TOKEN_KEY),
    refreshToken: localStorage.getItem(REFRESH_TOKEN_KEY),
  };
}

export function setStoredTokens(accessToken: string, refreshToken: string): void {
  localStorage.setItem(ACCESS_TOKEN_KEY, accessToken);
  localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
}

export function clearStoredTokens(): void {
  localStorage.removeItem(ACCESS_TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
}

interface ValidationDetail {
  loc?: Array<string | number>;
  msg?: string;
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const payload = (await response.json()) as {
      error?: { message?: string; details?: unknown };
      detail?: string;
    };
    if (Array.isArray(payload.error?.details) && payload.error.details.length > 0) {
      const first = payload.error.details[0] as ValidationDetail;
      const fieldPath = Array.isArray(first.loc)
        ? first.loc.filter((part) => part !== "body").join(".")
        : "";
      if (first.msg) {
        return fieldPath ? `${fieldPath}: ${first.msg}` : first.msg;
      }
    }
    return payload.error?.message ?? payload.detail ?? `Request failed (${response.status})`;
  } catch {
    return `Request failed (${response.status})`;
  }
}

let refreshInFlight: Promise<string | null> | null = null;

async function tryRefreshTokens(): Promise<string | null> {
  if (refreshInFlight) {
    return refreshInFlight;
  }

  refreshInFlight = (async () => {
    const { refreshToken } = getStoredTokens();
    if (!refreshToken) {
      return null;
    }
    const resp = await fetch(`${API_BASE_URL}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (!resp.ok) {
      clearStoredTokens();
      return null;
    }
    const data = (await resp.json()) as { access_token: string; refresh_token: string };
    setStoredTokens(data.access_token, data.refresh_token);
    return data.access_token;
  })();

  try {
    return await refreshInFlight;
  } finally {
    refreshInFlight = null;
  }
}

async function apiRequest<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  const { accessToken } = getStoredTokens();
  const headers = new Headers(init.headers);
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (accessToken) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, { ...init, headers });

  if (response.status === 401 && retry) {
    const newAccess = await tryRefreshTokens();
    if (newAccess) {
      return apiRequest<T>(path, init, false);
    }
  }

  if (!response.ok) {
    throw new Error(await parseErrorMessage(response));
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export async function fetchHealth(): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/health", {}, false);
}

export async function login(email: string, password: string): Promise<AuthResponse> {
  const data = await apiRequest<AuthResponse>(
    "/auth/login",
    { method: "POST", body: JSON.stringify({ email, password }) },
    false,
  );
  setStoredTokens(data.access_token, data.refresh_token);
  return data;
}

export async function register(
  email: string,
  password: string,
  fullName: string,
  language: "en" | "es" = "en",
): Promise<RegisterResponse> {
  const data = await apiRequest<RegisterResponse>(
    "/auth/register",
    {
      method: "POST",
      body: JSON.stringify({ email, password, full_name: fullName, language }),
    },
    false,
  );
  if (data.access_token && data.refresh_token) {
    setStoredTokens(data.access_token, data.refresh_token);
  }
  return data;
}

export async function verifyEmail(email: string, code: string): Promise<AuthResponse> {
  const data = await apiRequest<AuthResponse>(
    "/auth/verify-email",
    { method: "POST", body: JSON.stringify({ email, code }) },
    false,
  );
  setStoredTokens(data.access_token, data.refresh_token);
  return data;
}

export async function resendVerification(
  email: string,
  language: "en" | "es" = "en",
): Promise<{ message: string }> {
  return apiRequest<{ message: string }>(
    "/auth/resend-verification",
    { method: "POST", body: JSON.stringify({ email, language }) },
    false,
  );
}

export async function demoLogin(): Promise<AuthResponse> {
  const data = await apiRequest<AuthResponse>("/auth/demo", { method: "POST" }, false);
  setStoredTokens(data.access_token, data.refresh_token);
  return data;
}

export async function fetchMe(): Promise<User> {
  return apiRequest<User>("/auth/me");
}

export async function fetchProfile(): Promise<CandidateProfile> {
  return apiRequest<CandidateProfile>("/profile");
}

export async function updateProfile(payload: ProfileUpdatePayload): Promise<CandidateProfile> {
  return apiRequest<CandidateProfile>("/profile", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function uploadCvPdf(file: File, replaceSkills = false): Promise<CandidateProfile> {
  const formData = new FormData();
  formData.append("file", file);
  return apiRequest<CandidateProfile>(`/profile/cv?replace_skills=${replaceSkills}`, {
    method: "POST",
    body: formData,
  });
}

export interface JobsQueryParams {
  query?: string;
  region?: string;
  seniority?: string;
  modality?: string;
  minScore?: number;
  hasDeadline?: boolean;
  sortBy?: "recent" | "match";
  page?: number;
  pageSize?: number;
}

export async function listJobs(params: JobsQueryParams): Promise<JobListResponse> {
  const search = new URLSearchParams();
  if (params.query) search.set("query", params.query);
  if (params.region) search.set("region", params.region);
  if (params.seniority) search.set("seniority", params.seniority);
  if (params.modality) search.set("modality", params.modality);
  if (params.minScore !== undefined && params.minScore > 0) {
    search.set("min_score", String(params.minScore));
  }
  if (params.hasDeadline) search.set("has_deadline", "true");
  search.set("sort_by", params.sortBy ?? "match");
  search.set("page", String(params.page ?? 1));
  search.set("page_size", String(params.pageSize ?? 20));

  return apiRequest<JobListResponse>(`/jobs?${search.toString()}`);
}

export async function getJobDetail(jobId: string): Promise<JobOffer> {
  return apiRequest<JobOffer>(`/jobs/${jobId}`);
}

export async function importJob(payload: JobImportPayload): Promise<JobOffer> {
  return apiRequest<JobOffer>("/jobs/import", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function analyzeJobMatch(
  jobId: string,
  language: "en" | "es",
  forceRefresh = false,
): Promise<JobMatchSummary> {
  return apiRequest<JobMatchSummary>(`/jobs/${jobId}/analyze`, {
    method: "POST",
    body: JSON.stringify({ language, force_refresh: forceRefresh }),
  });
}

export async function recomputeMatches(): Promise<{
  processed_jobs: number;
  cv_version_hash: string;
  embedding_provider: string;
}> {
  return apiRequest("/matches/recompute", { method: "POST" });
}

export async function listApplications(upcomingOnly = false): Promise<Application[]> {
  return apiRequest<Application[]>(`/applications?upcoming_deadlines_only=${upcomingOnly}`);
}

export async function createApplication(
  jobId: string,
  status: ApplicationStatus = "saved",
): Promise<Application> {
  return apiRequest<Application>("/applications", {
    method: "POST",
    body: JSON.stringify({ job_id: jobId, status }),
  });
}

export async function updateApplication(
  applicationId: string,
  payload: { status?: ApplicationStatus; notes?: string; priority?: number; event_note?: string },
): Promise<Application> {
  return apiRequest<Application>(`/applications/${applicationId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function deleteApplication(applicationId: string): Promise<void> {
  return apiRequest<void>(`/applications/${applicationId}`, { method: "DELETE" });
}

export async function downloadApplicationsIcs(): Promise<void> {
  const fetchCalendar = async (): Promise<Response> => {
    const { accessToken } = getStoredTokens();
    return fetch(`${API_BASE_URL}/applications/calendar.ics`, {
      headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
    });
  };

  let response = await fetchCalendar();
  if (response.status === 401) {
    const refreshed = await tryRefreshTokens();
    if (refreshed) {
      response = await fetchCalendar();
    }
  }
  if (!response.ok) {
    throw new Error(await parseErrorMessage(response));
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "internship-deadlines.ics";
  anchor.click();
  URL.revokeObjectURL(url);
}
