"use client";

import { useState } from "react";
import { toast } from "sonner";
import { api, type ExposureSummary } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { ErrorText, Field, Section } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const ANON = "__anon__";

export function ExposureTest({ apiId, authorized, canWrite, onDone }: { apiId: number; authorized: boolean; canWrite: boolean; onDone: () => void }) {
  const identities = useFetch(() => api.listTestIdentities(apiId), apiId);
  const [identity, setIdentity] = useState(ANON);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ExposureSummary | null>(null);

  async function run() {
    setBusy(true);
    setError(null);
    try {
      const r = await api.runExposureTest(apiId, identity === ANON ? null : Number(identity));
      setResult(r);
      if (r.findings) toast.warning(`${r.findings} endpoint(s) return sensitive data`);
      else toast.success(`Checked ${r.checked} endpoint(s): nothing sensitive found`);
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "The check failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section
      title="Sensitive data in responses"
      description="Fetches the GET endpoints and looks for secrets, card numbers, emails, phone numbers and password-like fields in what the API really returns. Values are masked before anything is stored."
    >
      <div className="flex flex-col gap-4">
        <Field label="Fetch as">
          <Select value={identity} onValueChange={setIdentity} disabled={!canWrite}>
            <SelectTrigger aria-label="Fetch as" className="w-full sm:w-72"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value={ANON}>Anonymous</SelectItem>
              {identities.data?.map((i) => <SelectItem key={i.id} value={String(i.id)}>{i.label}</SelectItem>)}
            </SelectContent>
          </Select>
        </Field>
        {!authorized && <p className="text-sm text-amber-600 dark:text-amber-400">Authorize this API for testing to run this check.</p>}
        {canWrite && (
          <div>
            <Button disabled={busy || !authorized} onClick={() => void run()}>{busy ? "Checking…" : "Check responses"}</Button>
          </div>
        )}
        <ErrorText message={error} />
        {result && (
          <p className="text-sm text-muted-foreground">
            Fetched {result.sent_as}: {result.checked} endpoint(s) answered, {result.findings} with sensitive data
            {result.resolved ? `, ${result.resolved} resolved` : ""}. See Findings for details.
          </p>
        )}
      </div>
    </Section>
  );
}
