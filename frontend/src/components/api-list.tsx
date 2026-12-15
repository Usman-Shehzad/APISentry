"use client";

import { useCallback, useMemo, useState } from "react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { ApiForm, AUTH_TYPES, ENVIRONMENTS } from "@/components/api-form";
import { ApiMeta } from "@/components/api-meta";
import { Drawer } from "@/components/drawer";
import { FilterSelect } from "@/components/filter-select";
import { IconAction } from "@/components/icon-action";
import { EyeIcon, PlusIcon, SearchIcon } from "@/components/icons";
import { usePermissions } from "@/components/org-provider";
import { Badge, ErrorText } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

const th = "h-11 px-4 text-xs font-medium tracking-wider text-muted-foreground uppercase";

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
          <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by name, URL or notes"
            aria-label="Search APIs"
            className="pl-9"
          />
        </div>
        <FilterSelect label="Environment" value={environment} onChange={setEnvironment} allLabel="All environments" options={ENVIRONMENTS} />
        <FilterSelect label="Auth type" value={authType} onChange={setAuthType} allLabel="Any auth type" options={AUTH_TYPES} />
        <FilterSelect
          label="Authorization"
          value={status}
          onChange={setStatus}
          allLabel="Any status"
          options={[
            { value: "authorized", label: "Authorized" },
            { value: "unauthorized", label: "Not authorized" },
          ]}
        />
        {filtering && (
          <Button variant="link" onClick={clear} className="px-1">
            Clear
          </Button>
        )}
        <div className="ml-auto flex items-center gap-4">
          {data && (
            <span className="text-sm text-muted-foreground">
              {filtering ? `${filtered.length} of ${data.length}` : data.length} API{data.length === 1 ? "" : "s"}
            </span>
          )}
          {canWrite && (
            <Button onClick={() => setDrawerOpen(true)}>
              <PlusIcon className="size-4" />
              Register API
            </Button>
          )}
        </div>
      </div>

      {!canWrite && <p className="text-sm text-muted-foreground">You have read-only access in this organization.</p>}
      <ErrorText message={error} />

      {loading ? (
        <Skeleton className="h-40 rounded-xl" />
      ) : !data?.length ? (
        <div className="flex flex-col items-center gap-2 rounded-xl bg-card px-6 py-14 text-center ring-1 ring-foreground/10">
          <p className="font-medium">No APIs registered yet</p>
          <p className="max-w-sm text-sm text-muted-foreground">Register an API to track its endpoints and run security tests against it.</p>
          {canWrite && (
            <Button className="mt-2" onClick={() => setDrawerOpen(true)}>
              <PlusIcon className="size-4" />
              Register API
            </Button>
          )}
        </div>
      ) : !filtered.length ? (
        <div className="rounded-xl bg-card px-6 py-12 text-center text-sm text-muted-foreground ring-1 ring-foreground/10">
          No APIs match your search.{" "}
          <Button variant="link" onClick={clear} className="px-1">
            Clear filters
          </Button>
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl bg-card shadow-sm ring-1 ring-foreground/10">
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead className={th}>Name</TableHead>
                <TableHead className={th}>Base URL</TableHead>
                <TableHead className={th}>Env</TableHead>
                <TableHead className={th}>Auth</TableHead>
                <TableHead className={th}>Status</TableHead>
                <TableHead className={`${th} text-right`}>Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {filtered.map((a) => (
                <TableRow key={a.id}>
                  <TableCell className="px-4 py-3 font-medium">{a.name}</TableCell>
                  <TableCell className="px-4 py-3 font-mono text-xs text-muted-foreground">{a.base_url}</TableCell>
                  <TableCell className="px-4 py-3">
                    <Badge tone="gray">{a.environment}</Badge>
                  </TableCell>
                  <TableCell className="px-4 py-3 text-muted-foreground">{a.auth_type}</TableCell>
                  <TableCell className="px-4 py-3">
                    <Badge tone={a.authorized ? "green" : "red"}>{a.authorized ? "authorized" : "not authorized"}</Badge>
                  </TableCell>
                  <TableCell className="px-4 py-3 text-right">
                    <IconAction label={`View details of ${a.name}`} onClick={() => setSelected(a.id)}>
                      <EyeIcon className="size-[18px]" />
                    </IconAction>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}

      <Drawer open={drawerOpen} onClose={closeDrawer} title="Register an API" description="Add an API to your inventory so it can be analyzed and tested.">
        <ApiForm
          onCancel={closeDrawer}
          onCreated={() => {
            closeDrawer();
            toast.success("API registered");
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
              toast.success("API deleted");
              void reload();
            }}
          />
        )}
      </Drawer>
    </div>
  );
}
