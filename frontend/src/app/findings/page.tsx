import { FindingList } from "@/components/finding-list";
import { PageHeader } from "@/components/ui";

export default function FindingsPage() {
  return (
    <>
      <PageHeader title="Findings" description="Suspected issues with the evidence behind them." />
      <FindingList />
    </>
  );
}
