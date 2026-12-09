"use client";

import { useState } from "react";
import type { AuditEntry, AuditPage } from "@/lib/api";
import { AUDIT_CATEGORIES, detailText, VERBS, when } from "@/lib/audit";
import { useFetch } from "@/lib/use-fetch";
import { Badge, ErrorText, inputClass } from "@/components/ui";

const PAGE_SIZE = 25;
const TONES = { api: "low", endpoint: "gray", spec: "gray", authtest: "medium", jwt: "medium", finding: "medium", member: "red", invitation: "green", org: "gray" } as const;

function Entry({ e, showActor }: { e: AuditEntry; showActor: boolean }) {
  const { rel, full } = when(e.created_at);
  const detail = detailText(e);
  const category = e.action.split(".")[0] as keyof typeof TONES;
  return (
    <li className="flex flex-wrap items-start gap-x-4 gap-y-1 px-4 py-3 text-sm">
      <time dateTime={e.created_at} title={full} className="w-24 shrink-0 pt-0.5 text-xs text-zinc-500">
        {rel}
      </time>
      <div className="min-w-0 flex-1">
        <p>
          {showActor && <span className="font-medium">{e.actor_email ?? "A removed user"} </span>}
          <span className="text-zinc-600 dark:text-zinc-400">{showActor ? VERBS[e.action] ?? e.action : capitalize(VERBS[e.action] ?? e.action)}</span>
          {e.target_label && <span className="font-medium"> {e.target_label}</span>}
        </p>
        {detail && <p className="text-xs text-zinc-500">{detail}</p>}
      </div>
      <Badge tone={TONES[category] ?? "gray"}>{category}</Badge>
    </li>
  );
}

const capitalize = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** A filterable, paged audit list. `load` decides whose entries it shows (the whole organization, or just you). */
export function AuditFeed({
  load,
  scope,
  showActor = true,
  empty = "No activity recorded yet.",
}: {
  load: (category: string, limit: number, offset: number) => Promise<AuditPage>;
  scope: string;
  showActor?: boolean;
  empty?: string;
}) {
  const [category, setCategory] = useState("");
  const [page, setPage] = useState(0);
  const { data, error, loading } = useFetch(() => load(category, PAGE_SIZE, page * PAGE_SIZE), `${scope}|${category}|${page}`);
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <select
          aria-label="Category"
          className={`${inputClass} w-56`}
          value={category}
          onChange={(e) => {
            setCategory(e.target.value);
            setPage(0);
          }}
        >
          {AUDIT_CATEGORIES.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        {data && <span className="text-sm text-zinc-500">{data.total} event{data.total === 1 ? "" : "s"}</span>}
      </div>

      <ErrorText message={error} />
      {loading && !data ? (
        <div className="card h-40 animate-pulse" aria-busy />
      ) : !data?.items.length ? (
        <p className="text-sm text-zinc-500">{empty}</p>
      ) : (
        <ol className="card divide-y divide-zinc-200 dark:divide-zinc-800">
          {data.items.map((e) => (
            <Entry key={e.id} e={e} showActor={showActor} />
          ))}
        </ol>
      )}

      {pages > 1 && (
        <div className="flex items-center gap-3 text-sm">
          <button className="btn" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>
            Newer
          </button>
          <span className="text-zinc-500">
            Page {page + 1} of {pages}
          </span>
          <button className="btn" disabled={page + 1 >= pages} onClick={() => setPage((p) => p + 1)}>
            Older
          </button>
        </div>
      )}
    </div>
  );
}
