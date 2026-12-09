"use client";

import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { ExternalIcon } from "@/components/icons";
import { usePermissions } from "@/components/org-provider";
import { Badge, buttonClass, ErrorText } from "@/components/ui";

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5 border-b border-zinc-200 py-3 last:border-0 dark:border-zinc-800">
      <dt className="text-xs text-zinc-500">{label}</dt>
      <dd className="text-sm break-words">{children}</dd>
    </div>
  );
}

/** Quick view of one API (the slide-over from the inventory table). Endpoints, spec and tests live on the full page. */
export function ApiMeta({ id, onChanged, onDeleted }: { id: number; onChanged: () => void; onDeleted: () => void }) {
  const a = useFetch(() => api.getApi(id), id);
  const endpoints = useFetch(() => api.listEndpoints(id), id);
  const { canWrite, canAuthorize } = usePermissions();
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<unknown>, after: () => void | Promise<void>) {
    setError(null);
    try {
      await action();
      await after();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
    }
  }

  if (a.loading) return <div className="h-48 animate-pulse rounded-xl bg-zinc-100 dark:bg-zinc-800/50" aria-busy />;
  if (a.error || !a.data) return <ErrorText message={a.error ?? "API not found"} />;
  const x = a.data;
  const eps = endpoints.data ?? [];

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-lg font-semibold">{x.name}</h3>
          <Badge tone={x.authorized ? "green" : "red"}>{x.authorized ? "authorized" : "not authorized"}</Badge>
        </div>
        <p className="w-fit max-w-full truncate rounded-md bg-zinc-100 px-2 py-1 font-mono text-xs dark:bg-zinc-800/60">{x.base_url}</p>
      </div>

      <div className="grid grid-cols-3 gap-3 text-center">
        {[
          ["Endpoints", eps.length],
          ["Documented", eps.filter((e) => e.spec_status === "documented").length],
          ["Secured", eps.filter((e) => e.auth_required).length],
        ].map(([label, n]) => (
          <div key={String(label)} className="rounded-xl border border-zinc-200 py-3 dark:border-zinc-800">
            <div className="text-xl font-semibold">{n}</div>
            <div className="text-xs text-zinc-500">{label}</div>
          </div>
        ))}
      </div>

      <dl>
        <Row label="Environment">{x.environment}</Row>
        <Row label="Auth type">{x.auth_type}</Row>
        <Row label="Authorization">
          {x.authorized && x.authorized_at ? `Confirmed ${new Date(x.authorized_at).toLocaleString()}` : "Not confirmed: no test traffic can be sent"}
        </Row>
        <Row label="Notes">{x.notes || <span className="text-zinc-500">—</span>}</Row>
        <Row label="Registered">{new Date(x.created_at).toLocaleString()}</Row>
        <Row label="Last updated">{new Date(x.updated_at).toLocaleString()}</Row>
      </dl>

      <ErrorText message={error} />
      <div className="flex flex-wrap items-center gap-3">
        <Link href={`/apis/${id}`} className={`${buttonClass} gap-1.5`}>
          Open full details
          <ExternalIcon className="size-4" />
        </Link>
        {canWrite && (x.authorized || canAuthorize) && (
          <button
            className="rounded-lg border border-zinc-300 px-3.5 py-1.5 text-sm transition hover:border-accent hover:text-accent dark:border-zinc-700"
            onClick={() =>
              void run(() => api.updateApi(id, { authorized: !x.authorized }), async () => {
                await a.reload();
                onChanged();
              })
            }
          >
            {x.authorized ? "Revoke authorization" : "Mark as authorized"}
          </button>
        )}
        {canWrite && (
          <button
            className="ml-auto text-sm text-red-500 hover:underline"
            onClick={() => {
              if (confirm(`Delete ${x.name} and all its endpoints?`)) void run(() => api.deleteApi(id), onDeleted);
            }}
          >
            Delete
          </button>
        )}
      </div>
    </div>
  );
}
