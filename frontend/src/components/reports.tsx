"use client";

import { useState } from "react";
import { toast } from "sonner";
import { api, downloadReport, type Report } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { usePermissions } from "@/components/org-provider";
import { ConfirmAction } from "@/components/confirm-action";
import { Badge, ErrorText, Field, Section, TableCard, tdClass, thClass } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

const ALL = "__all__";
const RISK_TONE = { Critical: "critical", High: "high", Moderate: "medium", Low: "low" } as const;

export function Reports() {
  const { canWrite } = usePermissions();
  const reports = useFetch(api.listReports);
  const apis = useFetch(api.listApis);
  const [scope, setScope] = useState(ALL);
  const [title, setTitle] = useState("");
  const [since, setSince] = useState("");
  const [resolved, setResolved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function generate() {
    setBusy(true);
    setError(null);
    try {
      await api.createReport({
        api_id: scope === ALL ? null : Number(scope),
        since: since ? new Date(`${since}T00:00:00Z`).toISOString() : null,
        include_resolved: resolved,
        title: title.trim() || null,
      });
      toast.success("Report generated");
      setTitle("");
      await reports.reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not generate the report");
    } finally {
      setBusy(false);
    }
  }

  async function download(r: Report, format: "pdf" | "html") {
    try {
      await downloadReport(r.id, format, r.title);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Download failed");
    }
  }

  async function remove(r: Report) {
    try {
      await api.deleteReport(r.id);
      await reports.reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not delete the report");
    }
  }

  return (
    <div className="flex flex-col gap-6">
      {canWrite && (
        <Section title="Generate a report" description="A snapshot of the current findings. Credentials in evidence are already redacted.">
          <div className="flex flex-col gap-4">
            <div className="grid gap-3 sm:grid-cols-3">
              <Field label="Scope">
                <Select value={scope} onValueChange={setScope}>
                  <SelectTrigger aria-label="Scope" className="w-full"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value={ALL}>All APIs</SelectItem>
                    {apis.data?.map((a) => <SelectItem key={a.id} value={String(a.id)}>{a.name}</SelectItem>)}
                  </SelectContent>
                </Select>
              </Field>
              <Field label="Findings seen since (optional)">
                <Input type="date" value={since} onChange={(e) => setSince(e.target.value)} />
              </Field>
              <Field label="Title (optional)">
                <Input value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} placeholder="Q4 security review" />
              </Field>
            </div>
            <Label className="gap-2 font-normal">
              <Checkbox checked={resolved} onCheckedChange={(v) => setResolved(v === true)} />
              Also list resolved findings
            </Label>
            <ErrorText message={error} />
            <div>
              <Button disabled={busy} onClick={() => void generate()}>{busy ? "Generating…" : "Generate report"}</Button>
            </div>
          </div>
        </Section>
      )}

      <TableCard>
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className={thClass}>Report</TableHead>
              <TableHead className={thClass}>Risk</TableHead>
              <TableHead className={thClass}>Unresolved</TableHead>
              <TableHead className={thClass}>Created</TableHead>
              <TableHead className={`${thClass} text-right`}>Download</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {!reports.data?.length ? (
              <TableRow className="hover:bg-transparent">
                <TableCell colSpan={5} className="py-10 text-center text-sm text-muted-foreground">
                  {reports.loading ? "Loading…" : "No reports yet."}
                </TableCell>
              </TableRow>
            ) : (
              reports.data.map((r) => (
                <TableRow key={r.id}>
                  <TableCell className={tdClass}>
                    <span className="font-medium">{r.title}</span>
                    <span className="block text-xs text-muted-foreground">{r.scope_label}</span>
                  </TableCell>
                  <TableCell className={tdClass}>
                    <Badge tone={RISK_TONE[r.summary.risk_label as keyof typeof RISK_TONE] ?? "gray"}>
                      {r.summary.risk_score} · {r.summary.risk_label}
                    </Badge>
                  </TableCell>
                  <TableCell className={tdClass}>{r.summary.unresolved}</TableCell>
                  <TableCell className={`${tdClass} text-muted-foreground`}>{new Date(r.created_at).toLocaleString()}</TableCell>
                  <TableCell className={`${tdClass} text-right`}>
                    <span className="inline-flex gap-2">
                      <Button size="sm" variant="outline" onClick={() => void download(r, "pdf")}>PDF</Button>
                      <Button size="sm" variant="outline" onClick={() => void download(r, "html")}>HTML</Button>
                      {canWrite && (
                        <ConfirmAction title="Delete this report?" description="The stored copy is removed. You can generate a new one any time." confirmLabel="Delete" onConfirm={() => void remove(r)}>
                          <Button size="sm" variant="ghost">Delete</Button>
                        </ConfirmAction>
                      )}
                    </span>
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </TableCard>
    </div>
  );
}
