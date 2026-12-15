"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import { useOrg } from "@/components/org-provider";
import { useFetch } from "@/lib/use-fetch";
import { ErrorText } from "@/components/ui";
import { Button } from "@/components/ui/button";

export function AcceptInvitation() {
  const token = useSearchParams().get("token") ?? "";
  const { user } = useAuth();
  const { reload } = useOrg();
  const router = useRouter();
  const preview = useFetch(() => (token ? api.previewInvitation(token) : Promise.reject(new Error("Missing invitation token"))), token);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function accept() {
    setBusy(true);
    setError(null);
    try {
      const org = await api.acceptInvitation(token);
      router.replace("/organization");
      await reload(org.id); // switch into the organization just joined
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not accept the invitation");
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-md flex-col gap-4">
      <h1 className="text-2xl font-semibold">Organization invitation</h1>
      {preview.loading && <p className="text-sm text-zinc-500">Checking invitation…</p>}
      <ErrorText message={preview.error} />
      {preview.error && (
        <p className="text-sm text-zinc-600 dark:text-zinc-400">
          You are signed in as {user?.email}. The invitation must be opened with the account it was sent to.{" "}
          <Link href="/account" className="underline">
            Account
          </Link>
        </p>
      )}
      {preview.data && (
        <>
          <p>
            You have been invited to join <strong>{preview.data.organization_name}</strong> as{" "}
            <strong>{preview.data.role}</strong>.
          </p>
          <ErrorText message={error} />
          <Button onClick={accept} disabled={busy}>
            {busy ? "Joining…" : "Accept invitation"}
          </Button>
        </>
      )}
    </div>
  );
}
