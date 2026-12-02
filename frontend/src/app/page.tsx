import { HealthBadge } from "@/components/health-badge";
import { Overview } from "@/components/overview";
import { PageHeader } from "@/components/ui";

export default function Home() {
  return (
    <>
      <PageHeader title="Overview" description="Your API attack surface at a glance." actions={<HealthBadge />} />
      <Overview />
    </>
  );
}
