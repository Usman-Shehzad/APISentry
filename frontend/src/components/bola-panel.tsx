"use client";

import { useCallback, useMemo, useState, type FormEvent } from "react";
import Link from "next/link";
import { toast } from "sonner";
import { api, type BolaRunSummary, type TestIdentity, type TestRole } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { ConfirmAction } from "@/components/confirm-action";
import { Drawer } from "@/components/drawer";
import { IconAction } from "@/components/icon-action";
import { PlusIcon, TrashIcon } from "@/components/icons";
import { Badge, ErrorText, Field, MethodBadge, Section, tdClass, thClass } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

function IdentityForm({ apiId, onDone, onCancel }: { apiId: number; onDone: () => void; onCancel: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [role, setRole] = useState("user");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await api.createTestIdentity(apiId, {
        label: String(f.get("label")),
        secret: String(f.get("secret")),
        header_name: String(f.get("header_name") || "Authorization"),
        token_prefix: String(f.get("token_prefix") ?? "Bearer "),
        role: role as TestRole,
      });
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add identity");
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <Field label="Label">
        <Input name="label" required placeholder="User A" />
      </Field>
      <Field label="Credential (token or secret)">
        <Input name="secret" required type="password" placeholder="eyJhbGci… or an API key" autoComplete="off" />
      </Field>
      <p className="-mt-1 text-xs text-muted-foreground">Stored encrypted and never shown again. Use disposable test accounts only.</p>
      <Field label="Role">
        <Select value={role} onValueChange={setRole}>
          <SelectTrigger aria-label="Role" className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="user">user</SelectItem>
            <SelectItem value="manager">manager</SelectItem>
            <SelectItem value="admin">admin</SelectItem>
          </SelectContent>
        </Select>
      </Field>
      <p className="-mt-1 text-xs text-muted-foreground">Used by the access matrix: which privilege level this account really has.</p>
      <div className="grid grid-cols-2 gap-4">
        <Field label="Header name">
          <Input name="header_name" defaultValue="Authorization" />
        </Field>
        <Field label="Value prefix">
          <Input name="token_prefix" defaultValue="Bearer " />
        </Field>
      </div>
      <div className="flex items-center justify-end gap-3 pt-2">
        <Button type="button" variant="ghost" onClick={onCancel}>Cancel</Button>
        <Button disabled={busy}>{busy ? "Saving…" : "Add identity"}</Button>
      </div>
      <ErrorText message={error} />
    </form>
  );
}

function ObjectRefForm({ apiId, identities, onDone, onCancel }: { apiId: number; identities: TestIdentity[]; onDone: () => void; onCancel: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [owner, setOwner] = useState(String(identities[0]?.id ?? ""));
  const [method, setMethod] = useState("GET");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await api.createObjectRef(apiId, { owner_identity_id: Number(owner), label: String(f.get("label")), path: String(f.get("path")), method });
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add object");
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <Field label="Owned by">
        <Select value={owner} onValueChange={setOwner}>
          <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent>
            {identities.map((i) => (<SelectItem key={i.id} value={String(i.id)}>{i.label}</SelectItem>))}
          </SelectContent>
        </Select>
      </Field>
      <Field label="Label">
        <Input name="label" required placeholder="A's vehicle location" />
      </Field>
      <div className="flex items-end gap-3">
        <div className="w-28">
          <Field label="Method">
            <Select value={method} onValueChange={setMethod}>
              <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="GET">GET</SelectItem>
                <SelectItem value="HEAD">HEAD</SelectItem>
              </SelectContent>
            </Select>
          </Field>
        </div>
        <div className="flex-1">
          <Field label="Path (the owner's own object)">
            <Input name="path" required className="font-mono" placeholder="/identity/api/v2/vehicle/{id}/location" />
          </Field>
        </div>
      </div>
      <div className="flex items-center justify-end gap-3 pt-2">
        <Button type="button" variant="ghost" onClick={onCancel}>Cancel</Button>
        <Button disabled={busy}>{busy ? "Saving…" : "Add object"}</Button>
      </div>
      <ErrorText message={error} />
    </form>
  );
}

export function BolaPanel({ apiId, authorized, canWrite }: { apiId: number; authorized: boolean; canWrite: boolean }) {
  const identities = useFetch(() => api.listTestIdentities(apiId), apiId);
  const objects = useFetch(() => api.listObjectRefs(apiId), apiId);
  const [idDrawer, setIdDrawer] = useState(false);
  const [objDrawer, setObjDrawer] = useState(false);
  const [result, setResult] = useState<BolaRunSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const idList = useMemo(() => identities.data ?? [], [identities.data]);
  const objList = objects.data ?? [];
  const ownerName = useCallback((oid: number) => idList.find((i) => i.id === oid)?.label ?? `#${oid}`, [idList]);

  async function del(fn: () => Promise<unknown>, reload: () => Promise<void>) {
    try {
      await fn();
      await reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Delete failed");
    }
  }

  async function run() {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult(await api.runBolaTest(apiId));
    } catch (e) {
      setError(e instanceof Error ? e.message : "BOLA test failed");
    } finally {
      setBusy(false);
    }
  }

  const ready = authorized && idList.length >= 2 && objList.length >= 1;

  return (
    <div className="flex flex-col gap-6">
      <Section
        title="Test identities"
        description="Two or more disposable accounts (User A, User B). Credentials are encrypted and never shown again."
        right={canWrite ? <Button size="sm" onClick={() => setIdDrawer(true)}><PlusIcon className="size-4" />Add identity</Button> : undefined}
      >
        {!idList.length ? (
          <p className="text-sm text-muted-foreground">No test identities yet.</p>
        ) : (
          <div className="-m-5">
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead className={thClass}>Label</TableHead>
                  <TableHead className={thClass}>Role</TableHead>
                  <TableHead className={thClass}>Header</TableHead>
                  <TableHead className={thClass}>Credential</TableHead>
                  <TableHead className={`${thClass} text-right`} />
                </TableRow>
              </TableHeader>
              <TableBody>
                {idList.map((i) => (
                  <TableRow key={i.id}>
                    <TableCell className={`${tdClass} font-medium`}>{i.label}</TableCell>
                    <TableCell className={tdClass}><Badge tone={i.role === "admin" ? "high" : "gray"}>{i.role}</Badge></TableCell>
                    <TableCell className={`${tdClass} font-mono text-xs text-muted-foreground`}>{i.header_name}: {i.token_prefix}…</TableCell>
                    <TableCell className={tdClass}><Badge tone={i.secret_set ? "green" : "red"}>{i.secret_set ? "stored" : "missing"}</Badge></TableCell>
                    <TableCell className={`${tdClass} text-right`}>
                      {canWrite && (
                        <ConfirmAction title={`Delete ${i.label}?`} description="Its object references are removed too." confirmLabel="Delete" onConfirm={() => void del(() => api.deleteTestIdentity(apiId, i.id), async () => { await identities.reload(); await objects.reload(); })}>
                          <IconAction label={`Delete ${i.label}`} destructive><TrashIcon className="size-4" /></IconAction>
                        </ConfirmAction>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </Section>

      <Section
        title="Objects to test"
        description="A concrete resource each identity owns. The test fetches it as the owner, then as every other identity."
        right={canWrite ? <Button size="sm" disabled={!idList.length} onClick={() => setObjDrawer(true)}><PlusIcon className="size-4" />Add object</Button> : undefined}
      >
        {!objList.length ? (
          <p className="text-sm text-muted-foreground">{idList.length ? "No objects yet." : "Add test identities first."}</p>
        ) : (
          <div className="-m-5">
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead className={thClass}>Label</TableHead>
                  <TableHead className={thClass}>Owner</TableHead>
                  <TableHead className={thClass}>Request</TableHead>
                  <TableHead className={`${thClass} text-right`} />
                </TableRow>
              </TableHeader>
              <TableBody>
                {objList.map((o) => (
                  <TableRow key={o.id}>
                    <TableCell className={`${tdClass} font-medium`}>{o.label}</TableCell>
                    <TableCell className={tdClass}>{ownerName(o.owner_identity_id)}</TableCell>
                    <TableCell className={tdClass}><span className="flex items-center gap-2"><MethodBadge method={o.method} /><span className="font-mono text-xs">{o.path}</span></span></TableCell>
                    <TableCell className={`${tdClass} text-right`}>
                      {canWrite && (
                        <ConfirmAction title="Remove this object?" description={`${o.method} ${o.path}`} confirmLabel="Remove" onConfirm={() => void del(() => api.deleteObjectRef(apiId, o.id), objects.reload)}>
                          <IconAction label={`Remove ${o.path}`} destructive><TrashIcon className="size-4" /></IconAction>
                        </ConfirmAction>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </Section>

      <Section title="Run BOLA test" description="Fetches each object as its owner, then as every other identity. GET/HEAD only.">
        {!authorized && <p className="mb-3 text-sm text-amber-600 dark:text-amber-400">Mark this API as authorized (admin) before testing: this sends real requests to it.</p>}
        {canWrite && (
          <Button disabled={busy || !ready} onClick={() => void run()}>{busy ? "Testing…" : "Run BOLA test"}</Button>
        )}
        {ready || <p className="mt-2 text-xs text-muted-foreground">Needs an authorized API, at least two identities, and at least one object.</p>}
        <ErrorText message={error} />
        {result && (
          <div className="mt-4 text-sm" role="status">
            <p>
              Compared <strong>{result.comparisons}</strong> owner/attacker pair(s) across {result.tested_objects} object(s):{" "}
              <strong className={result.findings ? "text-destructive" : ""}>{result.findings} suspected issue(s)</strong>
              {result.resolved > 0 && `, ${result.resolved} resolved`}.
            </p>
            <p className="text-muted-foreground">
              {result.no_baseline > 0 && `${result.no_baseline} object(s) skipped (owner could not fetch them). `}
              {result.unreachable > 0 && `${result.unreachable} request(s) failed to connect.`}
            </p>
            {result.findings > 0 && <Link href="/findings" className="text-brand underline underline-offset-4">View findings →</Link>}
          </div>
        )}
      </Section>

      <Drawer open={idDrawer} onClose={() => setIdDrawer(false)} title="Add test identity" description="A disposable account the BOLA engine will act as.">
        <IdentityForm apiId={apiId} onCancel={() => setIdDrawer(false)} onDone={() => { setIdDrawer(false); toast.success("Identity added"); void identities.reload(); }} />
      </Drawer>
      <Drawer open={objDrawer} onClose={() => setObjDrawer(false)} title="Add object to test" description="A resource one identity owns.">
        <ObjectRefForm apiId={apiId} identities={idList} onCancel={() => setObjDrawer(false)} onDone={() => { setObjDrawer(false); toast.success("Object added"); void objects.reload(); }} />
      </Drawer>
    </div>
  );
}
