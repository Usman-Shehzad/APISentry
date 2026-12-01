import { ApiList } from "@/components/api-list";

export default function ApisPage() {
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-2xl font-semibold">API Inventory</h1>
      <ApiList />
    </div>
  );
}
