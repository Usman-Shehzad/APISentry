"use client";

import { useCallback, useMemo, useState } from "react";
import { api, type FindingStatus, type Severity } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { Drawer } from "@/components/drawer";
import { FilterSelect } from "@/components/filter-select";
import { FindingDetail } from "@/components/finding-detail";
import { IconAction } from "@/components/icon-action";
import { EyeIcon, SearchIcon } from "@/components/icons";
import { Badge, ErrorText, StatusBadge, TableCard, tdClass, thClass } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

const SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "info"];
const STATUSES: FindingStatus[] = ["open", "confirmed", "false_positive", "fixed"];
export function FindingList() {
  const [severity, setSeverity] = useState("");
  const [status, setStatus] = useState("");
  const [apiId, setApiId] = useState("");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<number | null>(null);
  const closeDrawer = useCallback(() => setSelected(null), []);

  const { data, error, loading, reload } = useFetch(
    () => api.listFindings({ severity: severity as Severity | "", status: status as FindingStatus | "" }),
    `${severity}|${status}`,
  );
  const apis = useFetch(api.listApis);
  const apiNames = useMemo(() => new Map(apis.data?.map((a) => [a.id, a.name])), [apis.data]);

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (data?.items ?? []).filter(
      (f) =>
        (!apiId || f.api_id === Number(apiId)) &&
        (!q || f.title.toLowerCase().includes(q) || (f.path ?? "").toLowerCase().includes(q) || f.check_id.toLowerCase().includes(q)),
    );
  }, [data, apiId, query]);

  const filtering = !!(severity || status || apiId || query);
  const clear = () => {
    setSeverity("");
    setStatus("");
    setApiId("");
    setQuery("");
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative min-w-72 flex-1 sm:max-w-xl">
          <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search title, endpoint or check"
            aria-label="Search findings"
            className="pl-9"
          />
        </div>
        <FilterSelect label="Severity" value={severity} onChange={setSeverity} allLabel="All severities" options={SEVERITIES} />
        <FilterSelect
          label="Status"
          value={status}
          onChange={setStatus}
          allLabel="All statuses"
          options={STATUSES.map((s) => ({ value: s, label: s.replace("_", " ") }))}
        />
        <FilterSelect
          label="API"
          value={apiId}
          onChange={setApiId}
          allLabel="All APIs"
          options={(apis.data ?? []).map((a) => ({ value: String(a.id), label: a.name }))}
        />
        {filtering && (
          <Button variant="link" onClick={clear} className="px-1">
            Clear
          </Button>
        )}
        {data && (
          <span className="ml-auto text-sm text-muted-foreground">
            {filtering ? `${rows.length} of ${data.total}` : data.total} finding{data.total === 1 ? "" : "s"}
          </span>
        )}
      </div>

      <ErrorText message={error} />
      {loading ? (
        <Skeleton className="h-40 rounded-xl" />
      ) : !rows.length ? (
        <div className="rounded-xl bg-card px-6 py-12 text-center text-sm text-muted-foreground ring-1 ring-foreground/10">
          {data?.items.length ? (
            <>
              No findings match your search.{" "}
              <Button variant="link" onClick={clear} className="px-1">
                Clear filters
              </Button>
            </>
          ) : (
            "No findings yet. Import a specification or run a test on an API to create some."
          )}
        </div>
      ) : (
        <TableCard>
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead className={thClass}>Severity</TableHead>
                <TableHead className={thClass}>Finding</TableHead>
                <TableHead className={thClass}>Endpoint</TableHead>
                <TableHead className={thClass}>API</TableHead>
                <TableHead className={thClass}>Status</TableHead>
                <TableHead className={`${thClass} text-right`}>Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((f) => (
                <TableRow key={f.id}>
                  <TableCell className={tdClass}>
                    <Badge tone={f.severity}>{f.severity}</Badge>
                  </TableCell>
                  <TableCell className="max-w-xl TDPLACEHOLDER font-medium whitespace-normal">{f.title}</TableCell>
                  <TableCell className={`${tdClass} font-mono text-xs text-muted-foreground`}>{f.method && f.path ? `${f.method} ${f.path}` : "—"}</TableCell>
                  <TableCell className={`${tdClass} text-muted-foreground`}>{apiNames.get(f.api_id) ?? f.api_id}</TableCell>
                  <TableCell className={tdClass}>
                    <span className="flex items-center gap-1.5"><StatusBadge status={f.status} />{f.regression_count > 0 && f.status !== "fixed" && <Badge tone="red">regressed</Badge>}</span>
                  </TableCell>
                  <TableCell className={`${tdClass} text-right`}>
                    <IconAction label={`View details of finding: ${f.title}`} onClick={() => setSelected(f.id)}>
                      <EyeIcon className="size-[18px]" />
                    </IconAction>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          </TableCard>
      )}
      {data && data.total > data.items.length && (
        <p className="text-xs text-muted-foreground">Showing the first {data.items.length} of {data.total}. Narrow the filters to see the rest.</p>
      )}

      <Drawer open={selected !== null} onClose={closeDrawer} title="Finding details" size="lg">
        {selected !== null && <FindingDetail id={selected} compact onChanged={() => void reload()} />}
      </Drawer>
    </div>
  );
}
