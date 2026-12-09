"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { AuthTest } from "@/components/auth-test";
import { Drawer } from "@/components/drawer";
import { EndpointForm, METHODS } from "@/components/endpoint-form";
import { PlusIcon, SearchIcon, TrashIcon } from "@/components/icons";
import { JwtAnalyzer } from "@/components/jwt-analyzer";
import { usePermissions } from "@/components/org-provider";
import { SpecImport } from "@/components/spec-import";
import { Badge, buttonClass, ErrorText, inputClass, MethodBadge } from "@/components/ui";

type Tab = "endpoints" | "spec" | "tests";

export function ApiDetail({ id }: { id: number }) {
  const router = useRouter();
  const apiState = useFetch(() => api.getApi(id), id);
  const endpoints = useFetch(() => api.listEndpoints(id), id);
  const [actionError, setActionError] = useState<string | null>(null);
  const { canWrite, canAuthorize } = usePermissions();

  const [tab, setTab] = useState<Tab>("endpoints");
  const [drawer, setDrawer] = useState(false);
  const closeDrawer = useCallback(() => setDrawer(false), []);
  const [query, setQuery] = useState("");
  const [method, setMethod] = useState("");
  const [auth, setAuth] = useState("");
  const [spec, setSpec] = useState("");

  const list = useMemo(() => endpoints.data ?? [], [endpoints.data]);
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return list.filter(
      (e) =>
        (!q || e.path.toLowerCase().includes(q)) &&
        (!method || e.method === method) &&
        (!auth || (auth === "unknown" ? e.auth_required === null : (auth === "yes") === e.auth_required)) &&
        (!spec || e.spec_status === spec),
    );
  }, [list, query, method, auth, spec]);
  const filtering = !!(query || method || auth || spec);
  const clear = () => {
    setQuery("");
    setMethod("");
    setAuth("");
    setSpec("");
  };

  async function run(action: () => Promise<unknown>, after: () => void | Promise<void>) {
    setActionError(null);
    try {
      await action();
      await after();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Action failed");
    }
  }

  if (apiState.loading) return <div className="card h-48 animate-pulse" aria-busy />;
  if (apiState.error || !apiState.data) return <ErrorText message={apiState.error ?? "API not found"} />;
  const a = apiState.data;

  const tabs: { key: Tab; label: string; count?: number }[] = [
    { key: "endpoints", label: "Endpoints", count: list.length },
    { key: "spec", label: "Specification" },
    { key: "tests", label: "Security tests" },
  ];

  return (
    <div className="flex flex-col gap-6">
      <Link href="/apis" className="w-fit text-sm text-zinc-500 transition hover:text-foreground">
        ← API Inventory
      </Link>

      {/* Header */}
      <div className="card flex flex-wrap items-start gap-4 p-5">
        <span className="grid size-14 shrink-0 place-items-center rounded-2xl bg-linear-to-br from-accent to-accent-2 text-2xl font-semibold text-white shadow-lg shadow-indigo-500/25">
          {a.name.charAt(0).toUpperCase()}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="truncate text-2xl font-semibold tracking-tight">{a.name}</h1>
            <Badge tone={a.authorized ? "green" : "red"}>{a.authorized ? "authorized" : "not authorized"}</Badge>
            <Badge tone="gray">{a.environment}</Badge>
          </div>
          <p className="mt-1.5 truncate font-mono text-xs text-zinc-500">{a.base_url}</p>
          <p className="mt-1 text-xs text-zinc-500">
            {a.authorized && a.authorized_at
              ? `Authorization confirmed ${new Date(a.authorized_at).toLocaleString()}`
              : "Not authorized: no test traffic can be sent to this API"}
            {" · "}Auth type: {a.auth_type}
          </p>
        </div>
        {canWrite && (
          <div className="flex flex-wrap items-center gap-2">
            {(a.authorized || canAuthorize) && (
              <button
                className="rounded-lg border border-zinc-300 px-3.5 py-1.5 text-sm transition hover:border-accent hover:text-accent dark:border-zinc-700"
                onClick={() => void run(() => api.updateApi(id, { authorized: !a.authorized }), apiState.reload)}
              >
                {a.authorized ? "Revoke authorization" : "Mark as authorized"}
              </button>
            )}
            <button
              className="rounded-lg border border-red-500/40 px-3.5 py-1.5 text-sm text-red-500 transition hover:bg-red-500 hover:text-white"
              onClick={() => {
                if (confirm(`Delete ${a.name} and all its endpoints?`)) void run(() => api.deleteApi(id), () => router.push("/apis"));
              }}
            >
              Delete
            </button>
          </div>
        )}
      </div>
      <ErrorText message={actionError} />

      {/* Tabs */}
      <div role="tablist" className="flex gap-1 border-b border-zinc-200 dark:border-zinc-800">
        {tabs.map((t) => (
          <button
            key={t.key}
            role="tab"
            aria-selected={tab === t.key}
            onClick={() => setTab(t.key)}
            className={`-mb-px flex items-center gap-2 border-b-2 px-4 py-2.5 text-sm font-medium transition ${
              tab === t.key ? "border-accent text-accent dark:text-indigo-300" : "border-transparent text-zinc-500 hover:text-foreground"
            }`}
          >
            {t.label}
            {t.count !== undefined && <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-xs dark:bg-zinc-800">{t.count}</span>}
          </button>
        ))}
      </div>

      {tab === "endpoints" && (
        <section className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center gap-3">
            {canWrite && (
              <button className={`${buttonClass} gap-1.5`} onClick={() => setDrawer(true)}>
                <PlusIcon className="size-4" />
                Add endpoint
              </button>
            )}
            <div className="relative min-w-56 flex-1 sm:max-w-sm">
              <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-zinc-400" />
              <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search paths" aria-label="Search endpoints" className={`${inputClass} pl-9`} />
            </div>
            <select aria-label="Method" className={`${inputClass} w-auto`} value={method} onChange={(e) => setMethod(e.target.value)}>
              <option value="">All methods</option>
              {METHODS.map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
            <select aria-label="Authentication" className={`${inputClass} w-auto`} value={auth} onChange={(e) => setAuth(e.target.value)}>
              <option value="">Any auth</option>
              <option value="yes">Secured</option>
              <option value="no">No auth</option>
              <option value="unknown">Unknown</option>
            </select>
            <select aria-label="Specification status" className={`${inputClass} w-auto`} value={spec} onChange={(e) => setSpec(e.target.value)}>
              <option value="">Any spec status</option>
              <option value="documented">Documented</option>
              <option value="undocumented">Undocumented</option>
            </select>
            {filtering && (
              <button onClick={clear} className="text-sm text-accent underline-offset-4 hover:underline">
                Clear
              </button>
            )}
            <span className="ml-auto text-sm text-zinc-500">
              {filtering ? `${filtered.length} of ${list.length}` : list.length} endpoint{list.length === 1 ? "" : "s"}
            </span>
          </div>
          <ErrorText message={endpoints.error} />

          {!list.length ? (
            <div className="card flex flex-col items-center gap-2 px-6 py-14 text-center">
              <p className="font-medium">No endpoints yet</p>
              <p className="max-w-sm text-sm text-zinc-500">Import an OpenAPI specification, or add endpoints by hand.</p>
              <div className="mt-2 flex gap-2">
                <button className="rounded-lg border border-zinc-300 px-3.5 py-1.5 text-sm hover:border-accent hover:text-accent dark:border-zinc-700" onClick={() => setTab("spec")}>
                  Import a spec
                </button>
                {canWrite && (
                  <button className={buttonClass} onClick={() => setDrawer(true)}>
                    Add endpoint
                  </button>
                )}
              </div>
            </div>
          ) : !filtered.length ? (
            <div className="card px-6 py-12 text-center text-sm text-zinc-500">
              No endpoints match your search.{" "}
              <button onClick={clear} className="text-accent underline-offset-4 hover:underline">
                Clear filters
              </button>
            </div>
          ) : (
            <div className="card overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-zinc-500">
                  <tr>
                    <th>Method</th>
                    <th>Path</th>
                    <th>Auth</th>
                    <th>Source</th>
                    <th>Spec</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((ep) => (
                    <tr key={ep.id} className="border-t border-zinc-200 dark:border-zinc-800">
                      <td>
                        <MethodBadge method={ep.method} />
                      </td>
                      <td className="font-mono text-xs">{ep.path}</td>
                      <td>
                        <Badge tone={ep.auth_required === null ? "gray" : ep.auth_required ? "green" : "red"}>
                          {ep.auth_required === null ? "unknown" : ep.auth_required ? "secured" : "no auth"}
                        </Badge>
                      </td>
                      <td className="text-zinc-600 dark:text-zinc-400">{ep.source}</td>
                      <td>
                        <Badge tone={ep.spec_status === "documented" ? "green" : "medium"}>{ep.spec_status}</Badge>
                      </td>
                      <td className="text-right">
                        {canWrite && (
                          <button
                            aria-label={`Remove ${ep.method} ${ep.path}`}
                            title="Remove"
                            className="grid size-8 place-items-center rounded-lg text-zinc-400 transition hover:bg-red-500/10 hover:text-red-500"
                            onClick={() => {
                              if (confirm(`Remove ${ep.method} ${ep.path}?`)) void run(() => api.deleteEndpoint(id, ep.id), endpoints.reload);
                            }}
                          >
                            <TrashIcon className="size-4" />
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {tab === "spec" && (
        <SpecImport apiId={id} baseUrl={a.base_url} authorized={a.authorized} canWrite={canWrite} onImported={endpoints.reload} />
      )}

      {tab === "tests" && (
        <div className="grid items-start gap-6 xl:grid-cols-2">
          <AuthTest apiId={id} authorized={a.authorized} canWrite={canWrite} onDone={endpoints.reload} />
          <JwtAnalyzer apiId={id} authorized={a.authorized} canWrite={canWrite} endpoints={list} onDone={() => {}} />
        </div>
      )}

      <Drawer open={drawer} onClose={closeDrawer} title="Add an endpoint" description="Record an endpoint that is not in the specification.">
        <EndpointForm
          apiId={id}
          onCancel={closeDrawer}
          onAdded={() => {
            closeDrawer();
            void endpoints.reload();
          }}
        />
      </Drawer>
    </div>
  );
}
