"use client";

import { useState } from "react";
import { toast } from "sonner";
import { api, type TestRole } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { Badge, ErrorText, MethodBadge, Section, tdClass, thClass } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";

const NONE = "__none__";
const SAFE = new Set(["GET", "HEAD"]);

function Cell({ status, flagged, ran }: { status: number | null | undefined; flagged: boolean; ran: boolean }) {
  if (!ran) return <span className="text-muted-foreground">·</span>;
  if (status == null) return <span className="text-muted-foreground" title="No response">—</span>;
  const ok = status >= 200 && status < 300;
  return (
    <span
      title={flagged ? "Allowed, but this role should not reach it" : ok ? "Allowed" : "Denied"}
      className={cn(
        "inline-flex min-w-12 justify-center rounded-md px-2 py-0.5 text-xs font-semibold",
        flagged
          ? "bg-red-600 text-white"
          : ok
            ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300"
            : "bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300",
      )}
    >
      {status}
    </span>
  );
}

export function AuthzPanel({ apiId, authorized, canWrite }: { apiId: number; authorized: boolean; canWrite: boolean }) {
  const endpoints = useFetch(() => api.listEndpoints(apiId), apiId);
  const matrix = useFetch(() => api.getAuthzMatrix(apiId), apiId);
  const [busy, setBusy] = useState<"run" | "suggest" | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function setRole(endpointId: number, value: string) {
    setError(null);
    try {
      await api.setEndpointRoles(apiId, [{ endpoint_id: endpointId, min_role: value === NONE ? null : (value as TestRole) }]);
      await Promise.all([endpoints.reload(), matrix.reload()]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save the role");
    }
  }

  async function suggest() {
    setBusy("suggest");
    setError(null);
    try {
      const r = await api.suggestEndpointRoles(apiId);
      toast.success(r.suggested ? `Marked ${r.suggested} endpoint(s) as admin-only` : "Nothing to suggest");
      await Promise.all([endpoints.reload(), matrix.reload()]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not suggest roles");
    } finally {
      setBusy(null);
    }
  }

  async function run() {
    setBusy("run");
    setError(null);
    try {
      const r = await api.runAuthzTest(apiId);
      if (r.findings) toast.warning(`${r.findings} function-level access issue(s) found`);
      else toast.success(`Checked ${r.tested_endpoints} endpoint(s): no issues`);
      await matrix.reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "The test failed");
    } finally {
      setBusy(null);
    }
  }

  const m = matrix.data;
  const ran = !!m?.ran_at;

  return (
    <div className="flex flex-col gap-6">
      <Section
        title="Expected roles"
        description="Say which role an endpoint needs. The test then calls it as each of your test identities and flags any lower role that gets through. Only GET and HEAD endpoints are tested."
      >
        <div className="flex flex-col gap-4">
          {canWrite && (
            <div className="flex flex-wrap gap-3">
              <Button variant="outline" disabled={busy !== null} onClick={() => void suggest()}>
                {busy === "suggest" ? "Suggesting…" : "Suggest from paths (/admin/…)"}
              </Button>
              <Button disabled={busy !== null || !authorized} onClick={() => void run()}>
                {busy === "run" ? "Testing…" : "Run access test"}
              </Button>
            </div>
          )}
          {!authorized && <p className="text-sm text-amber-600 dark:text-amber-400">Authorize this API for testing to run the access test.</p>}
          <ErrorText message={error} />
          {!endpoints.data?.length ? (
            <p className="text-sm text-muted-foreground">Add or import endpoints first.</p>
          ) : (
            <div className="-mx-5 max-h-96 overflow-auto">
              <Table>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead className={thClass}>Endpoint</TableHead>
                    <TableHead className={`${thClass} w-44`}>Minimum role</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {endpoints.data.map((e) => (
                    <TableRow key={e.id}>
                      <TableCell className={tdClass}>
                        <span className="flex items-center gap-2">
                          <MethodBadge method={e.method} />
                          <span className="font-mono text-xs">{e.path}</span>
                          {!SAFE.has(e.method) && e.min_role && <Badge tone="gray">not tested (changes data)</Badge>}
                        </span>
                      </TableCell>
                      <TableCell className={tdClass}>
                        <Select value={e.min_role ?? NONE} onValueChange={(v) => void setRole(e.id, v)} disabled={!canWrite}>
                          <SelectTrigger aria-label={`Minimum role for ${e.method} ${e.path}`} size="sm" className="w-36"><SelectValue /></SelectTrigger>
                          <SelectContent>
                            <SelectItem value={NONE}>Not set</SelectItem>
                            <SelectItem value="user">user</SelectItem>
                            <SelectItem value="manager">manager</SelectItem>
                            <SelectItem value="admin">admin</SelectItem>
                          </SelectContent>
                        </Select>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </div>
      </Section>

      <Section
        title="Access matrix"
        description={ran ? `Last run ${new Date(m!.ran_at!).toLocaleString()}. Green: allowed. Red: allowed although the role is too low. Grey: denied.` : "Run the access test to fill this in."}
      >
        {!m?.rows.length ? (
          <p className="text-sm text-muted-foreground">Set a minimum role on at least one endpoint.</p>
        ) : !m.identities.length ? (
          <p className="text-sm text-muted-foreground">Add test identities on the BOLA tab, each with its real role.</p>
        ) : (
          <div className="-mx-5 overflow-auto">
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead className={thClass}>Endpoint</TableHead>
                  <TableHead className={thClass}>Needs</TableHead>
                  {m.identities.map((i) => (
                    <TableHead key={i.id} className={`${thClass} text-center`}>
                      {i.label}
                      <span className="block text-[10px] font-normal normal-case text-muted-foreground">{i.role}</span>
                    </TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {m.rows.map((r) => (
                  <TableRow key={r.endpoint_id}>
                    <TableCell className={tdClass}>
                      <span className="flex items-center gap-2"><MethodBadge method={r.method} /><span className="font-mono text-xs">{r.path}</span></span>
                    </TableCell>
                    <TableCell className={tdClass}><Badge tone={r.min_role === "admin" ? "high" : "gray"}>{r.min_role}</Badge></TableCell>
                    {m.identities.map((i) => (
                      <TableCell key={i.id} className={`${tdClass} text-center`}>
                        <Cell status={r.cells[String(i.id)]} flagged={r.flagged.includes(i.id)} ran={ran} />
                      </TableCell>
                    ))}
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
