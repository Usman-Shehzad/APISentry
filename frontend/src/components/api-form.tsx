"use client";

import { useState, type FormEvent } from "react";
import { api, type AuthType, type Environment } from "@/lib/api";
import { usePermissions } from "@/components/org-provider";
import { buttonClass, ErrorText, Field, inputClass } from "@/components/ui";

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
        <input name="name" required maxLength={120} className={inputClass} placeholder="crAPI" />
      </Field>
      <Field label="Base URL">
        <input name="base_url" required className={inputClass} placeholder="http://localhost:8888" />
      </Field>
      <div className="grid grid-cols-2 gap-4">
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
      </div>
      <Field label="Notes (optional)">
        <textarea name="notes" rows={3} className={inputClass} />
      </Field>
      {canAuthorize ? (
        <label className="flex items-start gap-2.5 rounded-xl border border-zinc-200 p-3 text-sm dark:border-zinc-800">
          <input type="checkbox" name="authorized" className="mt-0.5" />
          <span>
            I own this API or have written authorization to test it
            <span className="mt-0.5 block text-xs text-zinc-500">
              Required before any test traffic is sent. Your name and the time are recorded.
            </span>
          </span>
        </label>
      ) : (
        <p className="rounded-xl border border-zinc-200 p-3 text-xs text-zinc-500 dark:border-zinc-800">
          An admin must confirm authorization before this API can be tested.
        </p>
      )}
      <ErrorText message={error} />
      <div className="flex items-center justify-end gap-3 pt-2">
        <button type="button" onClick={onCancel} className="rounded-lg px-3.5 py-1.5 text-sm text-zinc-600 hover:bg-zinc-100 dark:text-zinc-400 dark:hover:bg-zinc-800/60">
          Cancel
        </button>
        <button className={buttonClass} disabled={busy}>
          {busy ? "Registering…" : "Register API"}
        </button>
      </div>
    </form>
  );
}
