"use client";

import { useState } from "react";
import Link from "next/link";
import { toast } from "sonner";
import { api, type ScanRun } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { isActive, MODULE_LABELS, ScanProgress, ScanStatusBadge, useScanPolling } from "@/components/scan-progress";
import { ScheduleEditor } from "@/components/schedule-editor";
import { Badge, ErrorText, Section, tdClass, thClass } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

const MODULES = [
  { key: "spec", hint: "Static checks on the imported spec (no traffic)" },
  { key: "auth", hint: "Probes secured endpoints without a token" },
  { key: "bola", hint: "Cross-user object access with your test identities" },
  { key: "authz", hint: "Can lower roles call admin-only functions? (access matrix)" },
  { key: "exposure", hint: "Secrets and personal data in real GET responses (values masked)" },
  { key: "ratelimit", hint: "A short capped burst to the endpoint chosen under Security tests" },
  { key: "fuzz", hint: "Schema-based fuzzing of GET operations: finds 5xx and responses that break the spec (slower, off by default)" },
  { key: "zap", hint: "OWASP ZAP spider + passive scan (needs the ZAP service; off by default)" },
] as const;

const MOD_TONE = { ok: "green", skipped: "gray", failed: "red" } as const;

export function ScanPanel({ apiId, authorized, canWrite }: { apiId: number; authorized: boolean; canWrite: boolean }) {
  const history = useFetch(() => api.listScans(apiId), apiId);
  const [selected, setSelected] = useState<Record<string, boolean>>({ spec: true, auth: true, bola: true, authz: true, exposure: true });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const chosen = MODULES.filter((m) => selected[m.key]).map((m) => m.key);

  // Keep refreshing while a scan is queued or running; a toast announces when it finishes.
  useScanPolling(history.data, history.reload);
  const latest: ScanRun | undefined = history.data?.[0];
  const anyActive = !!history.data?.some((r) => isActive(r.status));

  async function run() {
    setBusy(true);
    setError(null);
    try {
      const r = await api.launchScan(apiId, chosen);
      if (isActive(r.status)) toast.info("Scan started: it runs in the background");
      await history.reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Scan failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <Section title="Run a scan" description="Launch several engines at once. They run in the background; results are merged into Findings.">
        <div className="flex flex-col gap-4">
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {MODULES.map((m) => (
              <Label key={m.key} className="items-start gap-3 rounded-xl border p-3 font-normal">
                <Checkbox
                  checked={selected[m.key]}
                  onCheckedChange={(v) => setSelected((s) => ({ ...s, [m.key]: v === true }))}
                  disabled={!canWrite}
                  className="mt-0.5"
                />
                <span className="text-sm">
                  {MODULE_LABELS[m.key]}
                  <span className="mt-0.5 block text-xs text-muted-foreground">{m.hint}</span>
                </span>
              </Label>
            ))}
          </div>
          {!authorized && (
            <p className="text-sm text-amber-600 dark:text-amber-400">
              The API is not authorized, so the authentication and BOLA modules will be skipped. The spec analyzer still runs.
            </p>
          )}
          {canWrite && (
            <div className="flex items-center gap-3">
              <Button disabled={busy || chosen.length === 0 || anyActive} onClick={() => void run()}>
                {busy ? "Starting…" : anyActive ? "A scan is running" : "Run scan"}
              </Button>
            </div>
          )}
          <ErrorText message={error} />
          {latest && (
            <div className="flex flex-col gap-2">
              <ScanProgress run={latest} apiId={apiId} canWrite={canWrite} onChanged={() => void history.reload()} />
              {!isActive(latest.status) && latest.findings_created > 0 && (
                <Link href="/findings" className="w-fit text-sm text-brand underline underline-offset-4">View findings →</Link>
              )}
            </div>
          )}
        </div>
      </Section>

      <ScheduleEditor apiId={apiId} canWrite={canWrite} />

      <Section title="Scan history" description="Recent runs for this API, newest first.">
        {!history.data?.length ? (
          <p className="text-sm text-muted-foreground">No scans yet.</p>
        ) : (
          <div className="-m-5">
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead className={thClass}>When</TableHead>
                  <TableHead className={thClass}>Status</TableHead>
                  <TableHead className={thClass}>Modules</TableHead>
                  <TableHead className={thClass}>Changes</TableHead>
                  <TableHead className={`${thClass} text-right`}>New findings</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {history.data.map((run) => (
                  <TableRow key={run.id}>
                    <TableCell className={`${tdClass} text-muted-foreground`}>{new Date(run.started_at).toLocaleString()}{run.trigger === "schedule" && <Badge tone="low" className="ml-2">scheduled</Badge>}</TableCell>
                    <TableCell className={tdClass}><ScanStatusBadge status={run.status} /></TableCell>
                    <TableCell className={tdClass}>
                      <span className="flex flex-wrap gap-1">
                        {run.results.map((r) => (
                          <Badge key={r.module} tone={MOD_TONE[r.status]}>{r.module}</Badge>
                        ))}
                      </span>
                    </TableCell>
                    <TableCell className={tdClass}>
                      {run.changes && !isActive(run.status) ? (
                        <span className="flex flex-wrap gap-1">
                          {run.changes.new > 0 && <Badge tone="high">{run.changes.new} new</Badge>}
                          {run.changes.regressed > 0 && <Badge tone="red">{run.changes.regressed} regressed</Badge>}
                          {run.changes.resolved > 0 && <Badge tone="green">{run.changes.resolved} resolved</Badge>}
                          {run.changes.new + run.changes.regressed + run.changes.resolved === 0 && <span className="text-xs text-muted-foreground">no change</span>}
                        </span>
                      ) : null}
                    </TableCell>
                    <TableCell className={`${tdClass} text-right font-medium`}>{run.findings_created}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </Section>
    </div>
  );
}
