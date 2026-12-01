"use client";

import { useState, type FormEvent } from "react";
import { api, type HttpMethod } from "@/lib/api";
import { buttonClass, ErrorText, Field, inputClass } from "@/components/ui";

const METHODS: HttpMethod[] = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"];

export function EndpointForm({ apiId, onAdded }: { apiId: number; onAdded: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    const auth = String(f.get("auth_required"));
    setBusy(true);
    setError(null);
    try {
      await api.addEndpoint(apiId, {
        path: String(f.get("path")),
        method: f.get("method") as HttpMethod,
        auth_required: auth === "unknown" ? null : auth === "yes",
      });
      form.reset();
      onAdded();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add endpoint");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="grid items-end gap-3 sm:grid-cols-[8rem_1fr_9rem_auto]">
      <Field label="Method">
        <select name="method" className={inputClass}>
          {METHODS.map((m) => (
            <option key={m}>{m}</option>
          ))}
        </select>
      </Field>
      <Field label="Path">
        <input name="path" required className={inputClass} placeholder="/api/v1/users/{id}/orders" />
      </Field>
      <Field label="Auth required">
        <select name="auth_required" defaultValue="unknown" className={inputClass}>
          <option value="unknown">unknown</option>
          <option value="yes">yes</option>
          <option value="no">no</option>
        </select>
      </Field>
      <button className={buttonClass} disabled={busy}>
        Add
      </button>
      <div className="sm:col-span-4">
        <ErrorText message={error} />
      </div>
    </form>
  );
}
