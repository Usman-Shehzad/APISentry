import { CoverageView } from "@/components/coverage-view";
import { PageHeader } from "@/components/ui";

export default function CoveragePage() {
  return (
    <>
      <PageHeader title="OWASP API Top 10" description="What APISentry checks for each OWASP API Security Top 10 (2023) category, whether it has run, and what is still open." />
      <CoverageView />
    </>
  );
}
