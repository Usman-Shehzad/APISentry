"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { useAuth } from "@/components/auth-provider";

const PUBLIC_PATHS = ["/login", "/register"];

/** Sends signed-out visitors to /login and signed-in users away from the auth pages. */
export function AuthGate({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const isPublic = PUBLIC_PATHS.includes(pathname);

  useEffect(() => {
    if (status === "anonymous" && !isPublic) router.replace("/login");
    if (status === "authenticated" && isPublic) router.replace("/");
  }, [status, isPublic, router]);

  if (status === "loading") return <p className="text-sm text-zinc-500">Loading…</p>;
  if ((status === "anonymous") !== isPublic) return null; // redirecting
  return <>{children}</>;
}
