"use client";

import { useState } from "react";
import { toast } from "sonner";
import { api, type FuzzSummary } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { ErrorText, Field, Section } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const ANON = "__anon__";

export function FuzzTest({ apiId, authorized, canWrite, onDone }: { apiId: number; authorized: boolean; canWrite: boolean; onDone: () => void }) {
  const identities = useFetch(() => api.listTestIdentities(apiId), apiId);
  const [identity, setIdentity] = useState(ANON);
  const [examples, setExamples] = useState("20");
  const [budget, setBudget] = useState("30");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<FuzzSummary | null>(null);

  async function run() {
    setBusy(true);
    setError(null);
    try {
      const r = await api.runFuzzTest(apiId, identity === ANON ? null : Number(identity), Number(examples), Number(budget));
      setResult(r);
      if (r.findings) toast.warning(`Fuzzing found ${r.findings} problem(s)`);
      else toast.success(`Sent ${r.requests} request(s): no problems found`);
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "The check failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section
      title="Schema-based fuzzing"
      description="Generates inputs from the imported OpenAPI spec for GET/HEAD operations and reports 5xx errors and responses that break the documented schema, with the failing request as evidence. Rate-limited, capped in requests and time. Never sends POST, PUT, PATCH or DELETE."
    >
      <div className="flex flex-col gap-4">
        <Field label="Send as">
          <Select value={identity} onValueChange={setIdentity} disabled={!canWrite}>
            <SelectTrigger aria-label="Send as" className="w-full sm:w-72"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value={ANON}>Anonymous</SelectItem>
              {identities.data?.map((i) => <SelectItem key={i.id} value={String(i.id)}>{i.label}</SelectItem>)}
            </SelectContent>
          </Select>
        </Field>
        <div className="grid gap-4 sm:grid-cols-2 sm:max-w-xl">
          <Field label="Examples per operation">
            <Select value={examples} onValueChange={setExamples} disabled={!canWrite}>
              <SelectTrigger aria-label="Examples per operation" className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent>{["5", "20", "50"].map((n) => <SelectItem key={n} value={n}>{n}</SelectItem>)}</SelectContent>
            </Select>
          </Field>
          <Field label="Time budget">
            <Select value={budget} onValueChange={setBudget} disabled={!canWrite}>
              <SelectTrigger aria-label="Time budget" className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent>{["10", "30", "120"].map((n) => <SelectItem key={n} value={n}>{n} seconds</SelectItem>)}</SelectContent>
            </Select>
          </Field>
        </div>
        {!authorized && <p className="text-sm text-amber-600 dark:text-amber-400">Authorize this API for testing and import its OpenAPI spec to run this.</p>}
        {canWrite && (
          <div>
            <Button disabled={busy || !authorized} onClick={() => void run()}>{busy ? "Fuzzing…" : "Run fuzzing"}</Button>
          </div>
        )}
        <ErrorText message={error} />
        {result && (
          <p className="text-sm text-muted-foreground">
            Sent {result.sent_as}: {result.requests} request(s) over {result.operations} operation(s), {result.findings} problem(s)
            {result.stopped ? ` (stopped at the ${result.stopped})` : ""}
            {result.errors ? `, ${result.errors} could not be tested` : ""}. See Findings for details.
          </p>
        )}
      </div>
    </Section>
  );
}
