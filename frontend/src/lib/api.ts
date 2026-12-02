export type Environment = "dev" | "staging" | "prod" | "lab";
export type AuthType = "none" | "bearer" | "api_key" | "basic";
export type HttpMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE" | "HEAD" | "OPTIONS";

export interface Api {
  id: number;
  name: string;
  base_url: string;
  environment: Environment;
  auth_type: AuthType;
  authorized: boolean;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface ApiInput {
  name: string;
  base_url: string;
  environment: Environment;
  auth_type: AuthType;
  authorized: boolean;
  notes?: string | null;
}

export interface Endpoint {
  id: number;
  api_id: number;
  path: string;
  method: HttpMethod;
  auth_required: boolean | null;
  source: string;
  spec_status: string;
  created_at: string;
}

export interface EndpointInput {
  path: string;
  method: HttpMethod;
  auth_required: boolean | null;
}

export interface InventorySummary {
  total_apis: number;
  authorized_apis: number;
  total_endpoints: number;
  unauthenticated_endpoints: number;
  unknown_auth_endpoints: number;
  undocumented_endpoints: number;
  endpoints_by_method: Record<string, number>;
}

export interface SpecInfo {
  api_id: number;
  title: string;
  version: string;
  spec_version: string;
  source: string;
  imported_at: string;
}

export interface ImportResult {
  spec: SpecInfo;
  servers: string[];
  security_schemes: Record<string, string>;
  created: number;
  updated: number;
  marked_undocumented: number;
  skipped: string[];
}

export type Severity = "info" | "low" | "medium" | "high" | "critical";
export type FindingStatus = "open" | "confirmed" | "false_positive" | "fixed";

export interface Finding {
  id: number;
  api_id: number;
  endpoint_id: number | null;
  method: string | null;
  path: string | null;
  check_id: string;
  title: string;
  description: string;
  remediation: string | null;
  severity: Severity;
  confidence: "low" | "medium" | "high";
  owasp_category: string | null;
  status: FindingStatus;
  first_seen_at: string;
  last_seen_at: string;
  updated_at: string;
}

export interface Evidence {
  id: number;
  label: string;
  account_context: string | null;
  request_method: string | null;
  request_url: string | null;
  request_headers: Record<string, unknown> | null;
  request_body: string | null;
  response_status: number | null;
  response_headers: Record<string, unknown> | null;
  response_body: string | null;
  note: string | null;
  captured_at: string;
}

export interface FindingDetail extends Finding {
  evidence: Evidence[];
}

export interface FindingPage {
  items: Finding[];
  total: number;
}

export interface FindingsSummary {
  unresolved_by_severity: Record<Severity, number>;
  total_unresolved: number;
  total: number;
}

export interface FindingFilters {
  api_id?: number;
  severity?: Severity | "";
  status?: FindingStatus | "";
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

function describe(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => (d && typeof d === "object" && "msg" in d ? String(d.msg) : String(d)))
      .join("; ");
  }
  return "Request failed";
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  // For FormData the browser must set the multipart Content-Type (with boundary) itself.
  const isForm = init?.body instanceof FormData;
  const res = await fetch(`/api${path}`, {
    ...init,
    headers: { ...(isForm ? {} : { "Content-Type": "application/json" }), ...init?.headers },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new ApiError(res.status, describe(body?.detail));
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  body: JSON.stringify(body),
});

export const api = {
  health: () => request<{ status: string; app: string; version: string }>("/health"),
  summary: () => request<InventorySummary>("/apis/summary"),
  listApis: () => request<Api[]>("/apis"),
  getApi: (id: number) => request<Api>(`/apis/${id}`),
  createApi: (data: ApiInput) => request<Api>("/apis", json("POST", data)),
  updateApi: (id: number, data: Partial<ApiInput>) =>
    request<Api>(`/apis/${id}`, json("PATCH", data)),
  deleteApi: (id: number) => request<void>(`/apis/${id}`, { method: "DELETE" }),
  /** Returns null when no specification has been imported yet. */
  getSpec: async (apiId: number): Promise<SpecInfo | null> => {
    try {
      return await request<SpecInfo>(`/apis/${apiId}/spec`);
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return null;
      throw e;
    }
  },
  uploadSpec: (apiId: number, file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<ImportResult>(`/apis/${apiId}/spec/upload`, { method: "POST", body });
  },
  importSpecUrl: (apiId: number, url: string) =>
    request<ImportResult>(`/apis/${apiId}/spec/url`, json("POST", { url })),
  listFindings: (f: FindingFilters = {}) => {
    const q = new URLSearchParams();
    if (f.api_id) q.set("api_id", String(f.api_id));
    if (f.severity) q.set("severity", f.severity);
    if (f.status) q.set("status", f.status);
    q.set("limit", "200");
    return request<FindingPage>(`/findings?${q}`);
  },
  getFinding: (id: number) => request<FindingDetail>(`/findings/${id}`),
  setFindingStatus: (id: number, status: FindingStatus) =>
    request<FindingDetail>(`/findings/${id}`, json("PATCH", { status })),
  findingsSummary: () => request<FindingsSummary>("/findings/summary"),
  listEndpoints: (apiId: number) => request<Endpoint[]>(`/apis/${apiId}/endpoints`),
  addEndpoint: (apiId: number, data: EndpointInput) =>
    request<Endpoint>(`/apis/${apiId}/endpoints`, json("POST", data)),
  deleteEndpoint: (apiId: number, id: number) =>
    request<void>(`/apis/${apiId}/endpoints/${id}`, { method: "DELETE" }),
};
