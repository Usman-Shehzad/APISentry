"use client";

import { useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { categoryLabel, when } from "@/lib/audit";
import { AuditFeed } from "@/components/audit-feed";
import { useAuth } from "@/components/auth-provider";
import { CategoryBars, DailyBars } from "@/components/charts";
import { useOrg } from "@/components/org-provider";
import { ErrorText, Field, RoleBadge, Section } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useFetch } from "@/lib/use-fetch";

const RANGES = [7, 30, 90] as const;

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-xl border p-4">
      <div className="truncate text-2xl font-semibold tracking-tight">{value}</div>
      <div className="text-xs text-muted-foreground">{label}</div>
      {hint && <div className="mt-0.5 truncate text-xs text-muted-foreground">{hint}</div>}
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
          <Input name="current" type="password" required autoComplete="current-password" />
        </Field>
        <Field label="New password (min. 10 characters)">
          <Input name="next" type="password" required minLength={10} maxLength={128} autoComplete="new-password" />
        </Field>
        <ErrorText message={error} />
        <div>
          <Button disabled={busy}>{busy ? "Changing…" : "Change password"}</Button>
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
      <Card>
        <CardContent className="flex flex-wrap items-center gap-4">
        <span className="grid size-14 shrink-0 place-items-center rounded-full bg-linear-to-br from-brand to-brand-2 text-2xl font-semibold text-white shadow-lg shadow-indigo-500/25">
          {(user.full_name || user.email).charAt(0).toUpperCase()}
        </span>
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-2xl font-semibold tracking-tight">{user.full_name || "Your account"}</h1>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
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
        </CardContent>
      </Card>

      <div className="grid items-start gap-6 xl:grid-cols-3">
        <div className="flex flex-col gap-6 xl:col-span-2">
          <Section
            title="Your activity"
            description={current ? `What you did in ${current.name}` : undefined}
            right={
              <Tabs value={String(days)} onValueChange={(v) => setDays(Number(v) as (typeof RANGES)[number])}>
                <TabsList aria-label="Time range">
                  {RANGES.map((r) => (
                    <TabsTrigger key={r} value={String(r)}>
                      {r}d
                    </TabsTrigger>
                  ))}
                </TabsList>
              </Tabs>
            }
          >
            <ErrorText message={summary.error} />
            {!s ? (
              <Skeleton className="h-56 rounded-xl" />
            ) : (
              <div className="flex flex-col gap-5">
                <div className="grid gap-3 sm:grid-cols-3">
                  <Stat label={`Actions in the last ${days} days`} value={String(s.total)} />
                  <Stat label="Most active area" value={top ? categoryLabel(top[0]) : "—"} hint={top ? `${top[1]} action${top[1] === 1 ? "" : "s"}` : undefined} />
                  <Stat label="Last action" value={s.last_action_at ? when(s.last_action_at).rel : "—"} hint={s.last_action_at ? when(s.last_action_at).full : undefined} />
                </div>
                {s.total === 0 ? (
                  <p className="rounded-xl border border-dashed py-8 text-center text-sm text-muted-foreground">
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
            {s ? <CategoryBars data={s.by_category} /> : <Skeleton className="h-32 rounded-xl" />}
          </Section>
          <ChangePassword />
        </div>
      </div>
    </div>
  );
}
