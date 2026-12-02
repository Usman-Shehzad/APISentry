import { FindingList } from "@/components/finding-list";

export default function FindingsPage() {
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-2xl font-semibold">Findings</h1>
      <FindingList />
    </div>
  );
}
