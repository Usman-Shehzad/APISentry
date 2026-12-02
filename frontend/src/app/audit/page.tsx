import { AuditLog } from "@/components/audit-log";
import { PageHeader } from "@/components/ui";

export default function AuditPage() {
  return (
    <>
      <PageHeader title="Audit Log" description="Who did what in this organization, newest first." />
      <AuditLog />
    </>
  );
}
