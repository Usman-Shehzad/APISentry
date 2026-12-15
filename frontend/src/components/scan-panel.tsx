"use client";

import { useState } from "react";
import Link from "next/link";
import { toast } from "sonner";
import { api, type ScanModuleResult, type ScanRun } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { Badge, ErrorText, Section, tdClass, thClass } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

const MODULES = [
  { key: "spec", label: "Spec analyzer", hint: "Static checks on the imported spec (no traffic)" },
  { key: "auth", label: "Authentication test", hint: "Probes secured endpoints without a token" },
  { key: "bola", label: "BOLA test", hint: "Cross-user object access with your test identities" },
] as const;

const STATUS_TONE: Record<string, "green" | "medium" | "red"> = { completed: "green", partial: "medium", failed: "red" };
const MOD_TONE: Record<string, "green" | "gray" | "red"> = { ok: "green", skipped: "gray", failed: "red" };

function summaryText(r: ScanModuleResult): string {
  if (r.message) return r.message;
  const s = r.summary;
  if (!s) return "";
  const created = s.created ?? 0;
  const bits = [`${s.findings ?? 0} finding(s)`, `${created} new`];
  if (s.resolved) bits.push(`${s.resolved} resolved`);
  return bits.join(", ");
}

function RunCard({ run }: { run: ScanRun }) {
  return (
    <div className="rounded-xl border p-4">
      <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
        <Badge tone={STATUS_TONE[run.status]}>{run.status}</Badge>
        <span className="text-muted-foreground">{new Date(run.started_at).toLocaleString()}</span>
        <span className="ml-auto text-muted-foreground">
          {run.findings_created} new finding(s){run.findings_resolved ? `, ${run.findings_resolved} resolved` : ""}
        </span>
      </div>
      <ul className="flex flex-col gap-1.5 text-sm">
        {run.results.map((r) => (
          <li key={r.module} className="flex flex-wrap items-center gap-2">
            <Badge tone={MOD_TONE[r.status]}>{r.status}</Badge>
            <span className="font-medium capitalize">{r.module}</span>
            <span className="text-muted-foreground">{summaryText(r)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function ScanPanel({ apiId, authorized, canWrite }: { apiId: number; authorized: boolean; canWrite: boolean }) {
  const history = useFetch(() => api.listScans(apiId), apiId);
  const [selected, setSelected] = useState<Record<string, boolean>>({ spec: true, auth: true, bola: true });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastRun, setLastRun] = useState<ScanRun | null>(null);
  const chosen = MODULES.filter((m) => selected[m.key]).map((m) => m.key);

  async function run() {
    setBusy(true);
    setError(null);
    try {
      const r = await api.launchScan(apiId, chosen);
      setLastRun(r);
      toast.success(`Scan ${r.status}: ${r.findings_created} new finding(s)`);
      await history.reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Scan failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <Section title="Run a scan" description="Launch several engines at once. Results are merged into Findings.">
        <div className="flex flex-col gap-4">
          <div className="grid gap-3 sm:grid-cols-3">
            {MODULES.map((m) => (
              <Label key={m.key} className="items-start gap-3 rounded-xl border p-3 font-normal">
                <Checkbox
                  checked={selected[m.key]}
                  onCheckedChange={(v) => setSelected((s) => ({ ...s, [m.key]: v === true }))}
                  disabled={!canWrite}
                  className="mt-0.5"
                />
                <span className="text-sm">
                  {m.label}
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
            <div>
              <Button disabled={busy || chosen.length === 0} onClick={() => void run()}>
                {busy ? "Scanning…" : "Run scan"}
              </Button>
            </div>
          )}
          <ErrorText message={error} />
          {lastRun && (
            <div className="flex flex-col gap-2">
              <RunCard run={lastRun} />
              {lastRun.findings_created > 0 && (
                <Link href="/findings" className="w-fit text-sm text-brand underline underline-offset-4">View findings →</Link>
              )}
            </div>
          )}
        </div>
      </Section>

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
                  <TableHead className={`${thClass} text-right`}>New findings</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {history.data.map((run) => (
                  <TableRow key={run.id}>
                    <TableCell className={`${tdClass} text-muted-foreground`}>{new Date(run.started_at).toLocaleString()}</TableCell>
                    <TableCell className={tdClass}><Badge tone={STATUS_TONE[run.status]}>{run.status}</Badge></TableCell>
                    <TableCell className={tdClass}>
                      <span className="flex flex-wrap gap-1">
                        {run.results.map((r) => (
                          <Badge key={r.module} tone={MOD_TONE[r.status]}>{r.module}</Badge>
                        ))}
                      </span>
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
