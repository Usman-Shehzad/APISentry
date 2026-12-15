"use client";

import { useState, type FormEvent } from "react";
import { api, type AuthType, type Environment } from "@/lib/api";
import { usePermissions } from "@/components/org-provider";
import { ErrorText, Field } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";

export const ENVIRONMENTS: Environment[] = ["dev", "staging", "prod", "lab"];
export const AUTH_TYPES: AuthType[] = ["none", "bearer", "api_key", "basic"];

/** Registration form, laid out as one column so it fits the slide-over drawer. */
export function ApiForm({ onCreated, onCancel }: { onCreated: () => void; onCancel: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { canAuthorize } = usePermissions();

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await api.createApi({
        name: String(f.get("name")),
        base_url: String(f.get("base_url")),
        environment: f.get("environment") as Environment,
        auth_type: f.get("auth_type") as AuthType,
        authorized: f.get("authorized") === "on",
        notes: String(f.get("notes") || "") || null,
      });
      onCreated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to register API");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <Field label="Name">
        <Input name="name" required maxLength={120} placeholder="crAPI" />
      </Field>
      <Field label="Base URL">
        <Input name="base_url" required placeholder="http://localhost:8888" />
      </Field>
      <div className="grid grid-cols-2 gap-4">
        <Field label="Environment">
          <Select name="environment" defaultValue="lab">
            <SelectTrigger className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {ENVIRONMENTS.map((v) => (
                <SelectItem key={v} value={v}>
                  {v}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        <Field label="Auth type">
          <Select name="auth_type" defaultValue="none">
            <SelectTrigger className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {AUTH_TYPES.map((v) => (
                <SelectItem key={v} value={v}>
                  {v}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
      </div>
      <Field label="Notes (optional)">
        <Textarea name="notes" rows={3} />
      </Field>
      {canAuthorize ? (
        <Label className="items-start gap-3 rounded-xl border p-3 font-normal">
          <Checkbox name="authorized" className="mt-0.5" />
          <span className="text-sm">
            I own this API or have written authorization to test it
            <span className="mt-0.5 block text-xs text-muted-foreground">
              Required before any test traffic is sent. Your name and the time are recorded.
            </span>
          </span>
        </Label>
      ) : (
        <p className="rounded-xl border p-3 text-xs text-muted-foreground">
          An admin must confirm authorization before this API can be tested.
        </p>
      )}
      <ErrorText message={error} />
      <div className="flex items-center justify-end gap-3 pt-2">
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
        <Button disabled={busy}>{busy ? "Registering…" : "Register API"}</Button>
      </div>
    </form>
  );
}
