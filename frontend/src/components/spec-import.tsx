"use client";

import { useState, type FormEvent } from "react";
import { api, type ImportResult } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { buttonClass, ErrorText } from "@/components/ui";

export function SpecImport({ apiId, onImported }: { apiId: number; onImported: () => void }) {
  const spec = useFetch(() => api.getSpec(apiId), apiId);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const file = new FormData(form).get("file");
    if (!(file instanceof File) || file.size === 0) {
      setError("Choose an OpenAPI / Swagger file (.json, .yaml, .yml)");
      return;
    }
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult(await api.uploadSpec(apiId, file));
      form.reset();
      await spec.reload();
      onImported();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="flex flex-col gap-3 rounded border border-zinc-200 p-4 dark:border-zinc-800">
      <h2 className="font-medium">OpenAPI specification</h2>
      {spec.data ? (
        <p className="text-sm text-zinc-600 dark:text-zinc-400">
          Current: <strong>{spec.data.title}</strong> v{spec.data.version} (OpenAPI {spec.data.spec_version}), imported{" "}
          {new Date(spec.data.imported_at).toLocaleString()}
        </p>
      ) : (
        !spec.loading && <p className="text-sm text-zinc-500">No specification imported yet.</p>
      )}
      <form onSubmit={submit} className="flex flex-wrap items-center gap-3">
        <input type="file" name="file" accept=".json,.yaml,.yml,application/json" className="text-sm" />
        <button className={buttonClass} disabled={busy}>
          {busy ? "Importing…" : spec.data ? "Re-import" : "Import"}
        </button>
      </form>
      <ErrorText message={error ?? spec.error} />
      {result && (
        <div className="text-sm" role="status">
          <p>
            Imported <strong>{result.spec.title}</strong>: {result.created} new, {result.updated} updated,{" "}
            {result.marked_undocumented} no longer documented.
          </p>
          {Object.keys(result.security_schemes).length > 0 && (
            <p className="text-zinc-600 dark:text-zinc-400">
              Security schemes:{" "}
              {Object.entries(result.security_schemes)
                .map(([name, type]) => `${name} (${type})`)
                .join(", ")}
            </p>
          )}
          {result.skipped.length > 0 && (
            <p className="text-amber-700 dark:text-amber-400">Skipped: {result.skipped.join("; ")}</p>
          )}
        </div>
      )}
    </section>
  );
}
