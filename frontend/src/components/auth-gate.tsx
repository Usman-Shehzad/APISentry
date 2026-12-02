"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Fragment, useEffect, type ReactNode } from "react";
import { useAuth } from "@/components/auth-provider";
import { useOrg } from "@/components/org-provider";
import { safeNext } from "@/lib/redirect";

const PUBLIC_PATHS = ["/login", "/register"];

/** Sends signed-out visitors to /login and signed-in users away from the auth pages. */
export function AuthGate({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const { ready, current } = useOrg();
  const pathname = usePathname();
  const router = useRouter();
  const search = useSearchParams();
  const isPublic = PUBLIC_PATHS.includes(pathname);

  useEffect(() => {
    if (status === "anonymous" && !isPublic) {
      // Remember where the visitor was headed (e.g. an invitation link) and return after sign-in.
      const here = pathname + (search.toString() ? `?${search}` : "");
      router.replace(here === "/" ? "/login" : `/login?next=${encodeURIComponent(here)}`);
    }
    if (status === "authenticated" && isPublic) router.replace(safeNext(search.get("next")) ?? "/");
  }, [status, isPublic, router, pathname, search]);

  if (status === "loading" || (status === "authenticated" && !ready)) {
    return <p className="text-sm text-zinc-500">Loading…</p>;
  }
  if ((status === "anonymous") !== isPublic) return null; // redirecting
  // Keyed by organization so every page remounts and refetches when the user switches.
  return <Fragment key={current?.id ?? "none"}>{children}</Fragment>;
}
