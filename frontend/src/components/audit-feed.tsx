"use client";

import { useState } from "react";
import type { AuditEntry, AuditPage } from "@/lib/api";
import { AUDIT_CATEGORIES, detailText, VERBS, when } from "@/lib/audit";
import { useFetch } from "@/lib/use-fetch";
import { FilterSelect } from "@/components/filter-select";
import { Badge, ErrorText } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

const PAGE_SIZE = 25;
const TONES = { api: "low", endpoint: "gray", spec: "gray", authtest: "medium", jwt: "medium", finding: "medium", member: "red", invitation: "green", org: "gray" } as const;

const capitalize = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

function Entry({ e, showActor }: { e: AuditEntry; showActor: boolean }) {
  const { rel, full } = when(e.created_at);
  const detail = detailText(e);
  const category = e.action.split(".")[0] as keyof typeof TONES;
  return (
    <li className="flex flex-wrap items-start gap-x-4 gap-y-1 px-4 py-3 text-sm">
      <time dateTime={e.created_at} title={full} className="w-24 shrink-0 pt-0.5 text-xs text-muted-foreground">
        {rel}
      </time>
      <div className="min-w-0 flex-1">
        <p>
          {showActor && <span className="font-medium">{e.actor_email ?? "A removed user"} </span>}
          <span className="text-muted-foreground">{showActor ? (VERBS[e.action] ?? e.action) : capitalize(VERBS[e.action] ?? e.action)}</span>
          {e.target_label && <span className="font-medium"> {e.target_label}</span>}
        </p>
        {detail && <p className="text-xs text-muted-foreground">{detail}</p>}
      </div>
      <Badge tone={TONES[category] ?? "gray"}>{category}</Badge>
    </li>
  );
}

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
        <FilterSelect
          label="Category"
          value={category}
          onChange={(v) => {
            setCategory(v);
            setPage(0);
          }}
          allLabel="All activity"
          options={AUDIT_CATEGORIES.filter(([k]) => k).map(([value, label]) => ({ value, label }))}
          className="w-56"
        />
        {data && <span className="text-sm text-muted-foreground">{data.total} event{data.total === 1 ? "" : "s"}</span>}
      </div>

      <ErrorText message={error} />
      {loading && !data ? (
        <Skeleton className="h-40 rounded-xl" />
      ) : !data?.items.length ? (
        <p className="text-sm text-muted-foreground">{empty}</p>
      ) : (
        <ol className="divide-y overflow-hidden rounded-xl bg-card ring-1 ring-foreground/10">
          {data.items.map((e) => (
            <Entry key={e.id} e={e} showActor={showActor} />
          ))}
        </ol>
      )}

      {pages > 1 && (
        <div className="flex items-center gap-3 text-sm">
          <Button variant="outline" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>
            Newer
          </Button>
          <span className="text-muted-foreground">
            Page {page + 1} of {pages}
          </span>
          <Button variant="outline" disabled={page + 1 >= pages} onClick={() => setPage((p) => p + 1)}>
            Older
          </Button>
        </div>
      )}
    </div>
  );
}
