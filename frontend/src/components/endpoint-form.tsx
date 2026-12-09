"use client";

import { useState, type FormEvent } from "react";
import { api, type HttpMethod } from "@/lib/api";
import { buttonClass, ErrorText, Field, inputClass } from "@/components/ui";

export const METHODS: HttpMethod[] = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"];

/** Add-endpoint form, one column so it fits the slide-over drawer. */
export function EndpointForm({
  apiId,
  onAdded,
  onCancel,
}: {
  apiId: number;
  onAdded: () => void;
  onCancel: () => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const auth = String(f.get("auth_required"));
    setBusy(true);
    setError(null);
    try {
      await api.addEndpoint(apiId, {
        path: String(f.get("path")),
        method: f.get("method") as HttpMethod,
        auth_required: auth === "unknown" ? null : auth === "yes",
      });
      onAdded();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add endpoint");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <Field label="Method">
        <select name="method" className={inputClass}>
          {METHODS.map((m) => (
            <option key={m}>{m}</option>
          ))}
        </select>
      </Field>
      <Field label="Path">
        <input name="path" required className={`${inputClass} font-mono`} placeholder="/api/v1/users/{id}/orders" />
      </Field>
      <Field label="Does it require authentication?">
        <select name="auth_required" defaultValue="unknown" className={inputClass}>
          <option value="unknown">Unknown</option>
          <option value="yes">Yes</option>
          <option value="no">No</option>
        </select>
      </Field>
      <ErrorText message={error} />
      <div className="flex items-center justify-end gap-3 pt-2">
        <button type="button" onClick={onCancel} className="rounded-lg px-3.5 py-1.5 text-sm text-zinc-600 hover:bg-zinc-100 dark:text-zinc-400 dark:hover:bg-zinc-800/60">
          Cancel
        </button>
        <button className={buttonClass} disabled={busy}>
          {busy ? "Adding…" : "Add endpoint"}
        </button>
      </div>
    </form>
  );
}
