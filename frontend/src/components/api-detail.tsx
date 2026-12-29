"use client";

import { useRouter } from "next/navigation";
import { useCallback, useMemo, useState } from "react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { AuthTest } from "@/components/auth-test";
import { BolaPanel } from "@/components/bola-panel";
import { AuthzPanel } from "@/components/authz-panel";
import { ExposureTest } from "@/components/exposure-test";
import { SurfaceMap } from "@/components/surface-map";
import { ZapScan } from "@/components/zap-scan";
import { FuzzTest } from "@/components/fuzz-test";
import { RateLimitTest } from "@/components/rate-limit-test";
import { ScanPanel } from "@/components/scan-panel";
import { ConfirmAction } from "@/components/confirm-action";
import { Drawer } from "@/components/drawer";
import { EndpointForm, METHODS } from "@/components/endpoint-form";
import { FilterSelect } from "@/components/filter-select";
import { IconAction } from "@/components/icon-action";
import { PlusIcon, SearchIcon, TrashIcon } from "@/components/icons";
import { JwtAnalyzer } from "@/components/jwt-analyzer";
import { usePermissions } from "@/components/org-provider";
import { SpecImport } from "@/components/spec-import";
import { Badge, ErrorText, MethodBadge, TableCard, tdClass, thClass } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export function ApiDetail({ id }: { id: number }) {
  const router = useRouter();
  const apiState = useFetch(() => api.getApi(id), id);
  const endpoints = useFetch(() => api.listEndpoints(id), id);
  const [actionError, setActionError] = useState<string | null>(null);
  const { canWrite, canAuthorize } = usePermissions();

  const [tab, setTab] = useState("endpoints");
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

  if (apiState.loading) return <Skeleton className="h-48 rounded-xl" />;
  if (apiState.error || !apiState.data) return <ErrorText message={apiState.error ?? "API not found"} />;
  const a = apiState.data;

  return (
    <div className="flex flex-col gap-6">
      {/* Header */}
      <Card>
        <CardContent className="flex flex-wrap items-center gap-4">
        <span className="grid size-14 shrink-0 place-items-center rounded-2xl bg-linear-to-br from-brand to-brand-2 text-2xl font-semibold text-white shadow-lg shadow-indigo-500/25">
          {a.name.charAt(0).toUpperCase()}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="truncate text-2xl font-semibold tracking-tight">{a.name}</h1>
            <Badge tone={a.authorized ? "green" : "red"}>{a.authorized ? "authorized" : "not authorized"}</Badge>
            <Badge tone="gray">{a.environment}</Badge>
          </div>
          <p className="mt-1.5 truncate font-mono text-xs text-muted-foreground">{a.base_url}</p>
          <p className="mt-1 text-xs text-muted-foreground">
            {a.authorized && a.authorized_at
              ? `Authorization confirmed ${new Date(a.authorized_at).toLocaleString()}`
              : "Not authorized: no test traffic can be sent to this API"}
            {" · "}Auth type: {a.auth_type}
          </p>
        </div>
        {canWrite && (
          <div className="flex flex-wrap items-center gap-2">
            {(a.authorized || canAuthorize) && (
              <Button
                variant="outline"
                onClick={() =>
                  void run(() => api.updateApi(id, { authorized: !a.authorized }), async () => {
                    await apiState.reload();
                    toast.success(a.authorized ? "Authorization revoked" : "API marked as authorized");
                  })
                }
              >
                {a.authorized ? "Revoke authorization" : "Mark as authorized"}
              </Button>
            )}
            <ConfirmAction
              title={`Delete ${a.name}?`}
              description="This permanently deletes the API with all of its endpoints, specification and findings."
              confirmLabel="Delete API"
              onConfirm={() =>
                void run(() => api.deleteApi(id), () => {
                  toast.success("API deleted");
                  router.push("/apis");
                })
              }
            >
              <Button variant="destructive">Delete</Button>
            </ConfirmAction>
          </div>
        )}
        </CardContent>
      </Card>
      <ErrorText message={actionError} />

      <Tabs value={tab} onValueChange={setTab} className="gap-6">
        <TabsList variant="line" className="h-auto w-full justify-start gap-2 border-b p-0">
          <TabsTrigger value="endpoints" className="h-10 flex-none px-4">
            Endpoints
            <span className="rounded-full bg-muted px-2 py-0.5 text-xs">{list.length}</span>
          </TabsTrigger>
          <TabsTrigger value="spec" className="h-10 flex-none px-4">
            Specification
          </TabsTrigger>
          <TabsTrigger value="tests" className="h-10 flex-none px-4">
            Security tests
          </TabsTrigger>
          <TabsTrigger value="bola" className="h-10 flex-none px-4">
            BOLA
          </TabsTrigger>
          <TabsTrigger value="authz" className="h-10 flex-none px-4">
            Access matrix
          </TabsTrigger>
          <TabsTrigger value="surface" className="h-10 flex-none px-4">
            Attack surface
          </TabsTrigger>
          <TabsTrigger value="scan" className="h-10 flex-none px-4">
            Scan
          </TabsTrigger>
        </TabsList>

        <TabsContent value="endpoints" className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative min-w-72 flex-1 sm:max-w-xl">
              <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search paths" aria-label="Search endpoints" className="pl-9" />
            </div>
            <FilterSelect label="Method" value={method} onChange={setMethod} allLabel="All methods" options={METHODS} className="w-48" />
            <FilterSelect
              label="Authentication"
              value={auth}
              onChange={setAuth}
              allLabel="Any auth"
              className="w-48"
              options={[
                { value: "yes", label: "Secured" },
                { value: "no", label: "No auth" },
                { value: "unknown", label: "Unknown" },
              ]}
            />
            <FilterSelect
              label="Specification status"
              value={spec}
              onChange={setSpec}
              allLabel="Any spec status"
              className="w-48"
              options={[
                { value: "documented", label: "Documented" },
                { value: "undocumented", label: "Undocumented" },
              ]}
            />
            {filtering && (
              <Button variant="link" onClick={clear} className="px-1">
                Clear
              </Button>
            )}
            <div className="ml-auto flex items-center gap-4">
              <span className="text-sm text-muted-foreground">
                {filtering ? `${filtered.length} of ${list.length}` : list.length} endpoint{list.length === 1 ? "" : "s"}
              </span>
              {canWrite && (
                <Button onClick={() => setDrawer(true)}>
                  <PlusIcon className="size-4" />
                  Add endpoint
                </Button>
              )}
            </div>
          </div>
          <ErrorText message={endpoints.error} />

          {!list.length ? (
            <div className="flex flex-col items-center gap-2 rounded-xl bg-card px-6 py-14 text-center ring-1 ring-foreground/10">
              <p className="font-medium">No endpoints yet</p>
              <p className="max-w-sm text-sm text-muted-foreground">Import an OpenAPI specification, or add endpoints by hand.</p>
              <div className="mt-2 flex gap-2">
                <Button variant="outline" onClick={() => setTab("spec")}>
                  Import a spec
                </Button>
                {canWrite && <Button onClick={() => setDrawer(true)}>Add endpoint</Button>}
              </div>
            </div>
          ) : !filtered.length ? (
            <div className="rounded-xl bg-card px-6 py-12 text-center text-sm text-muted-foreground ring-1 ring-foreground/10">
              No endpoints match your search.{" "}
              <Button variant="link" onClick={clear} className="px-1">
                Clear filters
              </Button>
            </div>
          ) : (
            <TableCard>
              <Table>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead className={thClass}>Method</TableHead>
                    <TableHead className={thClass}>Path</TableHead>
                    <TableHead className={thClass}>Auth</TableHead>
                    <TableHead className={thClass}>Source</TableHead>
                    <TableHead className={thClass}>Spec</TableHead>
                    <TableHead className={thClass} />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {filtered.map((ep) => (
                    <TableRow key={ep.id}>
                      <TableCell className={tdClass}>
                        <MethodBadge method={ep.method} />
                      </TableCell>
                      <TableCell className={`${tdClass} font-mono text-xs`}>{ep.path}</TableCell>
                      <TableCell className={tdClass}>
                        <Badge tone={ep.auth_required === null ? "gray" : ep.auth_required ? "green" : "red"}>
                          {ep.auth_required === null ? "unknown" : ep.auth_required ? "secured" : "no auth"}
                        </Badge>
                      </TableCell>
                      <TableCell className={`${tdClass} text-muted-foreground`}>{ep.source}</TableCell>
                      <TableCell className={tdClass}>
                        <Badge tone={ep.spec_status === "documented" ? "green" : "medium"}>{ep.spec_status}</Badge>
                      </TableCell>
                      <TableCell className={`${tdClass} text-right`}>
                        {canWrite && (
                          <ConfirmAction
                            title="Remove this endpoint?"
                            description={`${ep.method} ${ep.path} will be removed from the inventory.`}
                            confirmLabel="Remove"
                            onConfirm={() => void run(() => api.deleteEndpoint(id, ep.id), endpoints.reload)}
                          >
                            <IconAction label={`Remove ${ep.method} ${ep.path}`} destructive>
                              <TrashIcon className="size-4" />
                            </IconAction>
                          </ConfirmAction>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
          </TableCard>
          )}
        </TabsContent>

        <TabsContent value="spec">
          <SpecImport apiId={id} baseUrl={a.base_url} authorized={a.authorized} canWrite={canWrite} onImported={endpoints.reload} />
        </TabsContent>

        <TabsContent value="tests">
          <div className="grid items-start gap-6 xl:grid-cols-2">
            <AuthTest apiId={id} authorized={a.authorized} canWrite={canWrite} onDone={endpoints.reload} />
            <JwtAnalyzer apiId={id} authorized={a.authorized} canWrite={canWrite} endpoints={list} onDone={() => {}} />
            <ExposureTest apiId={id} authorized={a.authorized} canWrite={canWrite} onDone={() => {}} />
            <FuzzTest apiId={id} authorized={a.authorized} canWrite={canWrite} onDone={() => {}} />
            <ZapScan apiId={id} authorized={a.authorized} canWrite={canWrite} />
            <RateLimitTest apiId={id} authorized={a.authorized} canWrite={canWrite} endpoints={list} />
          </div>
        </TabsContent>

        <TabsContent value="bola">
          <BolaPanel apiId={id} authorized={a.authorized} canWrite={canWrite} />
        </TabsContent>

        <TabsContent value="authz">
          <AuthzPanel apiId={id} authorized={a.authorized} canWrite={canWrite} />
        </TabsContent>

        <TabsContent value="surface">
          <SurfaceMap apiId={id} />
        </TabsContent>

        <TabsContent value="scan">
          <ScanPanel apiId={id} authorized={a.authorized} canWrite={canWrite} />
        </TabsContent>
      </Tabs>

      <Drawer open={drawer} onClose={closeDrawer} title="Add an endpoint" description="Record an endpoint that is not in the specification.">
        <EndpointForm
          apiId={id}
          onCancel={closeDrawer}
          onAdded={() => {
            closeDrawer();
            toast.success("Endpoint added");
            void endpoints.reload();
          }}
        />
      </Drawer>
    </div>
  );
}
