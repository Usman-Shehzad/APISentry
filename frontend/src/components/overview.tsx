"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { api } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { MethodBars, SeverityDonut, TrendChart } from "@/components/charts";
import { BugIcon, CheckIcon, ServerIcon, ShieldIcon } from "@/components/icons";
import { ErrorText } from "@/components/ui";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

function Stat({
  label,
  value,
  icon,
  tint,
  warn,
  href,
}: {
  label: string;
  value: number;
  icon: ReactNode;
  tint: string;
  warn?: boolean;
  href: string;
}) {
  return (
    <Link href={href} className="group block rounded-xl outline-none focus-visible:ring-3 focus-visible:ring-ring/50">
      <Card className="transition group-hover:-translate-y-0.5 group-hover:shadow-md">
        <CardContent className="flex items-center gap-4">
          <span className={cn("grid size-12 shrink-0 place-items-center rounded-xl", tint)}>{icon}</span>
          <div className="min-w-0">
            <div className={cn("text-3xl font-semibold tracking-tight", warn && value > 0 && "text-destructive")}>{value}</div>
            <div className="truncate text-sm text-muted-foreground">{label}</div>
          </div>
        </CardContent>
      </Card>
    </Link>
  );
}

function OverviewSkeleton() {
  return (
    <div className="flex flex-col gap-6" aria-busy>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-24 rounded-xl" />
        ))}
      </div>
      <div className="grid gap-4 xl:grid-cols-3">
        <Skeleton className="h-80 rounded-xl xl:col-span-2" />
        <Skeleton className="h-80 rounded-xl" />
      </div>
    </div>
  );
}

export function Overview() {
  const { data, error, loading } = useFetch(api.summary);
  const findings = useFetch(api.findingsSummary);
  const trend = useFetch(() => api.scanTrend(30));
  if (error) return <ErrorText message={error} />;
  if (loading || !data) return <OverviewSkeleton />;

  const total = findings.data?.total_unresolved ?? 0;
  const bySeverity = findings.data?.unresolved_by_severity ?? {};

  return (
    <div className="flex flex-col gap-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat href="/apis" label="APIs registered" value={data.total_apis} icon={<ServerIcon />} tint="bg-indigo-500/12 text-indigo-500" />
        <Stat href="/apis" label="Authorized to test" value={data.authorized_apis} icon={<ShieldIcon />} tint="bg-emerald-500/12 text-emerald-500" />
        <Stat href="/apis" label="Endpoints" value={data.total_endpoints} icon={<CheckIcon />} tint="bg-sky-500/12 text-sky-500" />
        <Stat href="/findings" label="Unresolved findings" value={total} icon={<BugIcon />} tint="bg-rose-500/12 text-rose-500" warn />
      </div>

      {trend.data?.some((p) => p.open_total > 0) && (
        <Card>
          <CardHeader>
            <CardTitle>Open findings over time</CardTitle>
            <CardDescription>From each API&apos;s latest scan, last 30 days.</CardDescription>
          </CardHeader>
          <CardContent>
            <TrendChart data={trend.data} />
          </CardContent>
        </Card>
      )}

      <div className="grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader>
            <CardTitle>Unresolved findings by severity</CardTitle>
            <CardDescription>Open and confirmed findings across all your APIs.</CardDescription>
          </CardHeader>
          <CardContent>
            {total === 0 ? (
              <div className="flex flex-col items-center gap-3 py-10 text-center">
                <p className="text-sm text-muted-foreground">Nothing unresolved. Findings appear here after you import a spec or run a test.</p>
                <Button asChild variant="outline">
                  <Link href="/apis">Go to API Inventory</Link>
                </Button>
              </div>
            ) : (
              <SeverityDonut counts={bySeverity} />
            )}
          </CardContent>
        </Card>

        <div className="flex flex-col gap-4">
          <Card>
            <CardHeader>
              <CardTitle>Endpoint hygiene</CardTitle>
            </CardHeader>
            <CardContent>
              <dl className="flex flex-col gap-2.5 text-sm">
                {[
                  ["Marked unauthenticated", data.unauthenticated_endpoints, true],
                  ["Auth unknown", data.unknown_auth_endpoints, false],
                  ["Undocumented", data.undocumented_endpoints, false],
                ].map(([label, n, warn]) => (
                  <div key={String(label)} className="flex items-center justify-between">
                    <dt className="text-muted-foreground">{label}</dt>
                    <dd className={cn("font-medium", warn && Number(n) > 0 && "text-destructive")}>{n}</dd>
                  </div>
                ))}
              </dl>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Endpoints by method</CardTitle>
            </CardHeader>
            <CardContent>
              <MethodBars data={data.endpoints_by_method} />
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
