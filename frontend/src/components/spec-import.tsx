"use client";

import { useState, type FormEvent } from "react";
import { api, type ImportResult } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { buttonClass, ErrorText, inputClass } from "@/components/ui";

interface Props {
  apiId: number;
  baseUrl: string;
  authorized: boolean;
  canWrite: boolean;
  onImported: () => void;
}

export function SpecImport({
  apiId,
  baseUrl,
  authorized,
  canWrite,
  onImported,
}: Props) {
  const spec = useFetch(() => api.getSpec(apiId), apiId);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(
    action: () => Promise<ImportResult>,
    form: HTMLFormElement,
  ) {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult(await action());
      form.reset();
      await spec.reload();
      onImported();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed");
    } finally {
      setBusy(false);
    }
  }

  function submitFile(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const file = new FormData(form).get("file");
    if (!(file instanceof File) || file.size === 0) {
      setError("Choose an OpenAPI / Swagger file (.json, .yaml, .yml)");
      return;
    }
    void run(() => api.uploadSpec(apiId, file), form);
  }

  function submitUrl(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const url = String(new FormData(form).get("url") ?? "").trim();
    if (!url) {
      setError("Enter the URL of the specification");
      return;
    }
    void run(() => api.importSpecUrl(apiId, url), form);
  }

  return (
    <section className="flex flex-col gap-3 rounded border border-zinc-200 p-4 dark:border-zinc-800">
      <h2 className="font-medium">OpenAPI specification</h2>
      {spec.data ? (
        <p className="text-sm text-zinc-600 dark:text-zinc-400">
          Current: <strong>{spec.data.title}</strong> v{spec.data.version}{" "}
          (OpenAPI {spec.data.spec_version}), imported{" "}
          {new Date(spec.data.imported_at).toLocaleString()}
        </p>
      ) : (
        !spec.loading && (
          <p className="text-sm text-zinc-500">
            No specification imported yet.
          </p>
        )
      )}
      {canWrite && (
        <>
          <form
            onSubmit={submitFile}
            className="flex flex-wrap items-center gap-3"
          >
            <input
              type="file"
              name="file"
              accept=".json,.yaml,.yml,application/json"
              className="text-sm"
            />
            <button className={buttonClass} disabled={busy}>
              {busy
                ? "Importing…"
                : spec.data
                  ? "Re-import file"
                  : "Import file"}
            </button>
          </form>
          <form onSubmit={submitUrl} className="flex flex-col gap-1">
            <div className="flex flex-wrap items-center gap-3">
              <input
                name="url"
                disabled={!authorized}
                placeholder={`${baseUrl}/openapi.json`}
                className={`${inputClass} max-w-md font-mono text-xs`}
              />
              <button className={buttonClass} disabled={busy || !authorized}>
                Import from URL
              </button>
            </div>
            <p className="text-xs text-zinc-500">
              {authorized
                ? `The URL must be on the same host and port as ${baseUrl}.`
                : "Mark the API as authorized to fetch a specification from its URL."}
            </p>
          </form>
        </>
      )}
      <ErrorText message={error ?? spec.error} />
      {result && (
        <div className="text-sm" role="status">
          <p>
            Imported <strong>{result.spec.title}</strong>: {result.created} new,{" "}
            {result.updated} updated, {result.marked_undocumented} no longer
            documented.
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
            <p className="text-amber-700 dark:text-amber-400">
              Skipped: {result.skipped.join("; ")}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
