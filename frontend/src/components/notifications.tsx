"use client";

import { useState, type FormEvent } from "react";
import { toast } from "sonner";
import { api, type ChannelKind, type NotificationChannel, type NotificationEvent, type Severity } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { usePermissions } from "@/components/org-provider";
import { ConfirmAction } from "@/components/confirm-action";
import { Badge, ErrorText, Field, Section, TableCard, tdClass, thClass } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

const EVENTS: { key: NotificationEvent; label: string }[] = [
  { key: "new_finding", label: "New finding" },
  { key: "regression", label: "Regression" },
  { key: "scan_failed", label: "Scan failed" },
];
const TARGETS: Record<ChannelKind, { label: string; placeholder: string }> = {
  email: { label: "Recipients (comma separated)", placeholder: "security@example.com" },
  slack: { label: "Slack incoming webhook URL", placeholder: "https://hooks.slack.com/services/…" },
  webhook: { label: "Webhook URL (https)", placeholder: "https://example.com/hooks/apisentry" },
};
const STATUS_TONE = { sent: "green", pending: "gray", failed: "red" } as const;

export function Notifications() {
  const { canAuthorize } = usePermissions(); // admin or owner
  if (!canAuthorize) {
    return <p className="text-sm text-muted-foreground">Notification settings are visible to organization admins and owners.</p>;
  }
  return <Settings />;
}

function ChannelForm({ onCreated }: { onCreated: (secret: string | null) => void }) {
  const apis = useFetch(api.listApis);
  const [kind, setKind] = useState<ChannelKind>("email");
  const [severity, setSeverity] = useState<Severity>("high");
  const [events, setEvents] = useState<NotificationEvent[]>(["new_finding", "regression"]);
  const [apiIds, setApiIds] = useState<number[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    setBusy(true);
    setError(null);
    try {
      const created = await api.createChannel({
        name: String(f.get("name")),
        kind,
        target: String(f.get("target")),
        min_severity: severity,
        events,
        api_ids: apiIds,
      });
      form.reset();
      setApiIds([]);
      onCreated(created.signing_secret);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add the channel");
    } finally {
      setBusy(false);
    }
  }

  const toggle = <T,>(list: T[], value: T, on: boolean) => (on ? [...list, value] : list.filter((x) => x !== value));

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Name">
          <Input name="name" required maxLength={80} placeholder="Security team" />
        </Field>
        <Field label="Type">
          <Select value={kind} onValueChange={(v) => setKind(v as ChannelKind)}>
            <SelectTrigger aria-label="Type" className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="email">Email</SelectItem>
              <SelectItem value="slack">Slack</SelectItem>
              <SelectItem value="webhook">Webhook (signed)</SelectItem>
            </SelectContent>
          </Select>
        </Field>
        <Field label="Minimum severity">
          <Select value={severity} onValueChange={(v) => setSeverity(v as Severity)}>
            <SelectTrigger aria-label="Minimum severity" className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent>
              {["critical", "high", "medium", "low", "info"].map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}
            </SelectContent>
          </Select>
        </Field>
      </div>
      <Field label={TARGETS[kind].label}>
        <Input name="target" required placeholder={TARGETS[kind].placeholder} autoComplete="off" />
      </Field>
      <div className="flex flex-wrap gap-4">
        {EVENTS.map((ev) => (
          <Label key={ev.key} className="gap-2 font-normal">
            <Checkbox checked={events.includes(ev.key)} onCheckedChange={(v) => setEvents((l) => toggle(l, ev.key, v === true))} />
            {ev.label}
          </Label>
        ))}
      </div>
      {!!apis.data?.length && (
        <div className="flex flex-col gap-2">
          <p className="text-sm text-muted-foreground">Only these APIs (none selected means all)</p>
          <div className="flex flex-wrap gap-4">
            {apis.data.map((a) => (
              <Label key={a.id} className="gap-2 font-normal">
                <Checkbox checked={apiIds.includes(a.id)} onCheckedChange={(v) => setApiIds((l) => toggle(l, a.id, v === true))} />
                {a.name}
              </Label>
            ))}
          </div>
        </div>
      )}
      <ErrorText message={error} />
      <div>
        <Button disabled={busy || events.length === 0}>{busy ? "Adding…" : "Add channel"}</Button>
      </div>
    </form>
  );
}

function Settings() {
  const channels = useFetch(api.listChannels);
  const deliveries = useFetch(api.listDeliveries);
  const [secret, setSecret] = useState<string | null>(null);

  async function act(fn: () => Promise<unknown>) {
    try {
      await fn();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Something went wrong");
    }
    await Promise.all([channels.reload(), deliveries.reload()]);
  }

  async function test(c: NotificationChannel) {
    await act(async () => {
      const d = await api.testChannel(c.id);
      if (d.status === "sent") toast.success("Test notification sent");
      else toast.error(d.error ?? "The test was not delivered");
    });
  }

  const nameOf = (id: number) => channels.data?.find((c) => c.id === id)?.name ?? "removed channel";

  return (
    <div className="flex flex-col gap-6">
      <Section title="Add a channel" description="One message per scan, with finding titles and severities only. Addresses and URLs are stored encrypted.">
        <ChannelForm
          onCreated={(s) => {
            setSecret(s);
            toast.success("Channel added");
            void channels.reload();
          }}
        />
        {secret && (
          <div className="mt-4 rounded-xl border border-amber-500/40 p-3 text-sm">
            <p className="font-medium">Webhook signing secret (shown only once)</p>
            <code className="mt-1 block break-all font-mono text-xs">{secret}</code>
            <Button size="sm" variant="ghost" className="mt-2" onClick={() => setSecret(null)}>I have saved it</Button>
          </div>
        )}
      </Section>

      <TableCard>
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className={thClass}>Channel</TableHead>
              <TableHead className={thClass}>Destination</TableHead>
              <TableHead className={thClass}>Rules</TableHead>
              <TableHead className={`${thClass} text-right`} />
            </TableRow>
          </TableHeader>
          <TableBody>
            {!channels.data?.length ? (
              <TableRow className="hover:bg-transparent">
                <TableCell colSpan={4} className="py-8 text-center text-sm text-muted-foreground">
                  {channels.loading ? "Loading…" : "No channels yet."}
                </TableCell>
              </TableRow>
            ) : (
              channels.data.map((c) => (
                <TableRow key={c.id}>
                  <TableCell className={tdClass}>
                    <span className="font-medium">{c.name}</span>
                    <span className="block text-xs text-muted-foreground">{c.kind}{c.enabled ? "" : " · paused"}</span>
                  </TableCell>
                  <TableCell className={`${tdClass} font-mono text-xs`}>{c.target_hint}</TableCell>
                  <TableCell className={tdClass}>
                    <span className="flex flex-wrap items-center gap-1">
                      <Badge tone={c.min_severity}>{c.min_severity}+</Badge>
                      {c.events.map((e) => <Badge key={e} tone="gray">{e.replace("_", " ")}</Badge>)}
                      {c.api_ids.length > 0 && <Badge tone="gray">{c.api_ids.length} API(s)</Badge>}
                    </span>
                  </TableCell>
                  <TableCell className={`${tdClass} text-right`}>
                    <span className="inline-flex gap-2">
                      <Button size="sm" variant="outline" onClick={() => void test(c)}>Send test</Button>
                      <Button size="sm" variant="outline" onClick={() => void act(() => api.setChannelEnabled(c.id, !c.enabled))}>
                        {c.enabled ? "Pause" : "Resume"}
                      </Button>
                      <ConfirmAction title={`Remove ${c.name}?`} description="Its delivery log is removed too." confirmLabel="Remove" onConfirm={() => void act(() => api.deleteChannel(c.id))}>
                        <Button size="sm" variant="ghost">Remove</Button>
                      </ConfirmAction>
                    </span>
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </TableCard>

      <Section title="Delivery log" description="The latest 30 messages.">
        {!deliveries.data?.length ? (
          <p className="text-sm text-muted-foreground">Nothing sent yet.</p>
        ) : (
          <ul className="flex flex-col gap-2 text-sm">
            {deliveries.data.map((d) => (
              <li key={d.id} className="flex flex-wrap items-center gap-2">
                <Badge tone={STATUS_TONE[d.status]}>{d.status}</Badge>
                <span>{d.message.headline}</span>
                <span className="text-muted-foreground">→ {nameOf(d.channel_id)} · {new Date(d.created_at).toLocaleString()}</span>
                {d.error && <span className="text-destructive">{d.error}</span>}
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}
