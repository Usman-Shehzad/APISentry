"use client";

import { useState, type FormEvent } from "react";
import { api, type AuthType, type Environment } from "@/lib/api";
import { usePermissions } from "@/components/org-provider";
import { buttonClass, ErrorText, Field, inputClass } from "@/components/ui";

const ENVIRONMENTS: Environment[] = ["dev", "staging", "prod", "lab"];
const AUTH_TYPES: AuthType[] = ["none", "bearer", "api_key", "basic"];

export function ApiForm({ onCreated }: { onCreated: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { canAuthorize } = usePermissions();

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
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
      form.reset();
      onCreated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to register API");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="grid gap-3 rounded border border-zinc-200 p-4 sm:grid-cols-2 dark:border-zinc-800">
      <h2 className="font-medium sm:col-span-2">Register an API</h2>
      <Field label="Name">
        <input name="name" required maxLength={120} className={inputClass} placeholder="crAPI" />
      </Field>
      <Field label="Base URL">
        <input name="base_url" required className={inputClass} placeholder="http://localhost:8888" />
      </Field>
      <Field label="Environment">
        <select name="environment" defaultValue="lab" className={inputClass}>
          {ENVIRONMENTS.map((v) => (
            <option key={v}>{v}</option>
          ))}
        </select>
      </Field>
      <Field label="Auth type">
        <select name="auth_type" defaultValue="none" className={inputClass}>
          {AUTH_TYPES.map((v) => (
            <option key={v}>{v}</option>
          ))}
        </select>
      </Field>
      <Field label="Notes">
        <input name="notes" className={inputClass} />
      </Field>
      {canAuthorize ? (
        <label className="flex items-center gap-2 self-end text-sm">
          <input type="checkbox" name="authorized" />I own this API or have written authorization to test it
        </label>
      ) : (
        <p className="self-end text-xs text-zinc-500">
          An admin must confirm authorization before this API can be tested.
        </p>
      )}
      <div className="flex items-center gap-3 sm:col-span-2">
        <button className={buttonClass} disabled={busy}>
          {busy ? "Registering…" : "Register"}
        </button>
        <ErrorText message={error} />
      </div>
    </form>
  );
}
