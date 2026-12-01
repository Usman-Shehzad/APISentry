import { notFound } from "next/navigation";
import { Suspense } from "react";
import { ApiDetail } from "@/components/api-detail";

async function Detail({ params }: { params: Promise<{ id: string }> }) {
  const id = Number((await params).id);
  if (!Number.isInteger(id) || id < 1) notFound();
  return <ApiDetail id={id} />;
}

export default function ApiPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<p className="text-sm text-zinc-500">Loading…</p>}>
      <Detail params={params} />
    </Suspense>
  );
}
