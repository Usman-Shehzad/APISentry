"use client";

import Link from "next/link";
import { useState } from "react";
import { api, type AuthTestSummary } from "@/lib/api";
import { ErrorText } from "@/components/ui";
import { Button } from "@/components/ui/button";

export function AuthTest({ apiId, authorized, canWrite, onDone }: { apiId: number; authorized: boolean; canWrite: boolean; onDone: () => void }) {
  const [result, setResult] = useState<AuthTestSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run() {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult(await api.runAuthTest(apiId));
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Authentication test failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card flex flex-col gap-3 p-4">
      <h2 className="font-medium">Authentication test</h2>
      <p className="text-sm text-muted-foreground">
        Calls each endpoint the spec marks as secured, using GET/HEAD only, with no token, a malformed token and a
        forged expired token. Any success response is reported with its evidence. Data-changing endpoints are never
        called.
      </p>
      {!authorized && (
        <p className="text-sm text-amber-700 dark:text-amber-400">
          Mark this API as authorized (admin) before testing: this sends real requests to it.
        </p>
      )}
      {canWrite && (
        <div>
          <Button disabled={busy || !authorized} onClick={() => void run()}>
            {busy ? "Testing…" : "Run authentication test"}
          </Button>
        </div>
      )}
      <ErrorText message={error} />
      {result && (
        <div className="text-sm" role="status">
          <p>
            Probed <strong>{result.tested}</strong> endpoint(s):{" "}
            <strong className={result.findings ? "text-red-500" : ""}>{result.findings} issue(s)</strong>
            {result.resolved > 0 && `, ${result.resolved} resolved since last run`}.
          </p>
          <p className="text-muted-foreground">
            Skipped {result.skipped_mutating} data-changing and {result.skipped_unsecured} not marked as secured.
            {result.unreachable > 0 && ` ${result.unreachable} request(s) failed to connect.`}
          </p>
          {result.findings > 0 && (
            <Link href="/findings" className="text-brand underline underline-offset-4">
              View findings →
            </Link>
          )}
        </div>
      )}
    </section>
  );
}
