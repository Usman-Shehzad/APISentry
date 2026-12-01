import Link from "next/link";
import { HealthBadge } from "@/components/health-badge";
import { Overview } from "@/components/overview";

export default function Home() {
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-2xl font-semibold">Overview</h1>
      <HealthBadge />
      <Overview />
      <Link href="/apis" className="text-sm underline">
        Go to API Inventory →
      </Link>
    </div>
  );
}
