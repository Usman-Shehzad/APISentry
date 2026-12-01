import Link from "next/link";
import { HealthBadge } from "@/components/health-badge";

export default function Home() {
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-2xl font-semibold">Overview</h1>
      <HealthBadge />
      <p className="text-sm text-zinc-600 dark:text-zinc-400">
        Register the APIs you are authorized to test, then build their endpoint inventory.
      </p>
      <Link href="/apis" className="text-sm underline">
        Go to API Inventory →
      </Link>
    </div>
  );
}
