"use client";

import { toast } from "sonner";
import type { Evidence } from "@/lib/api";
import { Badge } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

const SKIP_IN_CURL = new Set(["host", "content-length", "accept-encoding", "connection"]);

function pretty(body: string | null): string {
  if (!body) return "";
  try {
    return JSON.stringify(JSON.parse(body), null, 2);
  } catch {
    return body;
  }
}

function statusTone(status: number): "green" | "gray" | "medium" | "red" {
  if (status < 300) return "green";
  if (status < 400) return "gray";
  if (status < 500) return "medium";
  return "red";
}

const q = (s: string) => `'${s.replace(/'/g, `'\\''`)}'`;

/** A reproducible curl command. Secrets in stored evidence are already redacted, so the copied
 * command needs the real credential pasted back in before it can be replayed. */
function toCurl(e: Evidence): string {
  const parts = ["curl", "-i", "-X", e.request_method ?? "GET", q(e.request_url ?? "")];
  for (const [k, v] of Object.entries(e.request_headers ?? {})) {
    if (!SKIP_IN_CURL.has(k.toLowerCase())) parts.push("-H", q(`${k}: ${String(v)}`));
  }
  if (e.request_body) parts.push("--data-raw", q(e.request_body));
  return parts.join(" ");
}

function Headers({ headers }: { headers: Record<string, unknown> | null }) {
  const entries = Object.entries(headers ?? {});
  if (!entries.length) return null;
  return (
    <details className="rounded-lg border">
      <summary className="cursor-pointer px-3 py-2 text-xs font-medium text-muted-foreground select-none">
        Headers ({entries.length})
      </summary>
      <dl className="grid grid-cols-[minmax(8rem,auto)_1fr] gap-x-4 gap-y-1 border-t px-3 py-2 font-mono text-xs">
        {entries.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-muted-foreground">{k}</dt>
            <dd className="break-all">{String(v)}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}

function Body({ text }: { text: string }) {
  if (!text) return <p className="text-xs text-muted-foreground">No body.</p>;
  return <pre className="max-h-80 overflow-auto rounded-lg bg-muted p-3 font-mono text-xs">{text}</pre>;
}

export function EvidenceViewer({ e }: { e: Evidence }) {
  const hasRequest = !!(e.request_method || e.request_url);
  const hasResponse = e.response_status !== null;

  async function copyCurl() {
    try {
      await navigator.clipboard.writeText(toCurl(e));
      toast.success("curl command copied (redacted values must be replaced)");
    } catch {
      toast.error("Could not copy to the clipboard");
    }
  }

  return (
    <div className="flex flex-col gap-3 rounded-xl border p-4">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <strong>{e.label}</strong>
        {e.account_context && <Badge tone="gray">{e.account_context}</Badge>}
        {hasResponse && <Badge tone={statusTone(e.response_status!)}>HTTP {e.response_status}</Badge>}
        <span className="text-xs text-muted-foreground">{new Date(e.captured_at).toLocaleString()}</span>
        {hasRequest && (
          <Button variant="outline" size="sm" className="ml-auto" onClick={() => void copyCurl()}>
            Copy as curl
          </Button>
        )}
      </div>
      {e.note && <p className="text-sm text-muted-foreground">{e.note}</p>}

      {(hasRequest || hasResponse) && (
        <Tabs defaultValue={hasResponse ? "response" : "request"}>
          <TabsList>
            {hasRequest && <TabsTrigger value="request">Request</TabsTrigger>}
            {hasResponse && <TabsTrigger value="response">Response</TabsTrigger>}
          </TabsList>
          {hasRequest && (
            <TabsContent value="request" className="flex flex-col gap-2">
              <p className="font-mono text-xs break-all">
                <span className="font-semibold">{e.request_method}</span> {e.request_url}
              </p>
              <Headers headers={e.request_headers} />
              <Body text={pretty(e.request_body)} />
            </TabsContent>
          )}
          {hasResponse && (
            <TabsContent value="response" className="flex flex-col gap-2">
              <Headers headers={e.response_headers} />
              <Body text={pretty(e.response_body)} />
            </TabsContent>
          )}
        </Tabs>
      )}
    </div>
  );
}
