"use client";

import { useState, type FormEvent } from "react";
import { toast } from "sonner";
import { api, ROLES, roleAtLeast, type InvitationCreated, type Member, type Role } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import { ConfirmAction } from "@/components/confirm-action";
import { useOrg } from "@/components/org-provider";
import { ErrorText, Field, RoleBadge, Section, tdClass, thClass } from "@/components/ui";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useFetch } from "@/lib/use-fetch";

function PersonAvatar({ name }: { name: string }) {
  return (
    <Avatar className="size-10">
      <AvatarFallback className="bg-linear-to-br from-brand to-brand-2 text-sm font-semibold text-white">
        {name.charAt(0).toUpperCase()}
      </AvatarFallback>
    </Avatar>
  );
}

export function OrgSettings() {
  const { user } = useAuth();
  const { current, reload } = useOrg();
  const orgId = current?.id ?? 0;
  const members = useFetch(() => api.listMembers(orgId), orgId);
  const isAdminNow = current ? roleAtLeast(current.role, "admin") : false;
  const invitations = useFetch(() => (isAdminNow ? api.listInvitations(orgId) : Promise.resolve([])), orgId);
  const [created, setCreated] = useState<InvitationCreated | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!current || !user) return null;
  const myRole = current.role;
  const isAdmin = roleAtLeast(myRole, "admin");

  async function run(action: () => Promise<unknown>, after?: () => Promise<void>, success?: string) {
    setError(null);
    try {
      await action();
      await (after ?? members.reload)();
      if (success) toast.success(success);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
    }
  }

  const canEdit = (m: Member) => isAdmin && m.user_id !== user.id && (m.role !== "owner" || myRole === "owner");
  const assignable = (myRole === "owner" ? ROLES : ROLES.filter((r) => r !== "owner")) as Role[];

  async function rename(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const name = String(new FormData(e.currentTarget).get("name") ?? "");
    await run(() => api.renameOrg(current!.id, name), () => reload(current!.id), "Organization renamed");
  }

  async function invite(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    setError(null);
    try {
      setCreated(await api.invite(orgId, String(f.get("email")), String(f.get("role")) as Role));
      form.reset();
      await invitations.reload();
      toast.success("Invitation created");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send invitation");
    }
  }

  const link = created ? `${window.location.origin}/invitations/accept?token=${encodeURIComponent(created.token)}` : "";

  async function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const name = String(new FormData(form).get("name") ?? "");
    setError(null);
    try {
      const org = await api.createOrg(name);
      form.reset();
      await reload(org.id); // switch to the new organization
      toast.success("Organization created");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create organization");
    }
  }

  const memberCount = members.data?.length ?? 0;

  return (
    <div className="flex flex-col gap-6">
      {/* Header */}
      <Card>
        <CardContent className="flex flex-wrap items-center gap-4">
        <span className="grid size-14 shrink-0 place-items-center rounded-2xl bg-linear-to-br from-brand to-brand-2 text-2xl font-semibold text-white shadow-lg shadow-indigo-500/25">
          {current.name.charAt(0).toUpperCase()}
        </span>
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-2xl font-semibold tracking-tight">{current.name}</h1>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <RoleBadge role={myRole} />
            <span>
              {memberCount} member{memberCount === 1 ? "" : "s"}
            </span>
            <span aria-hidden>·</span>
            <span>Created {new Date(current.created_at).toLocaleDateString()}</span>
          </p>
        </div>
        </CardContent>
      </Card>

      <ErrorText message={error} />

      <div className="grid items-start gap-6 xl:grid-cols-3">
        {/* Members */}
        <div className="xl:col-span-2">
          <Section title="Members" description="Everyone with access to this organization's APIs and findings.">
            <ErrorText message={members.error} />
            <div className="-m-5">
              <Table>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead className={thClass}>Member</TableHead>
                    <TableHead className={thClass}>Role</TableHead>
                    <TableHead className={`${thClass} text-right`}>Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {members.data?.map((m) => (
                    <TableRow key={m.user_id}>
                      <TableCell className={tdClass}>
                        <div className="flex items-center gap-3">
                          <PersonAvatar name={m.full_name || m.email} />
                          <div className="min-w-0">
                            <p className="truncate text-sm font-medium">
                              {m.full_name || m.email}
                              {m.user_id === user.id && <span className="ml-1.5 text-xs font-normal text-muted-foreground">(you)</span>}
                            </p>
                            <p className="truncate text-xs text-muted-foreground">{m.email}</p>
                          </div>
                        </div>
                      </TableCell>
                      <TableCell className={tdClass}>
                        {canEdit(m) ? (
                          <Select
                            value={m.role}
                            onValueChange={(v) => void run(() => api.setMemberRole(orgId, m.user_id, v as Role), undefined, "Role updated")}
                          >
                            <SelectTrigger aria-label={`Role for ${m.email}`} className="w-32 capitalize">
                              <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                              {assignable.map((r) => (
                                <SelectItem key={r} value={r} className="capitalize">
                                  {r}
                                </SelectItem>
                              ))}
                            </SelectContent>
                          </Select>
                        ) : (
                          <RoleBadge role={m.role} />
                        )}
                      </TableCell>
                      <TableCell className={`${tdClass} text-right`}>
                        {canEdit(m) && (
                          <ConfirmAction
                            title={`Remove ${m.email}?`}
                            description={`They will lose access to ${current.name} immediately.`}
                            confirmLabel="Remove"
                            onConfirm={() => void run(() => api.removeMember(orgId, m.user_id), undefined, "Member removed")}
                          >
                            <Button variant="ghost" size="sm" className="text-destructive hover:bg-destructive/10 hover:text-destructive">
                              Remove
                            </Button>
                          </ConfirmAction>
                        )}
                        {m.user_id === user.id && (
                          <ConfirmAction
                            title={`Leave ${current.name}?`}
                            description="You will lose access to this organization's APIs and findings."
                            confirmLabel="Leave"
                            onConfirm={() => void run(() => api.removeMember(orgId, user.id), () => reload())}
                          >
                            <Button variant="ghost" size="sm">
                              Leave
                            </Button>
                          </ConfirmAction>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </Section>
        </div>

        {/* Side column */}
        <div className="flex flex-col gap-6">
          {isAdmin && (
            <Section title="General" description="Rename this organization.">
              <form onSubmit={rename} className="flex items-end gap-3">
                <div className="flex-1">
                  <Field label="Organization name">
                    <Input name="name" defaultValue={current.name} required maxLength={100} />
                  </Field>
                </div>
                <Button>Save</Button>
              </form>
            </Section>
          )}

          {isAdmin && (
            <Section title="Invite a teammate" description="They get a single-use link that works only for their email.">
              <form onSubmit={invite} className="flex flex-col gap-3">
                <Field label="Email">
                  <Input name="email" type="email" required placeholder="teammate@company.com" />
                </Field>
                <div className="flex items-end gap-3">
                  <div className="flex-1">
                    <Field label="Role">
                      <Select name="role" defaultValue="analyst">
                        <SelectTrigger className="w-full capitalize">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          {assignable.map((r) => (
                            <SelectItem key={r} value={r} className="capitalize">
                              {r}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </Field>
                  </div>
                  <Button>Create invitation</Button>
                </div>
              </form>

              {created && (
                <div className="mt-4 rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-3 text-sm">
                  <p className="mb-2">
                    Share this link with <strong>{created.email}</strong>. It is shown only once and expires{" "}
                    {new Date(created.expires_at).toLocaleDateString()}.
                  </p>
                  <Input readOnly value={link} aria-label="Invitation link" className="font-mono text-xs" onFocus={(e) => e.currentTarget.select()} />
                </div>
              )}

              <ErrorText message={invitations.error} />
              {!!invitations.data?.length && (
                <div className="mt-4">
                  <p className="mb-1 text-xs font-medium tracking-wider text-muted-foreground uppercase">Pending</p>
                  <Table>
                    <TableHeader>
                      <TableRow className="hover:bg-transparent">
                        <TableHead className="h-9 px-2 text-xs">Email</TableHead>
                        <TableHead className="h-9 px-2 text-xs">Role</TableHead>
                        <TableHead className="h-9 px-2 text-xs">Expires</TableHead>
                        <TableHead className="h-9 px-2" />
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {invitations.data.map((i) => (
                        <TableRow key={i.id}>
                          <TableCell className="max-w-40 truncate px-2 py-2.5">{i.email}</TableCell>
                          <TableCell className="px-2 py-2.5">
                            <RoleBadge role={i.role} />
                          </TableCell>
                          <TableCell className="px-2 py-2.5 text-xs text-muted-foreground">{new Date(i.expires_at).toLocaleDateString()}</TableCell>
                          <TableCell className="px-2 py-2.5 text-right">
                            {(i.role !== "owner" || myRole === "owner") && (
                              <ConfirmAction
                                title={`Revoke the invitation for ${i.email}?`}
                                description="The link they were given will stop working."
                                confirmLabel="Revoke"
                                onConfirm={() => void run(() => api.revokeInvitation(orgId, i.id), invitations.reload, "Invitation revoked")}
                              >
                                <Button variant="ghost" size="sm" className="text-destructive hover:bg-destructive/10 hover:text-destructive">
                                  Revoke
                                </Button>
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
          )}

          <Section title="New organization" description="Create a separate workspace with its own APIs and members.">
            <form onSubmit={create} className="flex items-end gap-3">
              <div className="flex-1">
                <Field label="Name">
                  <Input name="name" required maxLength={100} placeholder="Acme Security" />
                </Field>
              </div>
              <Button>Create</Button>
            </form>
          </Section>
        </div>
      </div>

      {myRole === "owner" && (
        <Section title="Danger zone" description="This cannot be undone." danger>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-muted-foreground">
              Permanently delete <strong className="text-foreground">{current.name}</strong> with all of its APIs, findings and audit history.
            </p>
            <ConfirmAction
              title={`Delete ${current.name}?`}
              description="This permanently deletes the organization with all of its APIs, findings and audit history. It cannot be undone."
              confirmLabel="Delete organization"
              onConfirm={() => void run(() => api.deleteOrg(current.id), () => reload())}
            >
              <Button variant="destructive">Delete organization</Button>
            </ConfirmAction>
          </div>
        </Section>
      )}
    </div>
  );
}
