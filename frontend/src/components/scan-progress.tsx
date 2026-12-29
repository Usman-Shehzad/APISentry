"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { toast } from "sonner";
import { api, type ScanChanges, type ScanRun, type ScanStatus } from "@/lib/api";
import { Badge, ErrorText } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";

export const MODULE_LABELS: Record<string, string> = {
  spec: "Spec analyzer",
  auth: "Authentication test",
  bola: "BOLA test",
  authz: "Access matrix",
  exposure: "Sensitive data",
  ratelimit: "Rate limiting",
  fuzz: "Fuzzing",
  zap: "OWASP ZAP",
};

export const isActive = (status: ScanStatus) => status === "queued" || status === "running";

const STATUS_TONE = {
  queued: "gray",
  running: "low",
  completed: "green",
  partial: "medium",
  failed: "red",
  cancelled: "gray",
} as const;

export function ScanStatusBadge({ status }: { status: ScanStatus }) {
  return <Badge tone={STATUS_TONE[status]}>{status}</Badge>;
}

/** Re-fetches `reload` every 1.5 s while any run is queued or running, and toasts when one finishes. */
export function useScanPolling(runs: ScanRun[] | null | undefined, reload: () => Promise<void> | void) {
  const previous = useRef(new Map<number, ScanStatus>());
  const anyActive = !!runs?.some((r) => isActive(r.status));

  useEffect(() => {
    if (!runs) return;
    for (const r of runs) {
      const before = previous.current.get(r.id);
      if (before && isActive(before) && !isActive(r.status)) {
        const msg = `Scan ${r.status}: ${r.findings_created} new finding(s)`;
        if (r.status === "failed") toast.error(msg);
        else if (r.status === "cancelled") toast.info("Scan cancelled");
        else toast.success(msg);
      }
      previous.current.set(r.id, r.status);
    }
  }, [runs]);

  useEffect(() => {
    if (!anyActive) return;
    const timer = window.setInterval(() => void reload(), 1500);
    return () => window.clearInterval(timer);
  }, [anyActive, reload]);
}

const CHANGE_GROUPS = [
  { key: "new", label: "New", tone: "high" },
  { key: "regressed", label: "Regressed", tone: "red" },
  { key: "resolved", label: "Resolved", tone: "green" },
  { key: "still_open", label: "Still open", tone: "gray" },
] as const;

/** What a finished run changed compared with the one before: counts, plus the findings behind them. */
export function ScanChangesView({ changes }: { changes: ScanChanges }) {
  const lists = [
    { label: "New", items: changes.new_items, shown: changes.new },
    { label: "Regressed (fixed before, back again)", items: changes.regressed_items, shown: changes.regressed },
    { label: "Resolved", items: changes.resolved_items, shown: changes.resolved },
  ].filter((l) => l.items.length > 0);
  return (
    <div className="flex flex-col gap-3 border-t pt-3">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        {CHANGE_GROUPS.map((g) => (
          <Badge key={g.key} tone={changes[g.key] > 0 ? g.tone : "gray"}>
            {changes[g.key]} {g.label.toLowerCase()}
          </Badge>
        ))}
        <span className="ml-auto text-muted-foreground">{changes.open_total} open in total</span>
      </div>
      {lists.map((l) => (
        <div key={l.label} className="flex flex-col gap-1">
          <p className="text-xs font-medium text-muted-foreground">{l.label}</p>
          <ul className="flex flex-col gap-1 text-sm">
            {l.items.map((i) => (
              <li key={i.id} className="flex flex-wrap items-center gap-2">
                <Badge tone={i.severity}>{i.severity}</Badge>
                <Link href={`/findings/${i.id}`} className="underline-offset-4 hover:underline">{i.title}</Link>
                {i.method && i.path && <span className="font-mono text-xs text-muted-foreground">{i.method} {i.path}</span>}
              </li>
            ))}
            {l.shown > l.items.length && <li className="text-xs text-muted-foreground">…and {l.shown - l.items.length} more</li>}
          </ul>
        </div>
      ))}
    </div>
  );
}

type ModuleState = "pending" | "running" | "ok" | "skipped" | "failed";

const STATE_TONE = { pending: "gray", running: "low", ok: "green", skipped: "gray", failed: "red" } as const;

function moduleStates(run: ScanRun): { module: string; state: ModuleState; message: string | null }[] {
  return run.modules.map((module, i) => {
    const done = run.results.find((r) => r.module === module);
    if (done) return { module, state: done.status, message: done.message };
    return { module, state: run.status === "running" && i === run.results.length ? "running" : "pending", message: null };
  });
}

/** One scan: status, a progress bar, each module's state, and a Cancel button while it is active. */
export function ScanProgress({ run, apiId, canWrite, onChanged }: { run: ScanRun; apiId: number; canWrite: boolean; onChanged: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const total = Math.max(run.modules.length, 1);
  const percent = isActive(run.status) ? (run.results.length / total) * 100 : 100;
  const active = isActive(run.status);

  async function cancel() {
    setError(null);
    try {
      await api.cancelScan(apiId, run.id);
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not cancel");
    }
  }

  return (
    <div className="flex flex-col gap-3 rounded-xl border p-4">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <ScanStatusBadge status={run.status} />
        <span className="text-muted-foreground">{new Date(run.started_at).toLocaleString()}</span>
        {run.trigger === "schedule" && <Badge tone="low">scheduled</Badge>}
        {active && <span className="text-muted-foreground">{run.results.length} of {run.modules.length} modules done</span>}
        {!active && (
          <span className="ml-auto text-muted-foreground">
            {run.findings_created} new finding(s){run.findings_resolved ? `, ${run.findings_resolved} resolved` : ""}
          </span>
        )}
        {active && canWrite && (
          <Button variant="outline" size="sm" className="ml-auto" disabled={run.cancel_requested} onClick={() => void cancel()}>
            {run.cancel_requested ? "Stopping…" : "Cancel"}
          </Button>
        )}
      </div>
      {active && <Progress value={percent} className={run.status === "queued" ? "animate-pulse" : undefined} />}
      {run.cancel_requested && active && <p className="text-xs text-muted-foreground">The scan will stop after the current module.</p>}
      <ul className="flex flex-col gap-1.5 text-sm">
        {moduleStates(run).map(({ module, state, message }) => (
          <li key={module} className="flex flex-wrap items-center gap-2">
            <Badge tone={STATE_TONE[state]}>{state === "pending" ? "waiting" : state}</Badge>
            <span className="font-medium">{MODULE_LABELS[module] ?? module}</span>
            {message && <span className="text-muted-foreground">{message}</span>}
          </li>
        ))}
        {run.results
          .filter((r) => !run.modules.includes(r.module))
          .map((r) => (
            <li key={r.module} className="flex flex-wrap items-center gap-2">
              <Badge tone={STATE_TONE[r.status]}>{r.status}</Badge>
              <span className="font-medium">{r.module}</span>
              {r.message && <span className="text-muted-foreground">{r.message}</span>}
            </li>
          ))}
      </ul>
      {!active && run.changes && <ScanChangesView changes={run.changes} />}
      <ErrorText message={error} />
    </div>
  );
}
