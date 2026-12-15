"use client";

import { useState, type FormEvent } from "react";
import { api, type HttpMethod } from "@/lib/api";
import { ErrorText, Field } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

export const METHODS: HttpMethod[] = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"];

/** Add-endpoint form, one column so it fits the slide-over drawer. */
export function EndpointForm({ apiId, onAdded, onCancel }: { apiId: number; onAdded: () => void; onCancel: () => void }) {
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
        <Select name="method" defaultValue="GET">
          <SelectTrigger className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {METHODS.map((m) => (
              <SelectItem key={m} value={m}>
                {m}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </Field>
      <Field label="Path">
        <Input name="path" required className="font-mono" placeholder="/api/v1/users/{id}/orders" />
      </Field>
      <Field label="Does it require authentication?">
        <Select name="auth_required" defaultValue="unknown">
          <SelectTrigger className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="unknown">Unknown</SelectItem>
            <SelectItem value="yes">Yes</SelectItem>
            <SelectItem value="no">No</SelectItem>
          </SelectContent>
        </Select>
      </Field>
      <ErrorText message={error} />
      <div className="flex items-center justify-end gap-3 pt-2">
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
        <Button disabled={busy}>{busy ? "Adding…" : "Add endpoint"}</Button>
      </div>
    </form>
  );
}
