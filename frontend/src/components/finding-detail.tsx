"use client";

import { useState } from "react";
import { api, type Evidence, type FindingStatus } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { usePermissions } from "@/components/org-provider";
import { Badge, ErrorText, StatusBadge } from "@/components/ui";

const ACTIONS: { status: FindingStatus; label: string }[] = [
  { status: "confirmed", label: "Confirm" },
  { status: "false_positive", label: "False positive" },
  { status: "fixed", label: "Mark fixed" },
  { status: "open", label: "Reopen" },
];

function Block({ title, children }: { title: string; children: string }) {
  return (
    <div>
      <div className="mb-1 text-xs font-medium tracking-wider text-zinc-500 uppercase">{title}</div>
      <pre className="max-h-64 overflow-auto rounded-lg bg-zinc-100 p-3 font-mono text-xs dark:bg-zinc-900/70">
        {children}
      </pre>
    </div>
  );
}

function EvidenceCard({ e }: { e: Evidence }) {
  return (
    <div className="flex flex-col gap-3 rounded-xl border border-zinc-200 p-3 dark:border-zinc-800">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <strong>{e.label}</strong>
        {e.account_context && <Badge tone="gray">{e.account_context}</Badge>}
        <span className="text-xs text-zinc-500">{new Date(e.captured_at).toLocaleString()}</span>
      </div>
      {e.note && <p className="text-sm">{e.note}</p>}
      {(e.request_method || e.request_url) && (
        <Block title="Request">
          {[
            `${e.request_method ?? ""} ${e.request_url ?? ""}`.trim(),
            ...Object.entries(e.request_headers ?? {}).map(([k, v]) => `${k}: ${String(v)}`),
            ...(e.request_body ? ["", e.request_body] : []),
          ].join("\n")}
        </Block>
      )}
      {e.response_status !== null && (
        <Block title={`Response ${e.response_status}`}>
          {[
            ...Object.entries(e.response_headers ?? {}).map(([k, v]) => `${k}: ${String(v)}`),
            ...(e.response_body ? ["", e.response_body] : []),
          ].join("\n")}
        </Block>
      )}
    </div>
  );
}

function Meta({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-zinc-500">{label}</dt>
      <dd className="mt-0.5 truncate text-sm">{children}</dd>
    </div>
  );
}

/** A finding with its triage controls and evidence. `compact` is the slide-over variant (smaller title);
 * `onChanged` lets a parent list refresh after a status change. */
export function FindingDetail({
  id,
  compact = false,
  onChanged,
}: {
  id: number;
  compact?: boolean;
  onChanged?: () => void;
}) {
  const { data: f, error, loading, reload } = useFetch(() => api.getFinding(id), id);
  const [actionError, setActionError] = useState<string | null>(null);
  const { canWrite } = usePermissions();

  async function setStatus(status: FindingStatus) {
    setActionError(null);
    try {
      await api.setFindingStatus(id, status);
      await reload();
      onChanged?.();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Update failed");
    }
  }

  if (loading) return <div className="h-48 animate-pulse rounded-xl bg-zinc-100 dark:bg-zinc-800/50" aria-busy />;
  if (error || !f) return <ErrorText message={error ?? "Finding not found"} />;

  const Title = compact ? "h3" : "h1";
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={f.severity}>{f.severity}</Badge>
          <StatusBadge status={f.status} />
        </div>
        <Title className={compact ? "text-lg font-semibold leading-snug" : "text-2xl font-semibold"}>{f.title}</Title>
        {f.method && f.path && (
          <p className="w-fit max-w-full truncate rounded-md bg-zinc-100 px-2 py-1 font-mono text-xs dark:bg-zinc-800/60">
            {f.method} {f.path}
          </p>
        )}
      </div>

      {canWrite && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm text-zinc-500">Triage:</span>
          {ACTIONS.filter((a) => a.status !== f.status).map((a) => (
            <button
              key={a.status}
              onClick={() => void setStatus(a.status)}
              className="rounded-full border border-zinc-300 px-3 py-1 text-xs font-medium transition hover:border-accent hover:text-accent dark:border-zinc-700"
            >
              {a.label}
            </button>
          ))}
        </div>
      )}
      <ErrorText message={actionError} />

      <dl className="grid grid-cols-2 gap-4 rounded-xl border border-zinc-200 p-4 sm:grid-cols-3 dark:border-zinc-800">
        <Meta label="OWASP">{f.owasp_category ?? "—"}</Meta>
        <Meta label="Confidence">{f.confidence}</Meta>
        <Meta label="Check">{f.check_id}</Meta>
        <Meta label="First seen">{new Date(f.first_seen_at).toLocaleDateString()}</Meta>
        <Meta label="Last seen">{new Date(f.last_seen_at).toLocaleDateString()}</Meta>
      </dl>

      <section>
        <h2 className="mb-1 font-medium">Description</h2>
        <p className="text-sm leading-relaxed whitespace-pre-wrap text-zinc-700 dark:text-zinc-300">{f.description}</p>
      </section>
      {f.remediation && (
        <section>
          <h2 className="mb-1 font-medium">Remediation</h2>
          <p className="text-sm leading-relaxed whitespace-pre-wrap text-zinc-700 dark:text-zinc-300">{f.remediation}</p>
        </section>
      )}
      <section className="flex flex-col gap-3">
        <h2 className="font-medium">Evidence</h2>
        {f.evidence.length === 0 ? (
          <p className="text-sm text-zinc-500">No evidence captured for this finding.</p>
        ) : (
          f.evidence.map((e) => <EvidenceCard key={e.id} e={e} />)
        )}
      </section>
    </div>
  );
}
