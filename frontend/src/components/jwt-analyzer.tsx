"use client";

import { useState } from "react";
import { api, type Endpoint, type JwtAnalysis, type Severity } from "@/lib/api";
import { Badge, buttonClass, ErrorText, inputClass } from "@/components/ui";

const TAMPER_NOTE: Record<JwtAnalysis["tamper_status"], string | null> = {
  not_run: null,
  done: null,
  inconclusive_baseline: "Inconclusive: the server did not accept the genuine token, so there is nothing to compare against.",
  inconclusive_public: "Inconclusive: this endpoint answers without any token, so it is not protected. Fix that first.",
  unreachable: "The API could not be reached.",
};

export function JwtAnalyzer({
  apiId,
  authorized,
  canWrite,
  endpoints,
  onDone,
}: {
  apiId: number;
  authorized: boolean;
  canWrite: boolean;
  endpoints: Endpoint[];
  onDone: () => void;
}) {
  const [token, setToken] = useState("");
  const [endpointId, setEndpointId] = useState("");
  const [result, setResult] = useState<JwtAnalysis | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const testable = endpoints.filter((e) => e.method === "GET" || e.method === "HEAD");

  async function run() {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult(await api.analyzeJwt(apiId, token.trim(), endpointId ? Number(endpointId) : null));
      onDone();
      setToken(""); // the token is never kept after the analysis
    } catch (e) {
      setError(e instanceof Error ? e.message : "Analysis failed");
    } finally {
      setBusy(false);
    }
  }

  if (!canWrite) return null;
  return (
    <section className="card flex flex-col gap-3 p-4">
      <h2 className="font-medium">JWT analyzer</h2>
      <p className="text-sm text-zinc-600 dark:text-zinc-400">
        Paste a token issued by this API (use a disposable test account). It is checked offline for weak algorithms,
        expiry and sensitive claims. Optionally pick a GET endpoint to also test whether the server rejects tampered
        copies. The token is not stored.
      </p>
      <textarea
        value={token}
        onChange={(e) => setToken(e.target.value)}
        rows={3}
        spellCheck={false}
        autoComplete="off"
        placeholder="eyJhbGciOi..."
        aria-label="JWT"
        className={`${inputClass} font-mono text-xs`}
      />
      <div className="flex flex-wrap items-center gap-3">
        <select
          aria-label="Endpoint for tamper tests"
          className={`${inputClass} w-auto max-w-xs`}
          value={endpointId}
          disabled={!authorized}
          onChange={(e) => setEndpointId(e.target.value)}
        >
          <option value="">Analyze only (no requests)</option>
          {testable.map((e) => (
            <option key={e.id} value={e.id}>
              Also test {e.method} {e.path}
            </option>
          ))}
        </select>
        <button className={buttonClass} disabled={busy || token.trim().length < 10} onClick={() => void run()}>
          {busy ? "Analyzing…" : "Analyze token"}
        </button>
      </div>
      {!authorized && <p className="text-xs text-zinc-500">Tamper tests send requests, so they need the API to be marked as authorized.</p>}
      <ErrorText message={error} />

      {result && (
        <div className="flex flex-col gap-3 text-sm" role="status">
          <div className="grid gap-3 sm:grid-cols-2">
            {[
              ["Header", result.header],
              ["Claims", result.claims],
            ].map(([label, value]) => (
              <div key={String(label)}>
                <p className="mb-1 text-xs font-medium uppercase tracking-wider text-zinc-500">{String(label)}</p>
                <pre className="overflow-x-auto rounded-lg bg-zinc-100 p-2 text-xs dark:bg-zinc-800/60">{JSON.stringify(value, null, 2)}</pre>
              </div>
            ))}
          </div>
          {result.issues.length === 0 ? (
            <p className="text-emerald-600 dark:text-emerald-400">No issues found in the token.</p>
          ) : (
            <ul className="flex flex-col gap-1.5">
              {result.issues.map((i) => (
                <li key={i.check_id + i.title} className="flex items-center gap-2">
                  <Badge tone={i.severity as Severity}>{i.severity}</Badge>
                  {i.title}
                </li>
              ))}
            </ul>
          )}
          {result.tamper_status === "done" && (
            <div>
              <p className="mb-1 text-xs font-medium uppercase tracking-wider text-zinc-500">Tamper tests</p>
              <ul className="flex flex-col gap-1">
                {result.tamper.map((t) => (
                  <li key={t.name} className="flex items-center gap-2">
                    <Badge tone={t.accepted ? "critical" : "green"}>{t.accepted ? "accepted" : "rejected"}</Badge>
                    {t.name} <span className="text-zinc-500">(HTTP {t.status ?? "no response"})</span>
                  </li>
                ))}
              </ul>
              {result.resolved > 0 && <p className="mt-1 text-zinc-500">{result.resolved} earlier finding(s) resolved.</p>}
            </div>
          )}
          {TAMPER_NOTE[result.tamper_status] && <p className="text-amber-700 dark:text-amber-400">{TAMPER_NOTE[result.tamper_status]}</p>}
        </div>
      )}
    </section>
  );
}
