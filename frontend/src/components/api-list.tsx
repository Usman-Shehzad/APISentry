"use client";

import Link from "next/link";
import { api } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { ApiForm } from "@/components/api-form";
import { usePermissions } from "@/components/org-provider";
import { Badge, ErrorText } from "@/components/ui";

export function ApiList() {
  const { data, error, loading, reload } = useFetch(api.listApis);
  const { canWrite } = usePermissions();

  return (
    <div className="flex flex-col gap-6">
      {canWrite ? (
        <ApiForm onCreated={reload} />
      ) : (
        <p className="text-sm text-zinc-500">You have read-only access in this organization.</p>
      )}
      <ErrorText message={error} />
      {loading ? (
        <p className="text-sm text-zinc-500">Loading…</p>
      ) : !data?.length ? (
        <p className="text-sm text-zinc-500">No APIs registered yet.</p>
      ) : (
        <div className="card overflow-x-auto"><table className="w-full text-left text-sm">
          <thead className="text-zinc-500">
            <tr>
              <th className="py-2">Name</th>
              <th>Base URL</th>
              <th>Env</th>
              <th>Auth</th>
              <th>Authorized</th>
            </tr>
          </thead>
          <tbody>
            {data.map((a) => (
              <tr key={a.id} className="border-t border-zinc-200 dark:border-zinc-800">
                <td className="py-2">
                  <Link href={`/apis/${a.id}`} className="font-medium underline">
                    {a.name}
                  </Link>
                </td>
                <td className="font-mono text-xs">{a.base_url}</td>
                <td>{a.environment}</td>
                <td>{a.auth_type}</td>
                <td>
                  <Badge tone={a.authorized ? "green" : "red"}>
                    {a.authorized ? "authorized" : "not authorized"}
                  </Badge>
                </td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
    </div>
  );
}
