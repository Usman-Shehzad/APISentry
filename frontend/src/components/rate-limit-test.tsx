"use client";

import { useState } from "react";
import { api, type Endpoint } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { Badge, ErrorText, Field, Section } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const ANON = "__anon__";
const OUTCOME = {
  throttled: { tone: "green", label: "throttled" },
  not_throttled: { tone: "medium", label: "no limit observed" },
  inconclusive: { tone: "gray", label: "inconclusive" },
} as const;

export function RateLimitTest({ apiId, authorized, canWrite, endpoints }: { apiId: number; authorized: boolean; canWrite: boolean; endpoints: Endpoint[] }) {
  const saved = useFetch(() => api.getRateLimit(apiId), apiId);
  const identities = useFetch(() => api.listTestIdentities(apiId), apiId);
  const [endpointId, setEndpointId] = useState<string | null>(null);
  const [identityId, setIdentityId] = useState<string | null>(null);
  const [requests, setRequests] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const testable = endpoints.filter((e) => e.method === "GET" || e.method === "HEAD");
  // Fields start from the last run until the user changes them.
  const endpoint = endpointId ?? String(saved.data?.endpoint_id ?? "");
  const identity = identityId ?? String(saved.data?.identity_id ?? ANON);
  const count = requests ?? String(saved.data?.requests ?? 30);
  const result = saved.data?.result;

  async function run() {
    setBusy(true);
    setError(null);
    try {
      await api.runRateLimit(apiId, {
        endpoint_id: Number(endpoint),
        identity_id: identity === ANON ? null : Number(identity),
        requests: Number(count),
      });
      await saved.reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "The check failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section
      title="Rate limiting"
      description="Sends a short burst (10 to 50 requests, one at a time, about 5 seconds) to one GET or HEAD endpoint and stops as soon as the API pushes back."
    >
      {!testable.length ? (
        <p className="text-sm text-muted-foreground">Add or import a GET endpoint first.</p>
      ) : (
        <div className="flex flex-col gap-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Endpoint">
              <Select value={endpoint} onValueChange={setEndpointId} disabled={!canWrite}>
                <SelectTrigger aria-label="Endpoint" className="w-full"><SelectValue placeholder="Choose one" /></SelectTrigger>
                <SelectContent>
                  {testable.map((e) => <SelectItem key={e.id} value={String(e.id)}>{e.method} {e.path}</SelectItem>)}
                </SelectContent>
              </Select>
            </Field>
            <Field label="Send as">
              <Select value={identity} onValueChange={setIdentityId} disabled={!canWrite}>
                <SelectTrigger aria-label="Send as" className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value={ANON}>Anonymous</SelectItem>
                  {identities.data?.map((i) => <SelectItem key={i.id} value={String(i.id)}>{i.label}</SelectItem>)}
                </SelectContent>
              </Select>
            </Field>
            <Field label="Requests (10–50)">
              <Input type="number" min={10} max={50} value={count} onChange={(e) => setRequests(e.target.value)} disabled={!canWrite} />
            </Field>
          </div>
          {!authorized && <p className="text-sm text-amber-600 dark:text-amber-400">Authorize this API for testing to run this check.</p>}
          {canWrite && (
            <div>
              <Button disabled={busy || !authorized || !endpoint} onClick={() => void run()}>{busy ? "Testing…" : "Check rate limiting"}</Button>
            </div>
          )}
          <ErrorText message={error} />
          {result && (
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <Badge tone={OUTCOME[result.outcome].tone}>{OUTCOME[result.outcome].label}</Badge>
              <span className="text-muted-foreground">{result.detail}</span>
              {saved.data?.ran_at && <span className="text-muted-foreground">· {new Date(saved.data.ran_at).toLocaleString()}</span>}
            </div>
          )}
        </div>
      )}
    </Section>
  );
}
