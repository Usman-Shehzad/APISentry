"use client";

import { useCallback, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { ApiForm, AUTH_TYPES, ENVIRONMENTS } from "@/components/api-form";
import { ApiMeta } from "@/components/api-meta";
import { Drawer } from "@/components/drawer";
import { EyeIcon, PlusIcon, SearchIcon } from "@/components/icons";
import { usePermissions } from "@/components/org-provider";
import { Badge, buttonClass, ErrorText, inputClass } from "@/components/ui";

export function ApiList() {
  const { data, error, loading, reload } = useFetch(api.listApis);
  const { canWrite } = usePermissions();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const closeDrawer = useCallback(() => setDrawerOpen(false), []);
  const [selected, setSelected] = useState<number | null>(null);
  const closeSelected = useCallback(() => setSelected(null), []);

  const [query, setQuery] = useState("");
  const [environment, setEnvironment] = useState("");
  const [authType, setAuthType] = useState("");
  const [status, setStatus] = useState("");

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (data ?? []).filter(
      (a) =>
        (!q || a.name.toLowerCase().includes(q) || a.base_url.toLowerCase().includes(q) || (a.notes ?? "").toLowerCase().includes(q)) &&
        (!environment || a.environment === environment) &&
        (!authType || a.auth_type === authType) &&
        (!status || (status === "authorized") === a.authorized),
    );
  }, [data, query, environment, authType, status]);

  const filtering = !!(query || environment || authType || status);
  const clear = () => {
    setQuery("");
    setEnvironment("");
    setAuthType("");
    setStatus("");
  };

  return (
    <div className="flex flex-col gap-4">
      {/* Toolbar: search and filters on the left, count and the register button on the right */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative min-w-72 flex-1 sm:max-w-xl">
          <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-zinc-400" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by name, URL or notes"
            aria-label="Search APIs"
            className={`${inputClass} pl-9`}
          />
        </div>
        <select aria-label="Environment" className={`${inputClass} w-52`} value={environment} onChange={(e) => setEnvironment(e.target.value)}>
          <option value="">All environments</option>
          {ENVIRONMENTS.map((v) => (
            <option key={v}>{v}</option>
          ))}
        </select>
        <select aria-label="Auth type" className={`${inputClass} w-52`} value={authType} onChange={(e) => setAuthType(e.target.value)}>
          <option value="">Any auth type</option>
          {AUTH_TYPES.map((v) => (
            <option key={v}>{v}</option>
          ))}
        </select>
        <select aria-label="Authorization" className={`${inputClass} w-52`} value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">Any status</option>
          <option value="authorized">Authorized</option>
          <option value="unauthorized">Not authorized</option>
        </select>
        {filtering && (
          <button onClick={clear} className="text-sm text-accent underline-offset-4 hover:underline">
            Clear
          </button>
        )}
        <div className="ml-auto flex items-center gap-4">
          {data && (
            <span className="text-sm text-zinc-500">
              {filtering ? `${filtered.length} of ${data.length}` : data.length} API{data.length === 1 ? "" : "s"}
            </span>
          )}
          {canWrite && (
            <button className={`${buttonClass} gap-1.5`} onClick={() => setDrawerOpen(true)}>
              <PlusIcon className="size-4" />
              Register API
            </button>
          )}
        </div>
      </div>

      {!canWrite && <p className="text-sm text-zinc-500">You have read-only access in this organization.</p>}
      <ErrorText message={error} />

      {loading ? (
        <div className="card h-40 animate-pulse" aria-busy />
      ) : !data?.length ? (
        <div className="card flex flex-col items-center gap-2 px-6 py-14 text-center">
          <p className="font-medium">No APIs registered yet</p>
          <p className="max-w-sm text-sm text-zinc-500">Register an API to track its endpoints and run security tests against it.</p>
          {canWrite && (
            <button className={`${buttonClass} mt-2 gap-1.5`} onClick={() => setDrawerOpen(true)}>
              <PlusIcon className="size-4" />
              Register API
            </button>
          )}
        </div>
      ) : !filtered.length ? (
        <div className="card px-6 py-12 text-center text-sm text-zinc-500">
          No APIs match your search.{" "}
          <button onClick={clear} className="text-accent underline-offset-4 hover:underline">
            Clear filters
          </button>
        </div>
      ) : (
        <div className="card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-zinc-500">
              <tr>
                <th>Name</th>
                <th>Base URL</th>
                <th>Env</th>
                <th>Auth</th>
                <th>Status</th>
                <th className="text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((a) => (
                <tr key={a.id} className="border-t border-zinc-200 dark:border-zinc-800">
                  <td className="font-medium">{a.name}</td>
                  <td className="font-mono text-xs text-zinc-600 dark:text-zinc-400">{a.base_url}</td>
                  <td>
                    <Badge tone="gray">{a.environment}</Badge>
                  </td>
                  <td className="text-zinc-600 dark:text-zinc-400">{a.auth_type}</td>
                  <td>
                    <Badge tone={a.authorized ? "green" : "red"}>{a.authorized ? "authorized" : "not authorized"}</Badge>
                  </td>
                  <td className="text-right">
                    <button
                      onClick={() => setSelected(a.id)}
                      aria-label={`View details of ${a.name}`}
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

      <Drawer
        open={drawerOpen}
        onClose={closeDrawer}
        title="Register an API"
        description="Add an API to your inventory so it can be analyzed and tested."
      >
        <ApiForm
          onCancel={closeDrawer}
          onCreated={() => {
            closeDrawer();
            void reload();
          }}
        />
      </Drawer>

      <Drawer open={selected !== null} onClose={closeSelected} title="API details">
        {selected !== null && (
          <ApiMeta
            id={selected}
            onChanged={() => void reload()}
            onDeleted={() => {
              closeSelected();
              void reload();
            }}
          />
        )}
      </Drawer>
    </div>
  );
}
