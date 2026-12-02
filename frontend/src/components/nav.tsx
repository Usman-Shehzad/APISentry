"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/components/auth-provider";
import { useOrg } from "@/components/org-provider";

function Logo() {
  return (
    <Link href="/" className="group flex items-center gap-2.5 text-base font-semibold tracking-tight">
      <span className="grid size-8 place-items-center rounded-lg bg-linear-to-br from-accent to-accent-2 text-white shadow-md shadow-indigo-500/30 transition group-hover:scale-105">
        <svg viewBox="0 0 24 24" className="size-4.5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M12 3 4.5 6v5.5c0 4.6 3.1 8 7.5 9.5 4.4-1.5 7.5-4.9 7.5-9.5V6L12 3Z" />
          <path d="m9 12 2.2 2.2L15.5 10" />
        </svg>
      </span>
      <span>
        API<span className="bg-linear-to-r from-accent to-accent-2 bg-clip-text text-transparent">Sentry</span>
      </span>
    </Link>
  );
}

function NavLink({ href, children }: { href: string; children: React.ReactNode }) {
  const pathname = usePathname();
  const active = pathname === href || pathname.startsWith(`${href}/`);
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={`rounded-lg px-3 py-1.5 transition ${
        active
          ? "bg-accent/10 font-medium text-accent dark:text-indigo-300"
          : "text-zinc-600 hover:bg-zinc-100 hover:text-foreground dark:text-zinc-400 dark:hover:bg-zinc-800/60"
      }`}
    >
      {children}
    </Link>
  );
}

export function Nav() {
  const { user, logout } = useAuth();
  const { orgs, current, switchOrg } = useOrg();
  return (
    <header className="sticky top-0 z-10 border-b border-zinc-200/70 bg-background/70 backdrop-blur-md dark:border-zinc-800/70">
      <nav className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-2 gap-y-2 px-6 py-3 text-sm">
        <Logo />
        {user && (
          <>
            <span className="ml-4 flex items-center gap-1">
              <NavLink href="/apis">API Inventory</NavLink>
              <NavLink href="/findings">Findings</NavLink>
            </span>
            <span className="ml-auto flex items-center gap-2">
              <select
                aria-label="Organization"
                value={current?.id ?? ""}
                onChange={(e) => switchOrg(Number(e.target.value))}
                className="input w-auto max-w-48"
              >
                {orgs.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.name}
                  </option>
                ))}
              </select>
              <NavLink href="/organization">Organization</NavLink>
              <NavLink href="/account">{user.email}</NavLink>
              <button
                className="rounded-lg px-3 py-1.5 text-zinc-600 transition hover:bg-red-500/10 hover:text-red-600 dark:text-zinc-400 dark:hover:text-red-400"
                onClick={() => void logout()}
              >
                Log out
              </button>
            </span>
          </>
        )}
      </nav>
    </header>
  );
}
