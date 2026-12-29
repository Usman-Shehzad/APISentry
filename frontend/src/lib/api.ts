import { getAccessToken, getCurrentOrgId, notifySessionExpired, setAccessToken } from "@/lib/session";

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
  authorized_by_user_id: number | null;
  authorized_at: string | null;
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
  min_role: TestRole | null;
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

export interface AnalysisSummary {
  findings: number;
  created: number;
  updated: number;
  resolved: number;
  by_severity: Record<string, number>;
}

export interface ScanModuleResult {
  module: string;
  status: "ok" | "skipped" | "failed";
  message: string | null;
  summary: Record<string, number> | null;
}

export type ScanStatus = "queued" | "running" | "completed" | "partial" | "failed" | "cancelled";

export interface ChangeItem {
  id: number;
  title: string;
  severity: Severity;
  method: string | null;
  path: string | null;
}

export interface ScanChanges {
  new: number;
  resolved: number;
  regressed: number;
  still_open: number;
  new_items: ChangeItem[];
  resolved_items: ChangeItem[];
  regressed_items: ChangeItem[];
  open_total: number;
  by_severity: Record<string, number>;
}

export type ChannelKind = "email" | "slack" | "webhook";
export type NotificationEvent = "new_finding" | "regression" | "scan_failed";

export interface NotificationChannel {
  id: number;
  name: string;
  kind: ChannelKind;
  target_hint: string;
  enabled: boolean;
  min_severity: Severity;
  events: NotificationEvent[];
  api_ids: number[];
  created_at: string;
}

export interface ChannelInput {
  name: string;
  kind: ChannelKind;
  target: string;
  min_severity: Severity;
  events: NotificationEvent[];
  api_ids: number[];
}

export interface NotificationDelivery {
  id: number;
  channel_id: number;
  scan_run_id: number | null;
  message: { headline: string };
  status: "pending" | "sent" | "failed";
  attempts: number;
  error: string | null;
  created_at: string;
}

export interface ExposureSummary {
  checked: number;
  skipped: number;
  unreachable: number;
  findings: number;
  created: number;
  resolved: number;
  sent_as: string;
}

export interface FuzzSummary {
  operations: number;
  requests: number;
  findings: number;
  created: number;
  errors: number;
  stopped: string | null;
  sent_as: string;
}

export interface CategoryCoverage {
  key: string;
  name: string;
  modules: string[];
  modules_run: string[];
  apis_tested: number;
  unresolved: Record<string, number>;
  unresolved_total: number;
  state: "findings" | "clear" | "untested" | "not_covered";
}

export interface Coverage {
  apis_in_scope: number;
  categories: CategoryCoverage[];
}

export interface SurfaceEndpoint {
  id: number;
  method: string;
  path: string;
  auth_required: boolean | null;
  min_role: string | null;
  documented: boolean;
  open_findings: number;
  worst_severity: string | null;
}

export interface SurfaceGroup {
  name: string;
  endpoints: SurfaceEndpoint[];
  open_findings: number;
  worst_severity: string | null;
}

export interface Surface {
  total_endpoints: number;
  unauthenticated: number;
  auth_unknown: number;
  undocumented: number;
  with_findings: number;
  groups: SurfaceGroup[];
}

export interface ZapSummary {
  urls_found: number;
  alerts: number;
  findings: number;
  created: number;
  stopped: string | null;
}

export interface RateLimitCheck {
  endpoint_id: number;
  identity_id: number | null;
  requests: number;
  ran_at: string | null;
  result: { outcome: "throttled" | "not_throttled" | "inconclusive"; detail: string; sent: number } | null;
}

export interface ReportSummary {
  risk_score: number;
  risk_label: string;
  unresolved: number;
  resolved: number;
  regressed: number;
  by_severity: Record<string, number>;
}

export interface Report {
  id: number;
  api_id: number | null;
  scan_run_id: number | null;
  title: string;
  scope_label: string;
  summary: ReportSummary;
  generated_by_user_id: number | null;
  created_at: string;
}

export interface ReportRequest {
  api_id: number | null;
  since: string | null;
  include_resolved: boolean;
  title: string | null;
}

export interface ScanSchedule {
  id: number;
  api_id: number;
  enabled: boolean;
  cron: string;
  modules: string[];
  next_run_at: string | null;
  last_run_at: string | null;
  last_run_id: number | null;
}

export interface TrendPoint {
  date: string;
  open_total: number;
  by_severity: Record<string, number>;
}

export interface ScanRun {
  id: number;
  api_id: number;
  trigger: "manual" | "schedule" | "retest";
  changes: ScanChanges | null;
  status: ScanStatus;
  modules: string[];
  results: ScanModuleResult[];
  cancel_requested: boolean;
  findings_created: number;
  findings_resolved: number;
  started_at: string;
  heartbeat_at: string;
  finished_at: string | null;
}

export interface ScanRunWithApi extends ScanRun {
  api_name: string;
}

export interface RetestResult {
  finding_id: number;
  module: string;
  status_before: string;
  status_after: string;
  scan_run: ScanRun;
}

export type TestRole = "user" | "manager" | "admin";

export interface MatrixRow {
  endpoint_id: number;
  method: string;
  path: string;
  min_role: TestRole;
  cells: Record<string, number | null>;
  flagged: number[];
}

export interface AuthzMatrix {
  ran_at: string | null;
  identities: { id: number; label: string; role: TestRole }[];
  rows: MatrixRow[];
}

export interface AuthzRunSummary {
  tested_endpoints: number;
  requests: number;
  skipped: number;
  findings: number;
  created: number;
  resolved: number;
}

export interface TestIdentity {
  id: number;
  api_id: number;
  label: string;
  header_name: string;
  token_prefix: string;
  role: TestRole;
  secret_set: boolean;
  note: string | null;
  created_at: string;
  updated_at: string;
}

export interface ObjectRef {
  id: number;
  api_id: number;
  owner_identity_id: number;
  label: string;
  method: string;
  path: string;
  created_at: string;
}

export interface BolaRunSummary {
  tested_objects: number;
  comparisons: number;
  no_baseline: number;
  unreachable: number;
  findings: number;
  created: number;
  resolved: number;
}

export interface AuthTestSummary {
  tested: number;
  skipped_mutating: number;
  skipped_unsecured: number;
  unreachable: number;
  findings: number;
  created: number;
  resolved: number;
}

export interface JwtAnalysis {
  header: Record<string, unknown>;
  claims: Record<string, unknown>;
  issues: { check_id: string; severity: string; title: string }[];
  tamper_status: "not_run" | "done" | "inconclusive_baseline" | "inconclusive_public" | "unreachable";
  tamper: { name: string; status: number | null; accepted: boolean }[];
  created: number;
  resolved: number;
}

export interface ImportResult {
  spec: SpecInfo;
  servers: string[];
  security_schemes: Record<string, string>;
  created: number;
  updated: number;
  marked_undocumented: number;
  skipped: string[];
  analysis: AnalysisSummary | null;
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
  regressed_at: string | null;
  regression_count: number;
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

export interface AuditEntry {
  id: number;
  action: string;
  actor_email: string | null;
  target_type: string | null;
  target_id: number | null;
  target_label: string | null;
  details: Record<string, unknown> | null;
  created_at: string;
}

export interface ActivitySummary {
  days: number;
  total: number;
  daily: { date: string; count: number }[];
  by_category: Record<string, number>;
  last_action_at: string | null;
}

export interface AuditPage {
  items: AuditEntry[];
  total: number;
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

export type Role = "viewer" | "analyst" | "admin" | "owner";
export const ROLES: Role[] = ["viewer", "analyst", "admin", "owner"];
export const roleAtLeast = (role: Role, minimum: Role) => ROLES.indexOf(role) >= ROLES.indexOf(minimum);

export interface Organization {
  id: number;
  name: string;
  slug: string;
  created_at: string;
  role: Role;
}

export interface Invitation {
  id: number;
  email: string;
  role: Role;
  invited_by: string | null;
  expires_at: string;
  created_at: string;
}

export interface InvitationCreated extends Invitation {
  token: string;
}

export interface InvitationPreview {
  organization_name: string;
  role: Role;
  email: string;
}

export interface Member {
  user_id: number;
  email: string;
  full_name: string | null;
  role: Role;
  joined_at: string;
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

const NO_REFRESH_PATHS = ["/auth/login", "/auth/register", "/auth/refresh"];

export interface User {
  id: number;
  email: string;
  full_name: string | null;
  is_superadmin?: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

let refreshing: Promise<TokenResponse | null> | null = null;

/** Exchange the httpOnly refresh cookie for a new access token. Concurrent callers share one call. */
export function refreshSession(): Promise<TokenResponse | null> {
  refreshing ??= (async () => {
    try {
      const res = await fetch("/api/auth/refresh", { method: "POST" });
      if (!res.ok) return null;
      const tokens = (await res.json()) as TokenResponse;
      setAccessToken(tokens.access_token);
      return tokens;
    } catch {
      return null;
    } finally {
      refreshing = null;
    }
  })();
  return refreshing;
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  // For FormData the browser must set the multipart Content-Type (with boundary) itself.
  const isForm = init?.body instanceof FormData;
  const token = getAccessToken();
  const orgId = getCurrentOrgId();
  return fetch(`/api${path}`, {
    ...init,
    headers: {
      ...(isForm ? {} : { "Content-Type": "application/json" }),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(orgId ? { "X-Organization-Id": String(orgId) } : {}),
      ...init?.headers,
    },
  });
}

/** Download a report through the authenticated API and hand it to the browser as a file. */
export async function downloadReport(id: number, format: "pdf" | "html", title: string): Promise<void> {
  let res = await send(`/reports/${id}/${format}`);
  if (res.status === 401 && (await refreshSession())) res = await send(`/reports/${id}/${format}`);
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new ApiError(res.status, describe(body?.detail));
  }
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = `${title.replace(/[^A-Za-z0-9._-]+/g, "-") || "report"}.${format}`;
  a.click();
  URL.revokeObjectURL(url);
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res = await send(path, init);

  // Access token expired: refresh once and retry the original request.
  if (res.status === 401 && !NO_REFRESH_PATHS.includes(path)) {
    if (await refreshSession()) {
      res = await send(path, init);
    }
    if (res.status === 401) {
      setAccessToken(null);
      notifySessionExpired();
    }
  }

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
  login: (email: string, password: string) =>
    request<TokenResponse>("/auth/login", json("POST", { email, password })),
  register: (email: string, password: string, full_name?: string) =>
    request<TokenResponse>("/auth/register", json("POST", { email, password, full_name: full_name || null })),
  listOrgs: () => request<Organization[]>("/orgs"),
  createOrg: (name: string) => request<Organization>("/orgs", json("POST", { name })),
  renameOrg: (id: number, name: string) => request<Organization>(`/orgs/${id}`, json("PATCH", { name })),
  deleteOrg: (id: number) => request<void>(`/orgs/${id}`, { method: "DELETE" }),
  listMembers: (orgId: number) => request<Member[]>(`/orgs/${orgId}/members`),
  setMemberRole: (orgId: number, userId: number, role: Role) =>
    request<Member>(`/orgs/${orgId}/members/${userId}`, json("PATCH", { role })),
  removeMember: (orgId: number, userId: number) =>
    request<void>(`/orgs/${orgId}/members/${userId}`, { method: "DELETE" }),
  listInvitations: (orgId: number) => request<Invitation[]>(`/orgs/${orgId}/invitations`),
  invite: (orgId: number, email: string, role: Role) =>
    request<InvitationCreated>(`/orgs/${orgId}/invitations`, json("POST", { email, role })),
  revokeInvitation: (orgId: number, id: number) =>
    request<void>(`/orgs/${orgId}/invitations/${id}`, { method: "DELETE" }),
  previewInvitation: (token: string) =>
    request<InvitationPreview>("/invitations/preview", json("POST", { token })),
  acceptInvitation: (token: string) =>
    request<Organization>("/invitations/accept", json("POST", { token })),
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  changePassword: (current_password: string, new_password: string) =>
    request<void>("/auth/change-password", json("POST", { current_password, new_password })),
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
  analyzeJwt: (apiId: number, token: string, endpointId: number | null) =>
    request<JwtAnalysis>(`/apis/${apiId}/jwt-analysis`, json("POST", { token, endpoint_id: endpointId })),
  runAuthTest: (apiId: number) => request<AuthTestSummary>(`/apis/${apiId}/auth-test`, { method: "POST" }),
  listTestIdentities: (apiId: number) => request<TestIdentity[]>(`/apis/${apiId}/test-identities`),
  createTestIdentity: (apiId: number, body: { label: string; secret: string; header_name?: string; token_prefix?: string; role?: TestRole; note?: string | null }) =>
    request<TestIdentity>(`/apis/${apiId}/test-identities`, json("POST", body)),
  deleteTestIdentity: (apiId: number, id: number) => request<void>(`/apis/${apiId}/test-identities/${id}`, { method: "DELETE" }),
  listObjectRefs: (apiId: number) => request<ObjectRef[]>(`/apis/${apiId}/object-refs`),
  createObjectRef: (apiId: number, body: { owner_identity_id: number; label: string; path: string; method: string }) =>
    request<ObjectRef>(`/apis/${apiId}/object-refs`, json("POST", body)),
  deleteObjectRef: (apiId: number, id: number) => request<void>(`/apis/${apiId}/object-refs/${id}`, { method: "DELETE" }),
  getAuthzMatrix: (apiId: number) => request<AuthzMatrix>(`/apis/${apiId}/authz/matrix`),
  setEndpointRoles: (apiId: number, assignments: { endpoint_id: number; min_role: TestRole | null }[]) =>
    request<AuthzMatrix>(`/apis/${apiId}/authz/roles`, json("PUT", { assignments })),
  suggestEndpointRoles: (apiId: number) => request<{ suggested: number }>(`/apis/${apiId}/authz/suggest`, { method: "POST" }),
  runAuthzTest: (apiId: number) => request<AuthzRunSummary>(`/apis/${apiId}/authz/test`, { method: "POST" }),
  runBolaTest: (apiId: number) => request<BolaRunSummary>(`/apis/${apiId}/bola-test`, { method: "POST" }),
  launchScan: (apiId: number, modules: string[]) => request<ScanRun>(`/apis/${apiId}/scans`, json("POST", { modules })),
  listScans: (apiId: number) => request<ScanRun[]>(`/apis/${apiId}/scans`),
  cancelScan: (apiId: number, runId: number) => request<ScanRun>(`/apis/${apiId}/scans/${runId}/cancel`, { method: "POST" }),
  listChannels: () => request<NotificationChannel[]>("/notifications/channels"),
  createChannel: (body: ChannelInput) =>
    request<NotificationChannel & { signing_secret: string | null }>("/notifications/channels", json("POST", body)),
  setChannelEnabled: (id: number, enabled: boolean) =>
    request<NotificationChannel>(`/notifications/channels/${id}`, json("PATCH", { enabled })),
  deleteChannel: (id: number) => request<void>(`/notifications/channels/${id}`, { method: "DELETE" }),
  testChannel: (id: number) => request<NotificationDelivery>(`/notifications/channels/${id}/test`, { method: "POST" }),
  listDeliveries: () => request<NotificationDelivery[]>("/notifications/deliveries"),
  runFuzzTest: (apiId: number, identityId: number | null, examples: number, budgetSeconds: number) =>
    request<FuzzSummary>(
      `/apis/${apiId}/fuzz-test`,
      json("POST", { identity_id: identityId, examples, budget_seconds: budgetSeconds }),
    ),
  runZapScan: (apiId: number, budgetSeconds: number) =>
    request<ZapSummary>(`/apis/${apiId}/zap-scan`, json("POST", { budget_seconds: budgetSeconds })),
  runExposureTest: (apiId: number, identityId: number | null) =>
    request<ExposureSummary>(`/apis/${apiId}/exposure-test`, json("POST", { identity_id: identityId })),
  getRateLimit: (apiId: number) => request<RateLimitCheck | null>(`/apis/${apiId}/rate-limit`),
  runRateLimit: (apiId: number, body: { endpoint_id: number; identity_id: number | null; requests: number }) =>
    request<RateLimitCheck>(`/apis/${apiId}/rate-limit/test`, json("POST", body)),
  getCoverage: (apiId: number | null) => request<Coverage>(apiId ? `/coverage?api_id=${apiId}` : "/coverage"),
  getSurface: (apiId: number) => request<Surface>(`/apis/${apiId}/surface`),
  listReports: () => request<Report[]>("/reports"),
  createReport: (body: ReportRequest) => request<Report>("/reports", json("POST", body)),
  deleteReport: (id: number) => request<void>(`/reports/${id}`, { method: "DELETE" }),
  getSchedule: (apiId: number) => request<ScanSchedule | null>(`/apis/${apiId}/schedule`),
  saveSchedule: (apiId: number, body: { enabled: boolean; cron: string; modules: string[] }) =>
    request<ScanSchedule>(`/apis/${apiId}/schedule`, json("PUT", body)),
  deleteSchedule: (apiId: number) => request<void>(`/apis/${apiId}/schedule`, { method: "DELETE" }),
  scanTrend: (days = 30) => request<TrendPoint[]>(`/scans/trend?days=${days}`),
  recentScans: (limit = 8) => request<ScanRunWithApi[]>(`/scans/recent?limit=${limit}`),
  retestFinding: (id: number) => request<RetestResult>(`/findings/${id}/retest`, { method: "POST" }),
  analyzeSpec: (apiId: number) => request<AnalysisSummary>(`/apis/${apiId}/analysis`, { method: "POST" }),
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
  listMyActivity: (category: string, limit: number, offset: number) => {
    const q = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (category) q.set("category", category);
    return request<AuditPage>(`/audit-logs/mine?${q}`);
  },
  myActivitySummary: (days: number) => request<ActivitySummary>(`/audit-logs/mine/summary?days=${days}`),
  listAuditLog: (category: string, limit: number, offset: number) => {
    const q = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (category) q.set("category", category);
    return request<AuditPage>(`/audit-logs?${q}`);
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
