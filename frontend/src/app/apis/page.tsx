import { ApiList } from "@/components/api-list";
import { PageHeader } from "@/components/ui";

export default function ApisPage() {
  return (
    <>
      <PageHeader title="API Inventory" description="Registered APIs and the endpoints discovered for each." />
      <ApiList />
    </>
  );
}
