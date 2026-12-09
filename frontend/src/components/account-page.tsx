"use client";

import { useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { categoryLabel, when } from "@/lib/audit";
import { AuditFeed } from "@/components/audit-feed";
import { useAuth } from "@/components/auth-provider";
import { CategoryBars, DailyBars } from "@/components/charts";
import { useOrg } from "@/components/org-provider";
import { buttonClass, ErrorText, Field, inputClass, RoleBadge, Section } from "@/components/ui";
import { useFetch } from "@/lib/use-fetch";

const RANGES = [7, 30, 90] as const;

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
      <div className="truncate text-2xl font-semibold tracking-tight">{value}</div>
      <div className="text-xs text-zinc-500">{label}</div>
      {hint && <div className="mt-0.5 truncate text-xs text-zinc-400">{hint}</div>}
    </div>
  );
}

function ChangePassword() {
  const { logout } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await api.changePassword(String(f.get("current")), String(f.get("next")));
      await logout(); // the server ended every session; sign in again with the new password
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not change password");
      setBusy(false);
    }
  }

  return (
    <Section title="Change password" description="You will be signed out of all devices.">
      <form onSubmit={submit} className="flex flex-col gap-3">
        <Field label="Current password">
          <input name="current" type="password" required autoComplete="current-password" className={inputClass} />
        </Field>
        <Field label="New password (min. 10 characters)">
          <input name="next" type="password" required minLength={10} maxLength={128} autoComplete="new-password" className={inputClass} />
        </Field>
        <ErrorText message={error} />
        <div>
          <button className={buttonClass} disabled={busy}>
            {busy ? "Changing…" : "Change password"}
          </button>
        </div>
      </form>
    </Section>
  );
}

export function AccountPage() {
  const { user } = useAuth();
  const { current } = useOrg();
  const [days, setDays] = useState<(typeof RANGES)[number]>(30);
  const orgId = current?.id ?? 0;
  const summary = useFetch(() => api.myActivitySummary(days), `${orgId}|${days}`);

  if (!user) return null;
  const s = summary.data;
  const top = s ? Object.entries(s.by_category).sort((a, b) => b[1] - a[1])[0] : undefined;

  return (
    <div className="flex flex-col gap-6">
      <div className="card flex flex-wrap items-center gap-4 p-5">
        <span className="grid size-14 shrink-0 place-items-center rounded-full bg-linear-to-br from-accent to-accent-2 text-2xl font-semibold text-white shadow-lg shadow-indigo-500/25">
          {(user.full_name || user.email).charAt(0).toUpperCase()}
        </span>
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-2xl font-semibold tracking-tight">{user.full_name || "Your account"}</h1>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-zinc-500">
            <span>{user.email}</span>
            {current && (
              <>
                <span aria-hidden>·</span>
                <RoleBadge role={current.role} />
                <span>in {current.name}</span>
              </>
            )}
            {user.is_superadmin && <span className="rounded-full bg-violet-500/15 px-2.5 py-0.5 text-xs font-medium text-violet-400">platform admin</span>}
          </p>
        </div>
      </div>

      <div className="grid items-start gap-6 xl:grid-cols-3">
        <div className="flex flex-col gap-6 xl:col-span-2">
          <Section
            title="Your activity"
            description={current ? `What you did in ${current.name}` : undefined}
            right={
              <div role="group" aria-label="Time range" className="flex rounded-lg border border-zinc-200 p-0.5 text-xs dark:border-zinc-800">
                {RANGES.map((r) => (
                  <button
                    key={r}
                    onClick={() => setDays(r)}
                    aria-pressed={days === r}
                    className={`rounded-md px-2.5 py-1 font-medium transition ${days === r ? "bg-accent text-white" : "text-zinc-500 hover:text-foreground"}`}
                  >
                    {r}d
                  </button>
                ))}
              </div>
            }
          >
            <ErrorText message={summary.error} />
            {!s ? (
              <div className="h-56 animate-pulse rounded-xl bg-zinc-100 dark:bg-zinc-800/50" aria-busy />
            ) : (
              <div className="flex flex-col gap-5">
                <div className="grid gap-3 sm:grid-cols-3">
                  <Stat label={`Actions in the last ${days} days`} value={String(s.total)} />
                  <Stat label="Most active area" value={top ? categoryLabel(top[0]) : "—"} hint={top ? `${top[1]} action${top[1] === 1 ? "" : "s"}` : undefined} />
                  <Stat label="Last action" value={s.last_action_at ? when(s.last_action_at).rel : "—"} hint={s.last_action_at ? when(s.last_action_at).full : undefined} />
                </div>
                {s.total === 0 ? (
                  <p className="rounded-xl border border-dashed border-zinc-300 py-8 text-center text-sm text-zinc-500 dark:border-zinc-700">
                    No activity in the last {days} days.
                  </p>
                ) : (
                  <DailyBars data={s.daily} />
                )}
              </div>
            )}
          </Section>

          <Section title="Recent activity" description="Your own actions, newest first.">
            <AuditFeed load={api.listMyActivity} scope={`mine|${orgId}`} showActor={false} empty="You have not done anything in this organization yet." />
          </Section>
        </div>

        <div className="flex flex-col gap-6">
          <Section title="By area" description={`Last ${days} days`}>
            {s ? <CategoryBars data={s.by_category} /> : <div className="h-32 animate-pulse rounded-xl bg-zinc-100 dark:bg-zinc-800/50" aria-busy />}
          </Section>
          <ChangePassword />
        </div>
      </div>
    </div>
  );
}
