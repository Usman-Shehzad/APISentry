"use client";

import { useCallback, useMemo, useState } from "react";
import { api, type FindingStatus, type Severity } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { Drawer } from "@/components/drawer";
import { FindingDetail } from "@/components/finding-detail";
import { EyeIcon, SearchIcon } from "@/components/icons";
import { Badge, ErrorText, inputClass, StatusBadge } from "@/components/ui";

const SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "info"];
const STATUSES: FindingStatus[] = ["open", "confirmed", "false_positive", "fixed"];

export function FindingList() {
  const [severity, setSeverity] = useState<Severity | "">("");
  const [status, setStatus] = useState<FindingStatus | "">("");
  const [apiId, setApiId] = useState("");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<number | null>(null);
  const closeDrawer = useCallback(() => setSelected(null), []);

  const { data, error, loading, reload } = useFetch(
    () => api.listFindings({ severity, status }),
    `${severity}|${status}`,
  );
  const apis = useFetch(api.listApis);
  const apiNames = useMemo(() => new Map(apis.data?.map((a) => [a.id, a.name])), [apis.data]);

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (data?.items ?? []).filter(
      (f) =>
        (!apiId || f.api_id === Number(apiId)) &&
        (!q ||
          f.title.toLowerCase().includes(q) ||
          (f.path ?? "").toLowerCase().includes(q) ||
          f.check_id.toLowerCase().includes(q)),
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
          <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-zinc-400" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search title, endpoint or check"
            aria-label="Search findings"
            className={`${inputClass} pl-9`}
          />
        </div>
        <select aria-label="Severity" className={`${inputClass} w-52`} value={severity} onChange={(e) => setSeverity(e.target.value as Severity | "")}>
          <option value="">All severities</option>
          {SEVERITIES.map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
        <select aria-label="Status" className={`${inputClass} w-52`} value={status} onChange={(e) => setStatus(e.target.value as FindingStatus | "")}>
          <option value="">All statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s.replace("_", " ")}
            </option>
          ))}
        </select>
        <select aria-label="API" className={`${inputClass} w-52`} value={apiId} onChange={(e) => setApiId(e.target.value)}>
          <option value="">All APIs</option>
          {apis.data?.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
        {filtering && (
          <button onClick={clear} className="text-sm text-accent underline-offset-4 hover:underline">
            Clear
          </button>
        )}
        {data && (
          <span className="ml-auto text-sm text-zinc-500">
            {filtering ? `${rows.length} of ${data.total}` : data.total} finding{data.total === 1 ? "" : "s"}
          </span>
        )}
      </div>

      <ErrorText message={error} />
      {loading ? (
        <div className="card h-40 animate-pulse" aria-busy />
      ) : !rows.length ? (
        <div className="card px-6 py-12 text-center text-sm text-zinc-500">
          {data?.items.length ? (
            <>
              No findings match your search.{" "}
              <button onClick={clear} className="text-accent underline-offset-4 hover:underline">
                Clear filters
              </button>
            </>
          ) : (
            "No findings yet. Import a specification or run a test on an API to create some."
          )}
        </div>
      ) : (
        <div className="card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-zinc-500">
              <tr>
                <th>Severity</th>
                <th>Finding</th>
                <th>Endpoint</th>
                <th>API</th>
                <th>Status</th>
                <th className="text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((f) => (
                <tr key={f.id} className="border-t border-zinc-200 dark:border-zinc-800">
                  <td>
                    <Badge tone={f.severity}>{f.severity}</Badge>
                  </td>
                  <td className="max-w-xl">
                    <span className="font-medium">{f.title}</span>
                  </td>
                  <td className="font-mono text-xs text-zinc-600 dark:text-zinc-400">{f.method && f.path ? `${f.method} ${f.path}` : "—"}</td>
                  <td className="text-zinc-600 dark:text-zinc-400">{apiNames.get(f.api_id) ?? f.api_id}</td>
                  <td>
                    <StatusBadge status={f.status} />
                  </td>
                  <td className="text-right">
                    <button
                      onClick={() => setSelected(f.id)}
                      aria-label={`View details of finding: ${f.title}`}
                      title="View details"
                      className="inline-grid size-8 place-items-center rounded-lg text-zinc-400 transition hover:bg-accent/10 hover:text-accent"
                    >
                      <EyeIcon className="size-[18px]" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && data.total > data.items.length && (
        <p className="text-xs text-zinc-500">Showing the first {data.items.length} of {data.total}. Narrow the filters to see the rest.</p>
      )}

      <Drawer open={selected !== null} onClose={closeDrawer} title="Finding details" size="lg">
        {selected !== null && <FindingDetail id={selected} compact onChanged={() => void reload()} />}
      </Drawer>
    </div>
  );
}
