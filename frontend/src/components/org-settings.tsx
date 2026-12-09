"use client";

import { useState, type FormEvent, type ReactNode } from "react";
import { api, ROLES, roleAtLeast, type InvitationCreated, type Member, type Role } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import { useOrg } from "@/components/org-provider";
import { useFetch } from "@/lib/use-fetch";
import { buttonClass, ErrorText, Field, inputClass, RoleBadge } from "@/components/ui";

function Section({
  title,
  description,
  right,
  danger = false,
  children,
}: {
  title: string;
  description?: string;
  right?: ReactNode;
  danger?: boolean;
  children: ReactNode;
}) {
  return (
    <section className={`card overflow-hidden ${danger ? "border-red-500/30!" : ""}`}>
      <header className="flex items-start justify-between gap-3 border-b border-zinc-200 px-5 py-4 dark:border-zinc-800">
        <div>
          <h2 className={`font-semibold ${danger ? "text-red-500" : ""}`}>{title}</h2>
          {description && <p className="mt-0.5 text-sm text-zinc-500">{description}</p>}
        </div>
        {right}
      </header>
      <div className="p-5">{children}</div>
    </section>
  );
}

function Avatar({ name, size = "size-10" }: { name: string; size?: string }) {
  return (
    <span
      className={`${size} grid shrink-0 place-items-center rounded-full bg-linear-to-br from-accent to-accent-2 text-sm font-semibold text-white`}
    >
      {name.charAt(0).toUpperCase()}
    </span>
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

  async function run(action: () => Promise<unknown>, after?: () => Promise<void>) {
    setError(null);
    try {
      await action();
      await (after ?? members.reload)();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
    }
  }

  const canEdit = (m: Member) => isAdmin && m.user_id !== user.id && (m.role !== "owner" || myRole === "owner");
  const assignable = (myRole === "owner" ? ROLES : ROLES.filter((r) => r !== "owner")) as Role[];

  async function rename(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const name = String(new FormData(e.currentTarget).get("name") ?? "");
    await run(() => api.renameOrg(current!.id, name), () => reload(current!.id));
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
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create organization");
    }
  }

  const memberCount = members.data?.length ?? 0;

  return (
    <div className="flex flex-col gap-6">
      {/* Header */}
      <div className="card flex flex-wrap items-center gap-4 p-5">
        <span className="grid size-14 shrink-0 place-items-center rounded-2xl bg-linear-to-br from-accent to-accent-2 text-2xl font-semibold text-white shadow-lg shadow-indigo-500/25">
          {current.name.charAt(0).toUpperCase()}
        </span>
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-2xl font-semibold tracking-tight">{current.name}</h1>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-zinc-500">
            <RoleBadge role={myRole} />
            <span>
              {memberCount} member{memberCount === 1 ? "" : "s"}
            </span>
            <span aria-hidden>·</span>
            <span>Created {new Date(current.created_at).toLocaleDateString()}</span>
          </p>
        </div>
      </div>

      <ErrorText message={error} />

      <div className="grid items-start gap-6 xl:grid-cols-3">
        {/* Members */}
        <div className="xl:col-span-2">
          <Section title="Members" description="Everyone with access to this organization's APIs and findings.">
            <ErrorText message={members.error} />
            <ul className="-m-5 divide-y divide-zinc-200 dark:divide-zinc-800">
              {members.data?.map((m) => (
                <li key={m.user_id} className="flex flex-wrap items-center gap-3 px-5 py-3.5">
                  <Avatar name={m.full_name || m.email} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">
                      {m.full_name || m.email}
                      {m.user_id === user.id && <span className="ml-1.5 text-xs font-normal text-zinc-500">(you)</span>}
                    </p>
                    <p className="truncate text-xs text-zinc-500">{m.email}</p>
                  </div>
                  {canEdit(m) ? (
                    <select
                      aria-label={`Role for ${m.email}`}
                      value={m.role}
                      className={`${inputClass} w-auto capitalize`}
                      onChange={(e) => run(() => api.setMemberRole(orgId, m.user_id, e.target.value as Role))}
                    >
                      {assignable.map((r) => (
                        <option key={r}>{r}</option>
                      ))}
                    </select>
                  ) : (
                    <RoleBadge role={m.role} />
                  )}
                  <div className="w-16 text-right text-sm">
                    {canEdit(m) && (
                      <button
                        className="text-red-500 transition hover:underline"
                        onClick={() => {
                          if (confirm(`Remove ${m.email} from ${current.name}?`)) {
                            void run(() => api.removeMember(orgId, m.user_id));
                          }
                        }}
                      >
                        Remove
                      </button>
                    )}
                    {m.user_id === user.id && (
                      <button
                        className="text-zinc-500 transition hover:text-foreground hover:underline"
                        onClick={() => {
                          if (confirm(`Leave ${current.name}?`)) {
                            void run(() => api.removeMember(orgId, user.id), () => reload());
                          }
                        }}
                      >
                        Leave
                      </button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </Section>
        </div>

        {/* Side column */}
        <div className="flex flex-col gap-6">
          {isAdmin && (
            <Section title="General" description="Rename this organization.">
              <form onSubmit={rename} className="flex items-end gap-3">
                <div className="flex-1">
                  <Field label="Organization name">
                    <input name="name" defaultValue={current.name} required maxLength={100} className={inputClass} />
                  </Field>
                </div>
                <button className={buttonClass}>Save</button>
              </form>
            </Section>
          )}

          {isAdmin && (
            <Section title="Invite a teammate" description="They get a single-use link that works only for their email.">
              <form onSubmit={invite} className="flex flex-col gap-3">
                <Field label="Email">
                  <input name="email" type="email" required className={inputClass} placeholder="teammate@company.com" />
                </Field>
                <div className="flex items-end gap-3">
                  <div className="flex-1">
                    <Field label="Role">
                      <select name="role" defaultValue="analyst" className={`${inputClass} capitalize`}>
                        {assignable.map((r) => (
                          <option key={r}>{r}</option>
                        ))}
                      </select>
                    </Field>
                  </div>
                  <button className={buttonClass}>Create invitation</button>
                </div>
              </form>

              {created && (
                <div className="mt-4 rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-3 text-sm">
                  <p className="mb-2">
                    Share this link with <strong>{created.email}</strong>. It is shown only once and expires{" "}
                    {new Date(created.expires_at).toLocaleDateString()}.
                  </p>
                  <input
                    readOnly
                    value={link}
                    aria-label="Invitation link"
                    className={`${inputClass} font-mono text-xs`}
                    onFocus={(e) => e.currentTarget.select()}
                  />
                </div>
              )}

              <ErrorText message={invitations.error} />
              {!!invitations.data?.length && (
                <div className="mt-4">
                  <p className="mb-1 text-xs font-medium tracking-wider text-zinc-500 uppercase">Pending</p>
                  <ul className="divide-y divide-zinc-200 dark:divide-zinc-800">
                    {invitations.data.map((i) => (
                      <li key={i.id} className="flex items-center gap-3 py-2.5 text-sm">
                        <div className="min-w-0 flex-1">
                          <p className="truncate">{i.email}</p>
                          <p className="text-xs text-zinc-500">Expires {new Date(i.expires_at).toLocaleDateString()}</p>
                        </div>
                        <RoleBadge role={i.role} />
                        {(i.role !== "owner" || myRole === "owner") && (
                          <button
                            className="text-red-500 hover:underline"
                            onClick={() => void run(() => api.revokeInvitation(orgId, i.id), invitations.reload)}
                          >
                            Revoke
                          </button>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </Section>
          )}

          <Section title="New organization" description="Create a separate workspace with its own APIs and members.">
            <form onSubmit={create} className="flex items-end gap-3">
              <div className="flex-1">
                <Field label="Name">
                  <input name="name" required maxLength={100} className={inputClass} placeholder="Acme Security" />
                </Field>
              </div>
              <button className={buttonClass}>Create</button>
            </form>
          </Section>
        </div>
      </div>

      {myRole === "owner" && (
        <Section title="Danger zone" description="This cannot be undone." danger>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-zinc-600 dark:text-zinc-400">
              Permanently delete <strong>{current.name}</strong> with all of its APIs, findings and audit history.
            </p>
            <button
              className="rounded-lg border border-red-500/40 px-3.5 py-1.5 text-sm font-medium text-red-500 transition hover:bg-red-500 hover:text-white"
              onClick={() => {
                if (confirm(`Permanently delete ${current.name} and all of its data?`)) {
                  void run(() => api.deleteOrg(current.id), () => reload());
                }
              }}
            >
              Delete organization
            </button>
          </div>
        </Section>
      )}
    </div>
  );
}
