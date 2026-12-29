import type { AuditEntry } from "@/lib/api";

export const AUDIT_CATEGORIES = [
  ["", "All activity"],
  ["api", "APIs"],
  ["endpoint", "Endpoints"],
  ["spec", "Specifications"],
  ["authtest", "Authentication tests"],
  ["jwt", "JWT analysis"],
  ["authz", "Access matrix"],
  ["exposure", "Sensitive data"],
  ["fuzz", "Fuzzing"],
  ["zap", "OWASP ZAP"],
  ["ratelimit", "Rate limiting"],
  ["scan", "Scans"],
  ["schedule", "Schedules"],
  ["report", "Reports"],
  ["notification", "Notifications"],
  ["finding", "Findings"],
  ["member", "Members"],
  ["invitation", "Invitations"],
  ["org", "Organization"],
] as const;

export const categoryLabel = (key: string) => AUDIT_CATEGORIES.find(([k]) => k === key)?.[1] ?? key;

export const VERBS: Record<string, string> = {
  "api.created": "registered an API",
  "api.updated": "edited an API",
  "api.deleted": "deleted an API",
  "api.authorization_granted": "authorized testing of an API",
  "api.authorization_revoked": "revoked testing authorization for an API",
  "endpoint.created": "added an endpoint",
  "endpoint.deleted": "removed an endpoint",
  "spec.imported": "imported a specification",
  "spec.analyzed": "re-ran the specification analysis for",
  "authtest.run": "ran an authentication test on",
  "jwt.analyzed": "analyzed a JWT for",
  "report.generated": "generated a report:",
  "report.deleted": "deleted a report:",
  "authz.run": "ran the access matrix test on",
  "authz.roles_updated": "changed expected endpoint roles for",
  "notification.channel_created": "added a notification channel:",
  "notification.channel_updated": "changed a notification channel:",
  "notification.channel_deleted": "removed a notification channel:",
  "notification.channel_tested": "sent a test notification to",
  "zap.run": "ran an OWASP ZAP spider and passive scan on",
  "fuzz.run": "fuzzed the documented GET operations of",
  "exposure.run": "checked responses for sensitive data on",
  "ratelimit.run": "checked rate limiting on",
  "schedule.created": "scheduled recurring scans for",
  "schedule.updated": "changed the scan schedule of",
  "schedule.deleted": "removed the scan schedule of",
  "schedule.run": "started a scheduled scan of",
  "finding.status_changed": "changed a finding's status",
  "org.created": "created the organization",
  "org.renamed": "renamed the organization",
  "member.role_changed": "changed a member's role",
  "member.removed": "removed a member",
  "member.left": "left the organization",
  "invitation.created": "invited",
  "invitation.revoked": "revoked the invitation for",
  "invitation.accepted": "accepted an invitation",
};

export function detailText(e: AuditEntry): string | null {
  const d = e.details;
  if (!d) return null;
  switch (e.action) {
    case "api.updated":
      return `Changed: ${(d.fields as string[]).join(", ")}`;
    case "spec.imported":
      return `Via ${d.source}: ${d.created} added, ${d.updated} updated`;
    case "spec.analyzed":
      return `${d.findings} finding(s), ${d.created} new, ${d.resolved} resolved`;
    case "authtest.run":
      return `${d.tested} endpoint(s) probed, ${d.findings} issue(s)`;
    case "jwt.analyzed":
      return `${d.issues} token issue(s), tamper tests: ${String(d.tamper).replace(/_/g, " ")}`;
    case "finding.status_changed":
    case "member.role_changed":
    case "org.renamed":
      return `${String(d.from).replace("_", " ")} → ${String(d.to).replace("_", " ")}`;
    case "invitation.created":
    case "invitation.accepted":
      return `Role: ${d.role}`;
    case "api.created":
      return `${d.environment}${d.authorized ? ", authorized" : ""}`;
    case "endpoint.created":
    case "endpoint.deleted":
      return `API: ${d.api}`;
    default:
      return null;
  }
}

export function when(iso: string) {
  const d = new Date(iso);
  const s = Math.round((Date.now() - d.getTime()) / 1000);
  const rel =
    s < 60 ? "just now" : s < 3600 ? `${Math.floor(s / 60)} min ago` : s < 86400 ? `${Math.floor(s / 3600)} h ago` : d.toLocaleDateString();
  return { rel, full: d.toLocaleString() };
}
