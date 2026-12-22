"use client";

import { useState } from "react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { usePermissions } from "@/components/org-provider";
import { isActive, ScanStatusBadge, useScanPolling } from "@/components/scan-progress";
import { Badge, ErrorText, Section, TableCard, tdClass, thClass } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

const MOD_TONE = { ok: "green", skipped: "gray", failed: "red" } as const;

/** Quick scan (all modules on one API) and the latest runs across the organization. */
export function OverviewScans() {
  const { canWrite } = usePermissions();
  const apis = useFetch(api.listApis);
  const recent = useFetch(() => api.recentScans(8));
  useScanPolling(recent.data, recent.reload);
  const [apiId, setApiId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function scan() {
    setBusy(true);
    setError(null);
    try {
      const run = await api.launchScan(Number(apiId), ["spec", "auth", "bola", "authz", "exposure"]);
      if (isActive(run.status)) toast.info("Scan started: it runs in the background");
      else toast.success(`Scan ${run.status}: ${run.findings_created} new finding(s)`);
      await recent.reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Scan failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid items-start gap-4 xl:grid-cols-3">
      <Section title="Quick scan" description="Run every check (spec, authentication, BOLA, access matrix, sensitive data) on one API.">
        {!apis.data?.length ? (
          <p className="text-sm text-muted-foreground">Register an API first.</p>
        ) : (
          <div className="flex flex-col gap-3">
            <Select value={apiId} onValueChange={setApiId}>
              <SelectTrigger aria-label="API to scan" className="w-full">
                <SelectValue placeholder="Choose an API" />
              </SelectTrigger>
              <SelectContent>
                {apis.data.map((a) => (
                  <SelectItem key={a.id} value={String(a.id)}>
                    {a.name}
                    {!a.authorized && " (not authorized: spec only)"}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {canWrite ? (
              <Button disabled={!apiId || busy} onClick={() => void scan()}>
                {busy ? "Scanning…" : "Run full scan"}
              </Button>
            ) : (
              <p className="text-xs text-muted-foreground">Analysts and above can launch scans.</p>
            )}
            <ErrorText message={error} />
          </div>
        )}
      </Section>

      <div className="xl:col-span-2">
        <TableCard>
          <div className="border-b px-5 py-4">
            <h2 className="font-semibold">Recent scans</h2>
            <p className="text-sm text-muted-foreground">Latest runs across all APIs.</p>
          </div>
          {!recent.data?.length ? (
            <p className="px-5 py-6 text-sm text-muted-foreground">No scans yet.</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead className={thClass}>API</TableHead>
                  <TableHead className={thClass}>When</TableHead>
                  <TableHead className={thClass}>Status</TableHead>
                  <TableHead className={thClass}>Modules</TableHead>
                  <TableHead className={`${thClass} text-right`}>New findings</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {recent.data.map((run) => (
                  <TableRow key={run.id}>
                    <TableCell className={`${tdClass} font-medium`}>{run.api_name}</TableCell>
                    <TableCell className={`${tdClass} text-muted-foreground`}>{new Date(run.started_at).toLocaleString()}</TableCell>
                    <TableCell className={tdClass}>
                      <ScanStatusBadge status={run.status} />
                    </TableCell>
                    <TableCell className={tdClass}>
                      <span className="flex flex-wrap gap-1">
                        {run.results.map((r) => (
                          <Badge key={r.module} tone={MOD_TONE[r.status]}>
                            {r.module}
                          </Badge>
                        ))}
                      </span>
                    </TableCell>
                    <TableCell className={`${tdClass} text-right font-medium`}>{run.findings_created}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </TableCard>
      </div>
    </div>
  );
}
