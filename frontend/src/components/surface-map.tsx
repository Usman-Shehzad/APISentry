"use client";

import { api, type SurfaceEndpoint } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { Badge, ErrorText } from "@/components/ui";

const SEV_RING: Record<string, string> = {
  critical: "border-red-500",
  high: "border-orange-500",
  medium: "border-amber-500",
  low: "border-blue-500",
  info: "border-zinc-400",
};

function Node({ e }: { e: SurfaceEndpoint }) {
  const ring = e.worst_severity ? SEV_RING[e.worst_severity] : "border-border";
  return (
    <li className={`flex flex-wrap items-center gap-2 rounded-md border-l-4 bg-card px-3 py-2 text-sm shadow-xs ${ring}`}>
      <span className="w-14 shrink-0 font-mono text-xs font-semibold">{e.method}</span>
      <span className="min-w-0 flex-1 break-all font-mono">{e.path}</span>
      {e.auth_required === false && <Badge tone="high">No auth</Badge>}
      {e.auth_required === true && <Badge tone="green">Auth</Badge>}
      {e.auth_required === null && <Badge tone="gray">Auth unknown</Badge>}
      {e.min_role && <Badge tone="gray">{e.min_role}+</Badge>}
      {!e.documented && <Badge tone="medium">Undocumented</Badge>}
      {e.open_findings > 0 && e.worst_severity && (
        <Badge tone={e.worst_severity as "high"}>{e.open_findings} {e.worst_severity}</Badge>
      )}
    </li>
  );
}

export function SurfaceMap({ apiId }: { apiId: number }) {
  const surface = useFetch(() => api.getSurface(apiId), apiId);
  const s = surface.data;
  if (!s) return <ErrorText message={surface.error} />;
  if (!s.total_endpoints) return <p className="text-sm text-muted-foreground">No endpoints yet. Add some or import an OpenAPI spec.</p>;
  const stats = [
    ["Endpoints", s.total_endpoints],
    ["Without authentication", s.unauthenticated],
    ["Auth unknown", s.auth_unknown],
    ["Undocumented", s.undocumented],
    ["With open findings", s.with_findings],
  ] as const;
  return (
    <div className="flex flex-col gap-6">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
        {stats.map(([label, n]) => (
          <div key={label} className="rounded-lg border bg-card p-3">
            <div className="text-2xl font-semibold">{n}</div>
            <div className="text-xs text-muted-foreground">{label}</div>
          </div>
        ))}
      </div>
      <div className="grid items-start gap-4 xl:grid-cols-2">
        {s.groups.map((g) => (
          <section key={g.name} className="rounded-lg border bg-muted/30 p-3">
            <header className="mb-2 flex items-center justify-between gap-2">
              <h3 className="font-mono text-sm font-semibold">{g.name === "/" ? "/ (root)" : `/${g.name}`}</h3>
              <span className="text-xs text-muted-foreground">
                {g.endpoints.length} endpoint(s){g.open_findings ? `, ${g.open_findings} open finding(s)` : ""}
              </span>
            </header>
            <ul className="flex flex-col gap-1.5">{g.endpoints.map((e) => <Node key={e.id} e={e} />)}</ul>
          </section>
        ))}
      </div>
      <p className="text-xs text-muted-foreground">The left edge shows the worst open finding on each endpoint (red critical, orange high, amber medium, blue low).</p>
    </div>
  );
}
