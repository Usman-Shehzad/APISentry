import { HealthBadge } from "@/components/health-badge";
import { Overview } from "@/components/overview";
import { OverviewScans } from "@/components/overview-scans";
import { PageHeader } from "@/components/ui";

export default function Home() {
  return (
    <>
      <PageHeader title="Overview" description="Your API attack surface at a glance." actions={<HealthBadge />} />
      <div className="flex flex-col gap-6">
        <Overview />
        <OverviewScans />
      </div>
    </>
  );
}
