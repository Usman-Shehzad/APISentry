"use client";

import Link from "next/link";
import { useAuth } from "@/components/auth-provider";

const linkClass = "text-zinc-600 hover:text-foreground dark:text-zinc-400";

export function Nav() {
  const { user, logout } = useAuth();
  return (
    <header className="border-b border-zinc-200 dark:border-zinc-800">
      <nav className="mx-auto flex max-w-5xl items-center gap-6 px-6 py-4 text-sm">
        <Link href="/" className="text-base font-semibold">
          API Sentinel
        </Link>
        {user && (
          <>
            <Link href="/apis" className={linkClass}>
              API Inventory
            </Link>
            <Link href="/findings" className={linkClass}>
              Findings
            </Link>
            <span className="ml-auto flex items-center gap-4">
              <Link href="/account" className={linkClass}>
                {user.email}
              </Link>
              <button className="underline" onClick={() => void logout()}>
                Log out
              </button>
            </span>
          </>
        )}
      </nav>
    </header>
  );
}
