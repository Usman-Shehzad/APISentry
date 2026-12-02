"use client";

import type { ReactNode } from "react";
import { api, type Severity } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { BugIcon, CheckIcon, ServerIcon, ShieldIcon } from "@/components/icons";
import { ErrorText } from "@/components/ui";

const SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "info"];
const SEVERITY_BAR: Record<Severity, string> = {
  critical: "bg-red-500",
  high: "bg-orange-500",
  medium: "bg-amber-400",
  low: "bg-sky-500",
  info: "bg-zinc-400",
};

function Stat({
  label,
  value,
  icon,
  tint,
  warn,
}: {
  label: string;
  value: number;
  icon: ReactNode;
  tint: string;
  warn?: boolean;
}) {
  return (
    <div className="card flex items-center gap-4 p-5 transition hover:-translate-y-0.5 hover:shadow-md">
      <span className={`grid size-12 shrink-0 place-items-center rounded-xl ${tint}`}>{icon}</span>
      <div className="min-w-0">
        <div className={`text-3xl font-semibold tracking-tight ${warn && value > 0 ? "text-red-500" : ""}`}>{value}</div>
        <div className="truncate text-sm text-zinc-500">{label}</div>
      </div>
    </div>
  );
}

function Skeleton() {
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4" aria-busy>
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="card h-28 animate-pulse" />
      ))}
    </div>
  );
}

export function Overview() {
  const { data, error, loading } = useFetch(api.summary);
  const findings = useFetch(api.findingsSummary);
  if (error) return <ErrorText message={error} />;
  if (loading || !data) return <Skeleton />;

  const methods = Object.entries(data.endpoints_by_method);
  const total = findings.data?.total_unresolved ?? 0;

  return (
    <div className="flex flex-col gap-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="APIs registered" value={data.total_apis} icon={<ServerIcon />} tint="bg-indigo-500/12 text-indigo-500" />
        <Stat label="Authorized to test" value={data.authorized_apis} icon={<ShieldIcon />} tint="bg-emerald-500/12 text-emerald-500" />
        <Stat label="Endpoints" value={data.total_endpoints} icon={<CheckIcon />} tint="bg-sky-500/12 text-sky-500" />
        <Stat label="Unresolved findings" value={total} icon={<BugIcon />} tint="bg-rose-500/12 text-rose-500" warn />
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <section className="card flex flex-col gap-4 p-5 xl:col-span-2">
          <h2 className="font-medium">Unresolved findings by severity</h2>
          {total === 0 ? (
            <p className="text-sm text-zinc-500">Nothing unresolved. Findings will appear here after scans run.</p>
          ) : (
            <>
              <div className="flex h-3 overflow-hidden rounded-full bg-zinc-100 dark:bg-zinc-800">
                {SEVERITIES.map((sev) => {
                  const n = findings.data?.unresolved_by_severity[sev] ?? 0;
                  return n ? <div key={sev} className={SEVERITY_BAR[sev]} style={{ width: `${(n / total) * 100}%` }} title={`${sev} ${n}`} /> : null;
                })}
              </div>
              <ul className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                {SEVERITIES.map((sev) => (
                  <li key={sev} className="flex items-center gap-2 text-sm">
                    <span className={`size-2.5 rounded-full ${SEVERITY_BAR[sev]}`} />
                    <span className="capitalize text-zinc-500">{sev}</span>
                    <span className="ml-auto font-medium">{findings.data?.unresolved_by_severity[sev] ?? 0}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>

        <section className="card flex flex-col gap-3 p-5">
          <h2 className="font-medium">Endpoint hygiene</h2>
          <dl className="flex flex-col gap-2 text-sm">
            {[
              ["Marked unauthenticated", data.unauthenticated_endpoints, true],
              ["Auth unknown", data.unknown_auth_endpoints, false],
              ["Undocumented", data.undocumented_endpoints, false],
            ].map(([label, n, warn]) => (
              <div key={String(label)} className="flex items-center justify-between">
                <dt className="text-zinc-500">{label}</dt>
                <dd className={`font-medium ${warn && Number(n) > 0 ? "text-red-500" : ""}`}>{n}</dd>
              </div>
            ))}
          </dl>
          {methods.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-2 border-t border-zinc-200 pt-3 text-xs dark:border-zinc-800">
              {methods.map(([m, n]) => (
                <span key={m} className="rounded-md bg-accent/10 px-2 py-1 font-mono text-accent dark:text-indigo-300">
                  {m} {n}
                </span>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
