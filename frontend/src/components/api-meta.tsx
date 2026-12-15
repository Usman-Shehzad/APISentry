"use client";

import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { ConfirmAction } from "@/components/confirm-action";
import { ExternalIcon } from "@/components/icons";
import { usePermissions } from "@/components/org-provider";
import { Badge, ErrorText } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5 border-b py-3 last:border-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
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

  if (a.loading) return <Skeleton className="h-48 rounded-xl" />;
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
        <p className="w-fit max-w-full truncate rounded-md bg-muted px-2 py-1 font-mono text-xs">{x.base_url}</p>
      </div>

      <div className="grid grid-cols-3 gap-3 text-center">
        {[
          ["Endpoints", eps.length],
          ["Documented", eps.filter((e) => e.spec_status === "documented").length],
          ["Secured", eps.filter((e) => e.auth_required).length],
        ].map(([label, n]) => (
          <div key={String(label)} className="rounded-xl border py-3">
            <div className="text-xl font-semibold">{n}</div>
            <div className="text-xs text-muted-foreground">{label}</div>
          </div>
        ))}
      </div>

      <dl>
        <Row label="Environment">{x.environment}</Row>
        <Row label="Auth type">{x.auth_type}</Row>
        <Row label="Authorization">
          {x.authorized && x.authorized_at ? `Confirmed ${new Date(x.authorized_at).toLocaleString()}` : "Not confirmed: no test traffic can be sent"}
        </Row>
        <Row label="Notes">{x.notes || <span className="text-muted-foreground">—</span>}</Row>
        <Row label="Registered">{new Date(x.created_at).toLocaleString()}</Row>
        <Row label="Last updated">{new Date(x.updated_at).toLocaleString()}</Row>
      </dl>

      <ErrorText message={error} />
      <div className="flex flex-wrap items-center gap-3">
        <Button asChild>
          <Link href={`/apis/${id}`}>
            Open full details
            <ExternalIcon className="size-4" />
          </Link>
        </Button>
        {canWrite && (x.authorized || canAuthorize) && (
          <Button
            variant="outline"
            onClick={() =>
              void run(() => api.updateApi(id, { authorized: !x.authorized }), async () => {
                await a.reload();
                toast.success(x.authorized ? "Authorization revoked" : "API marked as authorized");
                onChanged();
              })
            }
          >
            {x.authorized ? "Revoke authorization" : "Mark as authorized"}
          </Button>
        )}
        {canWrite && (
          <ConfirmAction
            title={`Delete ${x.name}?`}
            description="This permanently deletes the API with all of its endpoints, specification and findings."
            confirmLabel="Delete API"
            onConfirm={() => void run(() => api.deleteApi(id), onDeleted)}
          >
            <Button variant="destructive" className="ml-auto">
              Delete
            </Button>
          </ConfirmAction>
        )}
      </div>
    </div>
  );
}
