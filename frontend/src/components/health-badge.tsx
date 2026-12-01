"use client";

import { api } from "@/lib/api";
import { useFetch } from "@/lib/use-fetch";
import { Badge } from "@/components/ui";

export function HealthBadge() {
  const { data, error, loading } = useFetch(api.health);
  if (loading) return <Badge tone="gray">Backend: checking…</Badge>;
  if (error || data?.status !== "ok") return <Badge tone="red">Backend: unreachable</Badge>;
  return <Badge tone="green">Backend: ok (v{data.version})</Badge>;
}
