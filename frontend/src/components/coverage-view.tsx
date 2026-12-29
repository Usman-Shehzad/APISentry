"use client";

import Link from "next/link";
import { useState } from "react";
import { api, type CategoryCoverage } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { MODULE_LABELS } from "@/components/scan-progress";
import { Badge, ErrorText, Field, TableCard, tdClass, thClass } from "@/components/ui";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

const ALL = "__all__";
const SEVERITIES = ["critical", "high", "medium", "low", "info"] as const;

const STATE = {
  findings: { tone: "high", label: "Open findings" },
  clear: { tone: "green", label: "Checked, nothing open" },
  untested: { tone: "gray", label: "Not run yet" },
  not_covered: { tone: "gray", label: "No automated check" },
} as const;

const label = (m: string) => MODULE_LABELS[m] ?? m;

function Row({ c, apiId, apis }: { c: CategoryCoverage; apiId: number | null; apis: number }) {
  const state = STATE[c.state];
  return (
    <TableRow>
      <TableCell className={tdClass}>
        <div className="font-medium">{c.key}</div>
        <div className="text-sm text-muted-foreground">{c.name}</div>
      </TableCell>
      <TableCell className={tdClass}><Badge tone={state.tone}>{state.label}</Badge></TableCell>
      <TableCell className={tdClass}>
        {c.modules.length ? (
          <div className="flex flex-wrap gap-1">
            {c.modules.map((m) => (
              <Badge key={m} tone={c.modules_run.includes(m) ? "green" : "gray"}>{label(m)}</Badge>
            ))}
          </div>
        ) : (
          <span className="text-sm text-muted-foreground">Needs manual review</span>
        )}
        {c.modules.length > 0 && !apiId && apis > 0 && (
          <div className="mt-1 text-xs text-muted-foreground">Run on {c.apis_tested} of {apis} API(s)</div>
        )}
      </TableCell>
      <TableCell className={tdClass}>
        {c.unresolved_total ? (
          <Link href="/findings" className="flex flex-wrap gap-1">
            {SEVERITIES.filter((s) => c.unresolved[s]).map((s) => (
              <Badge key={s} tone={s}>{c.unresolved[s]} {s}</Badge>
            ))}
          </Link>
        ) : (
          <span className="text-sm text-muted-foreground">0</span>
        )}
      </TableCell>
    </TableRow>
  );
}

export function CoverageView() {
  const apis = useFetch(api.listApis);
  const [scope, setScope] = useState(ALL);
  const apiId = scope === ALL ? null : Number(scope);
  const coverage = useFetch(() => api.getCoverage(apiId), scope);

  return (
    <div className="flex flex-col gap-4">
      <Field label="Scope">
        <Select value={scope} onValueChange={setScope}>
          <SelectTrigger aria-label="Scope" className="w-full sm:w-72"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>All APIs</SelectItem>
            {apis.data?.map((a) => <SelectItem key={a.id} value={String(a.id)}>{a.name}</SelectItem>)}
          </SelectContent>
        </Select>
      </Field>
      <ErrorText message={coverage.error} />
      {coverage.data && (
        <TableCard>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className={thClass}>Category</TableHead>
                <TableHead className={thClass}>Status</TableHead>
                <TableHead className={thClass}>Checked by</TableHead>
                <TableHead className={thClass}>Unresolved</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {coverage.data.categories.map((c) => (
                <Row key={c.key} c={c} apiId={apiId} apis={coverage.data!.apis_in_scope} />
              ))}
            </TableBody>
          </Table>
        </TableCard>
      )}
      <p className="text-sm text-muted-foreground">
        Green modules have completed in at least one scan. Categories without a module need manual review. A clean result
        means these checks found nothing, not that the category is secure.
      </p>
    </div>
  );
}
