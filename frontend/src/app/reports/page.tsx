import { Reports } from "@/components/reports";
import { PageHeader } from "@/components/ui";

export default function ReportsPage() {
  return (
    <>
      <PageHeader title="Reports" description="Executive summary and technical findings grouped by OWASP API Top 10, as PDF or HTML." />
      <Reports />
    </>
  );
}
