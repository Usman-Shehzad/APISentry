"use client";

import { useState } from "react";
import { toast } from "sonner";
import { api, type ZapSummary } from "@/lib/api";
import { ErrorText, Field, Section } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

export function ZapScan({ apiId, authorized, canWrite }: { apiId: number; authorized: boolean; canWrite: boolean }) {
  const [budget, setBudget] = useState("90");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ZapSummary | null>(null);

  async function run() {
    setBusy(true);
    setError(null);
    try {
      const r = await api.runZapScan(apiId, Number(budget));
      setResult(r);
      toast.success(`ZAP reported ${r.findings} issue(s) from ${r.urls_found} URL(s)`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "The ZAP scan failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section
      title="OWASP ZAP"
      description="Spiders the API (GET requests, this API's address only) and imports ZAP's passive-scan alerts such as missing security headers and information leaks. No active attacks are sent. Needs the ZAP service to be configured by an administrator."
    >
      <div className="flex flex-col gap-4">
        <Field label="Time budget">
          <Select value={budget} onValueChange={setBudget} disabled={!canWrite}>
            <SelectTrigger aria-label="Time budget" className="w-full sm:w-72"><SelectValue /></SelectTrigger>
            <SelectContent>
              {["30", "90", "300"].map((n) => <SelectItem key={n} value={n}>{n} seconds</SelectItem>)}
            </SelectContent>
          </Select>
        </Field>
        {!authorized && <p className="text-sm text-amber-600 dark:text-amber-400">Authorize this API for testing to run this scan.</p>}
        {canWrite && (
          <div>
            <Button disabled={busy || !authorized} onClick={() => void run()}>{busy ? "Scanning…" : "Run ZAP scan"}</Button>
          </div>
        )}
        <ErrorText message={error} />
        {result && (
          <p className="text-sm text-muted-foreground">
            Found {result.urls_found} URL(s) and {result.alerts} alert(s); {result.findings} finding(s), {result.created} new
            {result.stopped ? ` (stopped at the ${result.stopped})` : ""}. See Findings for details.
          </p>
        )}
      </div>
    </Section>
  );
}
