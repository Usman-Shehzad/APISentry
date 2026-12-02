"use client";

import Link from "next/link";
import { useAuth } from "@/components/auth-provider";
import { useOrg } from "@/components/org-provider";

const linkClass = "text-zinc-600 hover:text-foreground dark:text-zinc-400";

export function Nav() {
  const { user, logout } = useAuth();
  const { orgs, current, switchOrg } = useOrg();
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
              <select
                aria-label="Organization"
                value={current?.id ?? ""}
                onChange={(e) => switchOrg(Number(e.target.value))}
                className="max-w-48 rounded border border-zinc-300 bg-transparent px-2 py-1 dark:border-zinc-700"
              >
                {orgs.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.name}
                  </option>
                ))}
              </select>
              <Link href="/organization" className={linkClass}>
                Organization
              </Link>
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
