"use client";

import { api } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { ErrorText } from "@/components/ui";

function Card({ label, value, warn }: { label: string; value: number; warn?: boolean }) {
  return (
    <div className="rounded border border-zinc-200 p-4 dark:border-zinc-800">
      <div className={`text-2xl font-semibold ${warn && value > 0 ? "text-red-600 dark:text-red-400" : ""}`}>
        {value}
      </div>
      <div className="text-sm text-zinc-500">{label}</div>
    </div>
  );
}

export function Overview() {
  const { data, error, loading } = useFetch(api.summary);
  if (error) return <ErrorText message={error} />;
  if (loading || !data) return <p className="text-sm text-zinc-500">Loading…</p>;

  const methods = Object.entries(data.endpoints_by_method);
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <Card label="APIs" value={data.total_apis} />
        <Card label="Authorized to test" value={data.authorized_apis} />
        <Card label="Endpoints" value={data.total_endpoints} />
        <Card label="Marked unauthenticated" value={data.unauthenticated_endpoints} warn />
        <Card label="Auth unknown" value={data.unknown_auth_endpoints} />
        <Card label="Undocumented" value={data.undocumented_endpoints} />
      </div>
      {methods.length > 0 && (
        <div className="flex flex-wrap gap-2 text-xs">
          {methods.map(([m, n]) => (
            <span key={m} className="rounded bg-zinc-100 px-2 py-1 font-mono dark:bg-zinc-800">
              {m} {n}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
