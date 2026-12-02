"use client";

import Link from "next/link";
import { useState } from "react";
import { api, type FindingStatus, type Severity } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { Badge, ErrorText, inputClass } from "@/components/ui";

const SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "info"];
const STATUSES: FindingStatus[] = ["open", "confirmed", "false_positive", "fixed"];

export function FindingList() {
  const [severity, setSeverity] = useState<Severity | "">("");
  const [status, setStatus] = useState<FindingStatus | "">("");
  const { data, error, loading } = useFetch(
    () => api.listFindings({ severity, status }),
    `${severity}|${status}`,
  );
  const apis = useFetch(api.listApis);
  const apiNames = new Map(apis.data?.map((a) => [a.id, a.name]));

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap gap-3">
        <select
          aria-label="Severity"
          className={`${inputClass} w-auto`}
          value={severity}
          onChange={(e) => setSeverity(e.target.value as Severity | "")}
        >
          <option value="">All severities</option>
          {SEVERITIES.map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
        <select
          aria-label="Status"
          className={`${inputClass} w-auto`}
          value={status}
          onChange={(e) => setStatus(e.target.value as FindingStatus | "")}
        >
          <option value="">All statuses</option>
          {STATUSES.map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
        {data && <span className="self-center text-sm text-zinc-500">{data.total} finding(s)</span>}
      </div>
      <ErrorText message={error} />
      {loading ? (
        <p className="text-sm text-zinc-500">Loading…</p>
      ) : !data?.items.length ? (
        <p className="text-sm text-zinc-500">No findings.</p>
      ) : (
        <div className="card overflow-x-auto"><table className="w-full text-left text-sm">
          <thead className="text-zinc-500">
            <tr>
              <th className="py-2">Severity</th>
              <th>Finding</th>
              <th>Endpoint</th>
              <th>API</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((f) => (
              <tr key={f.id} className="border-t border-zinc-200 dark:border-zinc-800">
                <td className="py-2">
                  <Badge tone={f.severity}>{f.severity}</Badge>
                </td>
                <td>
                  <Link href={`/findings/${f.id}`} className="font-medium underline">
                    {f.title}
                  </Link>
                </td>
                <td className="font-mono text-xs">{f.method && f.path ? `${f.method} ${f.path}` : "—"}</td>
                <td>{apiNames.get(f.api_id) ?? f.api_id}</td>
                <td>{f.status.replace("_", " ")}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
    </div>
  );
}
