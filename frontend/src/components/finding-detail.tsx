"use client";

import { useState } from "react";
import { toast } from "sonner";
import { api, type Evidence, type FindingStatus } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { usePermissions } from "@/components/org-provider";
import { Badge, ErrorText, StatusBadge } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

const ACTIONS: { status: FindingStatus; label: string }[] = [
  { status: "confirmed", label: "Confirm" },
  { status: "false_positive", label: "False positive" },
  { status: "fixed", label: "Mark fixed" },
  { status: "open", label: "Reopen" },
];

function Block({ title, children }: { title: string; children: string }) {
  return (
    <div>
      <div className="mb-1 text-xs font-medium tracking-wider text-muted-foreground uppercase">{title}</div>
      <pre className="max-h-64 overflow-auto rounded-lg bg-muted p-3 font-mono text-xs">
        {children}
      </pre>
    </div>
  );
}

function EvidenceCard({ e }: { e: Evidence }) {
  return (
    <div className="flex flex-col gap-3 rounded-xl border p-3">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <strong>{e.label}</strong>
        {e.account_context && <Badge tone="gray">{e.account_context}</Badge>}
        <span className="text-xs text-muted-foreground">{new Date(e.captured_at).toLocaleString()}</span>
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
      <dt className="text-xs text-muted-foreground">{label}</dt>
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
      toast.success(`Marked as ${status.replace("_", " ")}`);
      onChanged?.();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Update failed");
    }
  }

  if (loading) return <Skeleton className="h-48 rounded-xl" />;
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
          <p className="w-fit max-w-full truncate rounded-md bg-muted px-2 py-1 font-mono text-xs">
            {f.method} {f.path}
          </p>
        )}
      </div>

      {canWrite && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm text-muted-foreground">Triage:</span>
          {ACTIONS.filter((a) => a.status !== f.status).map((a) => (
            <Button key={a.status} variant="outline" size="sm" className="rounded-full" onClick={() => void setStatus(a.status)}>
              {a.label}
            </Button>
          ))}
        </div>
      )}
      <ErrorText message={actionError} />

      <dl className="grid grid-cols-2 gap-4 rounded-xl border p-4 sm:grid-cols-3">
        <Meta label="OWASP">{f.owasp_category ?? "—"}</Meta>
        <Meta label="Confidence">{f.confidence}</Meta>
        <Meta label="Check">{f.check_id}</Meta>
        <Meta label="First seen">{new Date(f.first_seen_at).toLocaleDateString()}</Meta>
        <Meta label="Last seen">{new Date(f.last_seen_at).toLocaleDateString()}</Meta>
      </dl>

      <section>
        <h2 className="mb-1 font-medium">Description</h2>
        <p className="text-sm leading-relaxed whitespace-pre-wrap text-foreground/80">{f.description}</p>
      </section>
      {f.remediation && (
        <section>
          <h2 className="mb-1 font-medium">Remediation</h2>
          <p className="text-sm leading-relaxed whitespace-pre-wrap text-foreground/80">{f.remediation}</p>
        </section>
      )}
      <section className="flex flex-col gap-3">
        <h2 className="font-medium">Evidence</h2>
        {f.evidence.length === 0 ? (
          <p className="text-sm text-muted-foreground">No evidence captured for this finding.</p>
        ) : (
          f.evidence.map((e) => <EvidenceCard key={e.id} e={e} />)
        )}
      </section>
    </div>
  );
}
