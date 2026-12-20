import type {
  AgreementDetail,
  AgreementSummary,
  AuthResponse,
  Citation,
  ChatMessage,
  CompareResponse,
  DriftReport,
  MLInsights,
  ModelCard,
  MonteCarloResult,
  RiskFlag,
  SampleInfo,
  SimulationResponse,
  TilaComplianceResult,
  User,
} from "./types";

const TOKEN_KEY = "termlens_token";
const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  if (typeof window !== "undefined") localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  if (typeof window !== "undefined") localStorage.removeItem(TOKEN_KEY);
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(options.headers || {});
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    cache: "no-store",
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      if (typeof err?.detail === "string") detail = err.detail;
    } catch {
      // ignore non-json error body
    }
    const error = new Error(detail) as Error & { status?: number };
    error.status = res.status;
    throw error;
  }

  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  register(email: string, full_name: string, password: string) {
    return request<AuthResponse>("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, full_name, password }),
    });
  },
  login(email: string, password: string) {
    return request<AuthResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  },
  me() {
    return request<User>("/api/v1/auth/me");
  },
  demoLogin() {
    return request<AuthResponse>("/api/v1/auth/demo", { method: "POST" });
  },
  listSamples() {
    return request<SampleInfo[]>("/api/v1/samples");
  },
  loadSample(sample_id: SampleInfo["sample_id"]) {
    return request<AgreementDetail>("/api/v1/agreements/sample", {
      method: "POST",
      body: JSON.stringify({ sample_id }),
    });
  },
  listAgreements() {
    return request<AgreementSummary[]>("/api/v1/agreements");
  },
  uploadAgreement(file: File, title?: string) {
    const form = new FormData();
    form.append("file", file);
    if (title?.trim()) form.append("title", title.trim());
    return request<AgreementDetail>("/api/v1/agreements/upload", {
      method: "POST",
      body: form,
    });
  },
  uploadAgreementAsync(file: File, title?: string) {
    const form = new FormData();
    form.append("file", file);
    if (title?.trim()) form.append("title", title.trim());
    return request<{
      job_id: string;
      status: string;
      stage: string;
      progress_pct: number;
      agreement_id: string | null;
      error: string | null;
    }>("/api/v1/agreements/upload-async", {
      method: "POST",
      body: form,
    });
  },
  getJob(jobId: string) {
    return request<{
      job_id: string;
      status: string;
      stage: string;
      progress_pct: number;
      agreement_id: string | null;
      error: string | null;
    }>(`/api/v1/jobs/${jobId}`);
  },
  getAgreement(id: string) {
    return request<AgreementDetail>(`/api/v1/agreements/${id}`);
  },
  deleteAgreement(id: string) {
    return request<void>(`/api/v1/agreements/${id}`, { method: "DELETE" });
  },
  overrideTerms(id: string, body: Record<string, unknown>) {
    return request<AgreementDetail>(`/api/v1/agreements/${id}/terms`, {
      method: "PATCH",
      body: JSON.stringify(body),
    });
  },
  updateFlagStatus(agreementId: string, flagId: string, status: RiskFlag["status"]) {
    return request<RiskFlag>(`/api/v1/agreements/${agreementId}/flags/${flagId}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
  },
  simulate(id: string, body: Record<string, unknown>) {
    return request<SimulationResponse>(`/api/v1/agreements/${id}/simulate`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  ask(id: string, question: string) {
    return request<{ user_message: ChatMessage; assistant_message: ChatMessage; citations: Citation[] }>(
      `/api/v1/agreements/${id}/qa`,
      {
        method: "POST",
        body: JSON.stringify({ question }),
      }
    );
  },
  compare(agreement_ids: string[]) {
    return request<CompareResponse>("/api/v1/compare", {
      method: "POST",
      body: JSON.stringify({ agreement_ids }),
    });
  },
  getModelCard() {
    return request<ModelCard>("/api/v1/ml/model-card");
  },
  getMLInsights(id: string) {
    return request<MLInsights>(`/api/v1/ml/insights/${id}`);
  },
  getDriftReport() {
    return request<DriftReport>("/api/v1/ml/drift");
  },
  retrainModels() {
    return request<ModelCard>("/api/v1/ml/retrain", { method: "POST" });
  },
  runMonteCarlo(id: string, n_paths = 500) {
    return request<MonteCarloResult>(`/api/v1/agreements/${id}/monte-carlo?n_paths=${n_paths}`, {
      method: "POST",
    });
  },
  getCompliance(id: string) {
    return request<TilaComplianceResult>(`/api/v1/agreements/${id}/compliance`);
  },
  generateCounterOffer(id: string) {
    return request<{
      subject: string;
      letter: string;
      recommended_apr_pct: number;
      counter_effective_apr_pct: number;
      projected_total_savings: number;
      asks_count: number;
    }>(`/api/v1/agreements/${id}/counter-offer`, { method: "POST" });
  },
  async download(path: string, filename: string) {
    const token = getToken();
    const res = await fetch(`${API_BASE}${path}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error(`Download failed (${res.status})`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};
