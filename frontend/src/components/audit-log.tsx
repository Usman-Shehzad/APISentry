"use client";

import { api } from "@/lib/api";
import { AuditFeed } from "@/components/audit-feed";
import { usePermissions } from "@/components/org-provider";

export function AuditLog() {
  const { canAuthorize } = usePermissions(); // admin or owner
  if (!canAuthorize) {
    return <p className="text-sm text-zinc-500">The audit log is visible to organization admins and owners.</p>;
  }
  return <AuditFeed load={api.listAuditLog} scope="org" />;
}
