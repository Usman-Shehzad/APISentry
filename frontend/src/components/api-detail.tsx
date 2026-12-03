"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { EndpointForm } from "@/components/endpoint-form";
import { usePermissions } from "@/components/org-provider";
import { AuthTest } from "@/components/auth-test";
import { JwtAnalyzer } from "@/components/jwt-analyzer";
import { SpecImport } from "@/components/spec-import";
import { Badge, ErrorText } from "@/components/ui";

export function ApiDetail({ id }: { id: number }) {
  const router = useRouter();
  const apiState = useFetch(() => api.getApi(id), id);
  const endpoints = useFetch(() => api.listEndpoints(id), id);
  const [actionError, setActionError] = useState<string | null>(null);
  const { canWrite, canAuthorize } = usePermissions();

  async function run(action: () => Promise<unknown>, after: () => void | Promise<void>) {
    setActionError(null);
    try {
      await action();
      await after();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Action failed");
    }
  }

  if (apiState.loading) return <p className="text-sm text-zinc-500">Loading…</p>;
  if (apiState.error || !apiState.data) return <ErrorText message={apiState.error ?? "API not found"} />;
  const a = apiState.data;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold">{a.name}</h1>
        <Badge tone={a.authorized ? "green" : "red"}>{a.authorized ? "authorized" : "not authorized"}</Badge>
        <span className="font-mono text-xs text-zinc-500">{a.base_url}</span>
      </div>
      {a.authorized && a.authorized_at && (
        <p className="text-xs text-zinc-500">
          Authorization confirmed {new Date(a.authorized_at).toLocaleString()}
        </p>
      )}
      {canWrite && (
        <div className="flex gap-3 text-sm">
          {(a.authorized || canAuthorize) && (
            <button
              className="underline"
              onClick={() => run(() => api.updateApi(id, { authorized: !a.authorized }), apiState.reload)}
            >
              {a.authorized ? "Revoke authorization" : "Mark as authorized"}
            </button>
          )}
          <button
            className="text-red-600 underline"
            onClick={() => {
              if (confirm(`Delete ${a.name} and all its endpoints?`))
                void run(() => api.deleteApi(id), () => router.push("/apis"));
            }}
          >
            Delete API
          </button>
        </div>
      )}
      <ErrorText message={actionError} />

      <AuthTest apiId={id} authorized={a.authorized} canWrite={canWrite} onDone={endpoints.reload} />
      <JwtAnalyzer apiId={id} authorized={a.authorized} canWrite={canWrite} endpoints={endpoints.data ?? []} onDone={() => {}} />
      <SpecImport
        apiId={id}
        baseUrl={a.base_url}
        authorized={a.authorized}
        canWrite={canWrite}
        onImported={endpoints.reload}
      />

      <section className="flex flex-col gap-4">
        <h2 className="font-medium">Endpoints</h2>
        {canWrite && <EndpointForm apiId={id} onAdded={endpoints.reload} />}
        <ErrorText message={endpoints.error} />
        {!endpoints.data?.length ? (
          <p className="text-sm text-zinc-500">No endpoints yet.</p>
        ) : (
          <div className="card overflow-x-auto"><table className="w-full text-left text-sm">
            <thead className="text-zinc-500">
              <tr>
                <th className="py-2">Method</th>
                <th>Path</th>
                <th>Auth</th>
                <th>Source</th>
                <th>Spec</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {endpoints.data.map((ep) => (
                <tr key={ep.id} className="border-t border-zinc-200 dark:border-zinc-800">
                  <td className="py-2 font-mono text-xs">{ep.method}</td>
                  <td className="font-mono text-xs">{ep.path}</td>
                  <td>{ep.auth_required === null ? "unknown" : ep.auth_required ? "yes" : "no"}</td>
                  <td>{ep.source}</td>
                  <td>{ep.spec_status}</td>
                  <td className="text-right">
                    {canWrite && (
                      <button
                        className="text-red-600 underline"
                        onClick={() => run(() => api.deleteEndpoint(id, ep.id), endpoints.reload)}
                      >
                        Remove
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table></div>
        )}
      </section>
    </div>
  );
}
