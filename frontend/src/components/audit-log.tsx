"use client";

import { useState } from "react";
import { api, type AuditEntry } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { usePermissions } from "@/components/org-provider";
import { Badge, ErrorText, inputClass } from "@/components/ui";

const PAGE_SIZE = 25;

const CATEGORIES = [
  ["", "All activity"],
  ["api", "APIs"],
  ["endpoint", "Endpoints"],
  ["spec", "Specifications"],
  ["finding", "Findings"],
  ["member", "Members"],
  ["invitation", "Invitations"],
  ["org", "Organization"],
] as const;

const VERBS: Record<string, string> = {
  "api.created": "registered an API",
  "api.updated": "edited an API",
  "api.deleted": "deleted an API",
  "api.authorization_granted": "authorized testing of an API",
  "api.authorization_revoked": "revoked testing authorization for an API",
  "endpoint.created": "added an endpoint",
  "endpoint.deleted": "removed an endpoint",
  "spec.imported": "imported a specification",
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

type Tone = "green" | "red" | "gray" | "medium" | "low";
const TONES: Record<string, Tone> = {
  api: "low",
  endpoint: "gray",
  spec: "gray",
  finding: "medium",
  member: "red",
  invitation: "green",
  org: "gray",
};

function detailText(e: AuditEntry): string | null {
  const d = e.details;
  if (!d) return null;
  switch (e.action) {
    case "api.updated":
      return `Changed: ${(d.fields as string[]).join(", ")}`;
    case "spec.imported":
      return `Via ${d.source}: ${d.created} added, ${d.updated} updated`;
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

function when(iso: string) {
  const d = new Date(iso);
  const s = Math.round((Date.now() - d.getTime()) / 1000);
  const rel =
    s < 60 ? "just now" : s < 3600 ? `${Math.floor(s / 60)} min ago` : s < 86400 ? `${Math.floor(s / 3600)} h ago` : d.toLocaleDateString();
  return { rel, full: d.toLocaleString() };
}

export function AuditLog() {
  const { canAuthorize } = usePermissions(); // admin or owner
  const [category, setCategory] = useState("");
  const [page, setPage] = useState(0);
  const { data, error, loading } = useFetch(
    () => (canAuthorize ? api.listAuditLog(category, PAGE_SIZE, page * PAGE_SIZE) : Promise.resolve(null)),
    `${category}|${page}|${canAuthorize}`,
  );

  if (!canAuthorize) {
    return <p className="text-sm text-zinc-500">The audit log is visible to organization admins and owners.</p>;
  }

  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <select
          aria-label="Category"
          className={`${inputClass} w-auto`}
          value={category}
          onChange={(e) => {
            setCategory(e.target.value);
            setPage(0);
          }}
        >
          {CATEGORIES.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        {data && <span className="text-sm text-zinc-500">{data.total} event(s)</span>}
      </div>

      <ErrorText message={error} />
      {loading && !data ? (
        <div className="card h-40 animate-pulse" aria-busy />
      ) : !data?.items.length ? (
        <p className="text-sm text-zinc-500">No activity recorded yet.</p>
      ) : (
        <ol className="card divide-y divide-zinc-200 dark:divide-zinc-800">
          {data.items.map((e) => {
            const { rel, full } = when(e.created_at);
            const detail = detailText(e);
            return (
              <li key={e.id} className="flex flex-wrap items-start gap-x-4 gap-y-1 px-4 py-3 text-sm">
                <time dateTime={e.created_at} title={full} className="w-24 shrink-0 pt-0.5 text-xs text-zinc-500">
                  {rel}
                </time>
                <div className="min-w-0 flex-1">
                  <p>
                    <span className="font-medium">{e.actor_email ?? "A removed user"}</span>{" "}
                    <span className="text-zinc-600 dark:text-zinc-400">{VERBS[e.action] ?? e.action}</span>
                    {e.target_label && <span className="font-medium"> {e.target_label}</span>}
                  </p>
                  {detail && <p className="text-xs text-zinc-500">{detail}</p>}
                </div>
                <Badge tone={TONES[e.action.split(".")[0]] ?? "gray"}>{e.action.split(".")[0]}</Badge>
              </li>
            );
          })}
        </ol>
      )}

      {pages > 1 && (
        <div className="flex items-center gap-3 text-sm">
          <button className="btn" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>
            Newer
          </button>
          <span className="text-zinc-500">
            Page {page + 1} of {pages}
          </span>
          <button className="btn" disabled={page + 1 >= pages} onClick={() => setPage((p) => p + 1)}>
            Older
          </button>
        </div>
      )}
    </div>
  );
}
