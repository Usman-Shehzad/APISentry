"use client";

import { usePathname, useRouter } from "next/navigation";
import { Fragment, useEffect, type ReactNode } from "react";
import { useAuth } from "@/components/auth-provider";
import { useOrg } from "@/components/org-provider";

const PUBLIC_PATHS = ["/login", "/register"];

/** Sends signed-out visitors to /login and signed-in users away from the auth pages. */
export function AuthGate({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const { ready, current } = useOrg();
  const pathname = usePathname();
  const router = useRouter();
  const isPublic = PUBLIC_PATHS.includes(pathname);

  useEffect(() => {
    if (status === "anonymous" && !isPublic) router.replace("/login");
    if (status === "authenticated" && isPublic) router.replace("/");
  }, [status, isPublic, router]);

  if (status === "loading" || (status === "authenticated" && !ready)) {
    return <p className="text-sm text-zinc-500">Loading…</p>;
  }
  if ((status === "anonymous") !== isPublic) return null; // redirecting
  // Keyed by organization so every page remounts and refetches when the user switches.
  return <Fragment key={current?.id ?? "none"}>{children}</Fragment>;
}
