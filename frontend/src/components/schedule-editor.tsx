"use client";

import { useState } from "react";
import { toast } from "sonner";
import { api, type ScanSchedule } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { MODULE_LABELS } from "@/components/scan-progress";
import { ErrorText, Section } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { ConfirmAction } from "@/components/confirm-action";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
type Preset = "daily" | "weekly" | "custom";

const pad = (n: number | string) => String(n).padStart(2, "0");

/** Recover the editor fields from a stored cron expression. */
function parse(cron: string): { preset: Preset; time: string; day: string } {
  const daily = /^(\d{1,2}) (\d{1,2}) \* \* \*$/.exec(cron);
  if (daily) return { preset: "daily", time: `${pad(daily[2])}:${pad(daily[1])}`, day: "1" };
  const weekly = /^(\d{1,2}) (\d{1,2}) \* \* ([0-6])$/.exec(cron);
  if (weekly) return { preset: "weekly", time: `${pad(weekly[2])}:${pad(weekly[1])}`, day: weekly[3] };
  return { preset: "custom", time: "06:00", day: "1" };
}

function build(preset: Preset, time: string, day: string, custom: string): string {
  const [h, m] = time.split(":").map(Number);
  if (preset === "daily") return `${m} ${h} * * *`;
  if (preset === "weekly") return `${m} ${h} * * ${day}`;
  return custom.trim();
}

const fmt = (iso: string | null) => (iso ? new Date(iso).toLocaleString() : "never");

export function ScheduleEditor({ apiId, canWrite }: { apiId: number; canWrite: boolean }) {
  const current = useFetch(() => api.getSchedule(apiId), apiId);
  // Re-mount the form when the saved schedule changes so its fields restart from it.
  const key = current.data ? `${current.data.id}:${current.data.cron}:${current.data.enabled}:${current.data.modules.join()}` : "none";
  return (
    <Section
      title="Scheduled scans"
      description="Run scans on a recurring schedule (times are UTC). Needs the worker and scheduler services running."
    >
      {current.loading ? (
        <p className="text-sm text-muted-foreground">Loading…</p>
      ) : (
        <ScheduleForm key={key} apiId={apiId} canWrite={canWrite} saved={current.data ?? null} onChanged={() => void current.reload()} />
      )}
    </Section>
  );
}

function ScheduleForm({ apiId, canWrite, saved, onChanged }: { apiId: number; canWrite: boolean; saved: ScanSchedule | null; onChanged: () => void }) {
  const init = parse(saved?.cron ?? "0 6 * * *");
  const [enabled, setEnabled] = useState(saved?.enabled ?? true);
  const [preset, setPreset] = useState<Preset>(saved ? init.preset : "daily");
  const [time, setTime] = useState(init.time);
  const [day, setDay] = useState(init.day);
  const [custom, setCustom] = useState(saved?.cron ?? "0 6 * * *");
  const [modules, setModules] = useState<string[]>(saved?.modules ?? ["spec", "auth", "bola", "authz", "exposure"]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await api.saveSchedule(apiId, { enabled, cron: build(preset, time, day, custom), modules });
      toast.success("Schedule saved");
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save the schedule");
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    try {
      await api.deleteSchedule(apiId);
      toast.success("Schedule removed");
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not remove the schedule");
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <Label className="gap-2 font-normal">
        <Checkbox checked={enabled} onCheckedChange={(v) => setEnabled(v === true)} disabled={!canWrite} />
        Enabled
      </Label>
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1.5">
          <Label className="text-muted-foreground">Repeat</Label>
          <Select value={preset} onValueChange={(v) => setPreset(v as Preset)} disabled={!canWrite}>
            <SelectTrigger aria-label="Repeat" className="w-36"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="daily">Daily</SelectItem>
              <SelectItem value="weekly">Weekly</SelectItem>
              <SelectItem value="custom">Custom cron</SelectItem>
            </SelectContent>
          </Select>
        </div>
        {preset === "weekly" && (
          <div className="flex flex-col gap-1.5">
            <Label className="text-muted-foreground">On</Label>
            <Select value={day} onValueChange={setDay} disabled={!canWrite}>
              <SelectTrigger aria-label="Day of week" className="w-36"><SelectValue /></SelectTrigger>
              <SelectContent>
                {DAYS.map((d, i) => <SelectItem key={d} value={String(i)}>{d}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
        )}
        {preset !== "custom" ? (
          <div className="flex flex-col gap-1.5">
            <Label className="text-muted-foreground">At (UTC)</Label>
            <Input type="time" value={time} onChange={(e) => setTime(e.target.value)} disabled={!canWrite} className="w-32" />
          </div>
        ) : (
          <div className="flex flex-col gap-1.5">
            <Label className="text-muted-foreground">Cron (UTC)</Label>
            <Input value={custom} onChange={(e) => setCustom(e.target.value)} disabled={!canWrite} placeholder="0 6 * * 1" className="w-48 font-mono" />
          </div>
        )}
      </div>
      <div className="flex flex-wrap gap-4">
        {Object.entries(MODULE_LABELS).map(([key, label]) => (
          <Label key={key} className="gap-2 font-normal">
            <Checkbox
              checked={modules.includes(key)}
              disabled={!canWrite}
              onCheckedChange={(v) => setModules((m) => (v === true ? [...m, key] : m.filter((x) => x !== key)))}
            />
            {label}
          </Label>
        ))}
      </div>
      {saved && (
        <p className="text-sm text-muted-foreground">
          {saved.enabled ? `Next run: ${fmt(saved.next_run_at)}` : "Paused"} · Last run: {fmt(saved.last_run_at)}
        </p>
      )}
      <ErrorText message={error} />
      {canWrite && (
        <div className="flex gap-3">
          <Button disabled={busy || modules.length === 0} onClick={() => void save()}>{busy ? "Saving…" : saved ? "Update schedule" : "Create schedule"}</Button>
          {saved && (
            <ConfirmAction
              title="Remove this schedule?"
              description="No further scans will start automatically for this API."
              confirmLabel="Remove"
              onConfirm={remove}
            >
              <Button variant="outline">Remove</Button>
            </ConfirmAction>
          )}
        </div>
      )}
    </div>
  );
}
