"use client";

import { useState, type FormEvent } from "react";
import { api, ROLES, roleAtLeast, type InvitationCreated, type Member, type Role } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import { useOrg } from "@/components/org-provider";
import { useFetch } from "@/lib/use-fetch";
import { Badge, buttonClass, ErrorText, Field, inputClass } from "@/components/ui";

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

  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold">{current.name}</h1>
        <Badge tone="gray">your role: {myRole}</Badge>
      </div>
      <ErrorText message={error} />

      {isAdmin && (
        <form onSubmit={rename} className="flex max-w-md items-end gap-3">
          <Field label="Organization name">
            <input name="name" defaultValue={current.name} required maxLength={100} className={inputClass} />
          </Field>
          <button className={buttonClass}>Rename</button>
        </form>
      )}

      <section className="flex flex-col gap-3">
        <h2 className="font-medium">Members</h2>
        <ErrorText message={members.error} />
        <div className="card overflow-x-auto"><table className="w-full text-left text-sm">
          <thead className="text-zinc-500">
            <tr>
              <th className="py-2">Member</th>
              <th>Role</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {members.data?.map((m) => (
              <tr key={m.user_id} className="border-t border-zinc-200 dark:border-zinc-800">
                <td className="py-2">
                  {m.full_name ? `${m.full_name} · ` : ""}
                  {m.email}
                  {m.user_id === user.id && <span className="text-zinc-500"> (you)</span>}
                </td>
                <td>
                  {canEdit(m) ? (
                    <select
                      aria-label={`Role for ${m.email}`}
                      value={m.role}
                      className={`${inputClass} w-auto`}
                      onChange={(e) => run(() => api.setMemberRole(orgId, m.user_id, e.target.value as Role))}
                    >
                      {assignable.map((r) => (
                        <option key={r}>{r}</option>
                      ))}
                    </select>
                  ) : (
                    m.role
                  )}
                </td>
                <td className="text-right">
                  {canEdit(m) && (
                    <button
                      className="text-red-600 underline"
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
                      className="underline"
                      onClick={() => {
                        if (confirm(`Leave ${current.name}?`)) {
                          void run(() => api.removeMember(orgId, user.id), () => reload());
                        }
                      }}
                    >
                      Leave
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table></div>
      </section>

      {isAdmin && (
        <section className="flex flex-col gap-3">
          <h2 className="font-medium">Invite a teammate</h2>
          <form onSubmit={invite} className="flex flex-wrap items-end gap-3">
            <Field label="Email">
              <input name="email" type="email" required className={inputClass} placeholder="teammate@company.com" />
            </Field>
            <Field label="Role">
              <select name="role" defaultValue="analyst" className={inputClass}>
                {assignable.map((r) => (
                  <option key={r}>{r}</option>
                ))}
              </select>
            </Field>
            <button className={buttonClass}>Create invitation</button>
          </form>
          {created && (
            <div className="card p-3 text-sm">
              <p className="mb-1">
                Share this link with <strong>{created.email}</strong>. It is shown only once, works only for that
                address, and expires {new Date(created.expires_at).toLocaleDateString()}.
              </p>
              <input readOnly value={link} aria-label="Invitation link" className={inputClass} onFocus={(e) => e.currentTarget.select()} />
            </div>
          )}
          <ErrorText message={invitations.error} />
          {!!invitations.data?.length && (
            <div className="card overflow-x-auto"><table className="w-full text-left text-sm">
              <thead className="text-zinc-500">
                <tr>
                  <th className="py-2">Pending invitation</th>
                  <th>Role</th>
                  <th>Expires</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {invitations.data.map((i) => (
                  <tr key={i.id} className="border-t border-zinc-200 dark:border-zinc-800">
                    <td className="py-2">{i.email}</td>
                    <td>{i.role}</td>
                    <td>{new Date(i.expires_at).toLocaleDateString()}</td>
                    <td className="text-right">
                      {(i.role !== "owner" || myRole === "owner") && (
                        <button
                          className="text-red-600 underline"
                          onClick={() => void run(() => api.revokeInvitation(orgId, i.id), invitations.reload)}
                        >
                          Revoke
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          )}
        </section>
      )}

      <form onSubmit={create} className="flex max-w-md items-end gap-3">
        <Field label="Create another organization">
          <input name="name" required maxLength={100} className={inputClass} placeholder="Acme Security" />
        </Field>
        <button className={buttonClass}>Create</button>
      </form>

      {myRole === "owner" && (
        <section className="flex flex-col gap-2 border-t border-zinc-200 pt-4 dark:border-zinc-800">
          <h2 className="font-medium text-red-600">Danger zone</h2>
          <button
            className="w-fit text-sm text-red-600 underline"
            onClick={() => {
              if (confirm(`Permanently delete ${current.name} and all of its data?`)) {
                void run(() => api.deleteOrg(current.id), () => reload());
              }
            }}
          >
            Delete this organization
          </button>
        </section>
      )}
    </div>
  );
}
