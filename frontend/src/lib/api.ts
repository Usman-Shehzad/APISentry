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
  const res = await fetch(`/api${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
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
  listEndpoints: (apiId: number) => request<Endpoint[]>(`/apis/${apiId}/endpoints`),
  addEndpoint: (apiId: number, data: EndpointInput) =>
    request<Endpoint>(`/apis/${apiId}/endpoints`, json("POST", data)),
  deleteEndpoint: (apiId: number, id: number) =>
    request<void>(`/apis/${apiId}/endpoints/${id}`, { method: "DELETE" }),
};
