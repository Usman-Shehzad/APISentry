"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { api, type AnalysisSummary, type ImportResult, type Severity } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { Badge, buttonClass, ErrorText, inputClass } from "@/components/ui";

const SEVERITIES: Severity[] = ["critical", "high", "medium", "low", "info"];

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
  const [analysis, setAnalysis] = useState<AnalysisSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(
    action: () => Promise<ImportResult>,
    form: HTMLFormElement,
  ) {
    setBusy(true);
    setError(null);
    setResult(null);
    setAnalysis(null);
    try {
      const imported = await action();
      setResult(imported);
      setAnalysis(imported.analysis);
      form.reset();
      await spec.reload();
      onImported();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed");
    } finally {
      setBusy(false);
    }
  }

  async function reanalyze() {
    setBusy(true);
    setError(null);
    try {
      setAnalysis(await api.analyzeSpec(apiId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Analysis failed");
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
    <section className="flex flex-col gap-3 card p-4">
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
      {canWrite && spec.data && (
        <div className="flex flex-wrap items-center gap-3">
          <button className={buttonClass} disabled={busy} onClick={() => void reanalyze()}>
            Re-run security analysis
          </button>
          <span className="text-xs text-zinc-500">Static checks on the imported spec. No traffic is sent to the API.</span>
        </div>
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
      {analysis && (
        <div className="flex flex-col gap-2 rounded-lg border border-zinc-200 p-3 text-sm dark:border-zinc-800" role="status">
          <p className="font-medium">
            Security analysis: {analysis.findings} finding(s)
            <span className="font-normal text-zinc-500">
              {" "}
              · {analysis.created} new, {analysis.updated} already known, {analysis.resolved} resolved
            </span>
          </p>
          <div className="flex flex-wrap gap-2">
            {SEVERITIES.filter((s) => analysis.by_severity[s]).map((s) => (
              <Badge key={s} tone={s}>
                {s} {analysis.by_severity[s]}
              </Badge>
            ))}
          </div>
          <Link href="/findings" className="w-fit text-accent underline underline-offset-4">
            View findings →
          </Link>
        </div>
      )}
    </section>
  );
}
