"use client";

import { useState } from "react";
import { api, type Evidence, type FindingStatus } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { usePermissions } from "@/components/org-provider";
import { Badge, ErrorText } from "@/components/ui";

const ACTIONS: { status: FindingStatus; label: string }[] = [
  { status: "confirmed", label: "Confirm" },
  { status: "false_positive", label: "False positive" },
  { status: "fixed", label: "Mark fixed" },
  { status: "open", label: "Reopen" },
];

function Block({ title, children }: { title: string; children: string }) {
  return (
    <div>
      <div className="text-xs font-medium text-zinc-500">{title}</div>
      <pre className="max-h-72 overflow-auto rounded bg-zinc-100 p-2 text-xs dark:bg-zinc-900">
        {children}
      </pre>
    </div>
  );
}

function EvidenceCard({ e }: { e: Evidence }) {
  return (
    <div className="flex flex-col gap-2 rounded border border-zinc-200 p-3 dark:border-zinc-800">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <strong>{e.label}</strong>
        {e.account_context && <Badge tone="gray">{e.account_context}</Badge>}
        <span className="text-xs text-zinc-500">
          {new Date(e.captured_at).toLocaleString()}
        </span>
      </div>
      {e.note && <p className="text-sm">{e.note}</p>}
      {(e.request_method || e.request_url) && (
        <Block title="Request">
          {[
            `${e.request_method ?? ""} ${e.request_url ?? ""}`.trim(),
            ...Object.entries(e.request_headers ?? {}).map(
              ([k, v]) => `${k}: ${String(v)}`,
            ),
            ...(e.request_body ? ["", e.request_body] : []),
          ].join("\n")}
        </Block>
      )}
      {e.response_status !== null && (
        <Block title={`Response ${e.response_status}`}>
          {[
            ...Object.entries(e.response_headers ?? {}).map(
              ([k, v]) => `${k}: ${String(v)}`,
            ),
            ...(e.response_body ? ["", e.response_body] : []),
          ].join("\n")}
        </Block>
      )}
    </div>
  );
}

export function FindingDetail({ id }: { id: number }) {
  const {
    data: f,
    error,
    loading,
    reload,
  } = useFetch(() => api.getFinding(id), id);
  const [actionError, setActionError] = useState<string | null>(null);
  const { canWrite } = usePermissions();

  async function setStatus(status: FindingStatus) {
    setActionError(null);
    try {
      await api.setFindingStatus(id, status);
      await reload();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Update failed");
    }
  }

  if (loading) return <p className="text-sm text-zinc-500">Loading…</p>;
  if (error || !f) return <ErrorText message={error ?? "Finding not found"} />;

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-3">
          <Badge tone={f.severity}>{f.severity}</Badge>
          <h1 className="text-2xl font-semibold">{f.title}</h1>
        </div>
        <div className="flex flex-wrap gap-x-4 text-sm text-zinc-600 dark:text-zinc-400">
          {f.method && f.path && (
            <span className="font-mono text-xs">{`${f.method} ${f.path}`}</span>
          )}
          {f.owasp_category && <span>OWASP {f.owasp_category}</span>}
          <span>Confidence: {f.confidence}</span>
          <span>Check: {f.check_id}</span>
          <span>
            First seen {new Date(f.first_seen_at).toLocaleDateString()}
          </span>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="text-zinc-500">Status:</span>
        <strong>{f.status.replace("_", " ")}</strong>
        {canWrite &&
          ACTIONS.filter((a) => a.status !== f.status).map((a) => (
            <button
              key={a.status}
              className="underline"
              onClick={() => setStatus(a.status)}
            >
              {a.label}
            </button>
          ))}
      </div>
      <ErrorText message={actionError} />

      <section>
        <h2 className="mb-1 font-medium">Description</h2>
        <p className="whitespace-pre-wrap text-sm">{f.description}</p>
      </section>
      {f.remediation && (
        <section>
          <h2 className="mb-1 font-medium">Remediation</h2>
          <p className="whitespace-pre-wrap text-sm">{f.remediation}</p>
        </section>
      )}
      <section className="flex flex-col gap-3">
        <h2 className="font-medium">Evidence</h2>
        {f.evidence.length === 0 ? (
          <p className="text-sm text-zinc-500">
            No evidence captured for this finding.
          </p>
        ) : (
          f.evidence.map((e) => <EvidenceCard key={e.id} e={e} />)
        )}
      </section>
    </div>
  );
}
