"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { useAuth } from "@/components/auth-provider";
import { AuthLayout } from "@/components/auth-layout";
import { useOrg } from "@/components/org-provider";
import {
  BugIcon,
  CloseIcon,
  CollapseIcon,
  ExpandIcon,
  HomeIcon,
  LogoutIcon,
  MenuIcon,
  ServerIcon,
  ShieldIcon,
  UsersIcon,
} from "@/components/icons";

function Logo({ className = "" }: { className?: string }) {
  return (
    <Link href="/" className={`group flex items-center gap-2.5 text-lg font-semibold tracking-tight ${className}`}>
      <span className="grid size-9 place-items-center rounded-xl bg-linear-to-br from-accent to-accent-2 text-white shadow-lg shadow-indigo-500/30 transition group-hover:scale-105">
        <ShieldIcon className="size-5" />
      </span>
      <span>
        API<span className="bg-linear-to-r from-accent to-accent-2 bg-clip-text text-transparent">Sentry</span>
      </span>
    </Link>
  );
}

const NAV = [
  { href: "/", label: "Overview", icon: HomeIcon, exact: true },
  { href: "/apis", label: "API Inventory", icon: ServerIcon },
  { href: "/findings", label: "Findings", icon: BugIcon },
  { href: "/organization", label: "Organization", icon: UsersIcon },
];

function SidebarContent({ onNavigate }: { onNavigate: () => void }) {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const { orgs, current, switchOrg } = useOrg();
  const initial = (user?.full_name || user?.email || "?").charAt(0).toUpperCase();

  return (
    <div className="flex h-full flex-col gap-6 p-4">
      <Logo className="px-2 pt-1" />

      <label className="flex flex-col gap-1.5 px-1 text-xs font-medium uppercase tracking-wider text-zinc-500">
        Workspace
        <select
          aria-label="Organization"
          value={current?.id ?? ""}
          onChange={(e) => switchOrg(Number(e.target.value))}
          className="input text-sm font-normal normal-case tracking-normal text-foreground"
        >
          {orgs.map((o) => (
            <option key={o.id} value={o.id}>
              {o.name}
            </option>
          ))}
        </select>
      </label>

      <nav className="flex flex-col gap-1">
        {NAV.map(({ href, label, icon: Icon, exact }) => {
          const active = exact ? pathname === href : pathname === href || pathname.startsWith(`${href}/`);
          return (
            <Link
              key={href}
              href={href}
              onClick={onNavigate}
              aria-current={active ? "page" : undefined}
              className={`group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition ${
                active
                  ? "bg-accent/12 font-medium text-accent dark:text-indigo-300"
                  : "text-zinc-600 hover:bg-zinc-100 hover:text-foreground dark:text-zinc-400 dark:hover:bg-zinc-800/60"
              }`}
            >
              {active && <span className="absolute inset-y-2 left-0 w-1 rounded-full bg-accent" />}
              <Icon className="size-5 shrink-0" />
              {label}
            </Link>
          );
        })}
      </nav>

      <div className="mt-auto flex flex-col gap-2 border-t border-zinc-200 pt-4 dark:border-zinc-800">
        <Link
          href="/account"
          onClick={onNavigate}
          className="flex items-center gap-3 rounded-xl p-2 transition hover:bg-zinc-100 dark:hover:bg-zinc-800/60"
        >
          <span className="grid size-9 shrink-0 place-items-center rounded-full bg-linear-to-br from-accent to-accent-2 text-sm font-semibold text-white">
            {initial}
          </span>
          <span className="min-w-0 text-sm leading-tight">
            <span className="block truncate font-medium">{user?.full_name || "Account"}</span>
            <span className="block truncate text-xs text-zinc-500">{user?.email}</span>
          </span>
        </Link>
        <button
          onClick={() => void logout()}
          className="flex items-center gap-3 rounded-xl px-3 py-2 text-sm text-zinc-600 transition hover:bg-red-500/10 hover:text-red-600 dark:text-zinc-400 dark:hover:text-red-400"
        >
          <LogoutIcon className="size-5" />
          Log out
        </button>
      </div>
    </div>
  );
}

function FullscreenButton() {
  const [full, setFull] = useState(false);
  useEffect(() => {
    const sync = () => setFull(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", sync);
    return () => document.removeEventListener("fullscreenchange", sync);
  }, []);

  async function toggle() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen();
    } catch {
      /* the browser refused (e.g. not triggered by a user gesture) */
    }
  }

  return (
    <button
      onClick={() => void toggle()}
      aria-label={full ? "Exit full screen" : "Enter full screen"}
      title={full ? "Exit full screen" : "Full screen"}
      className="grid size-9 place-items-center rounded-xl text-zinc-600 transition hover:bg-zinc-100 hover:text-foreground dark:text-zinc-400 dark:hover:bg-zinc-800/60"
    >
      {full ? <CollapseIcon className="size-5" /> : <ExpandIcon className="size-5" />}
    </button>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const [open, setOpen] = useState(false);

  if (status === "loading") return <div className="grid min-h-screen place-items-center">{children}</div>;
  if (status !== "authenticated") return <AuthLayout>{children}</AuthLayout>;

  return (
    <div className="min-h-screen">
      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-20 hidden w-64 border-r border-zinc-200 bg-surface/80 backdrop-blur-md lg:block dark:border-zinc-800">
        <SidebarContent onNavigate={() => {}} />
      </aside>

      {/* Mobile drawer */}
      <div className={`fixed inset-0 z-30 lg:hidden ${open ? "" : "pointer-events-none"}`}>
        <div
          onClick={() => setOpen(false)}
          className={`absolute inset-0 bg-black/50 transition-opacity ${open ? "opacity-100" : "opacity-0"}`}
        />
        <aside
          className={`absolute inset-y-0 left-0 w-72 max-w-[85vw] border-r border-zinc-200 bg-surface transition-transform dark:border-zinc-800 ${
            open ? "translate-x-0" : "-translate-x-full"
          }`}
        >
          <SidebarContent onNavigate={() => setOpen(false)} />
        </aside>
      </div>

      <div className="flex min-h-screen flex-col lg:pl-64">
        <header className="sticky top-0 z-10 flex items-center gap-2 border-b border-zinc-200/70 bg-background/70 px-4 py-2.5 backdrop-blur-md sm:px-8 dark:border-zinc-800/70">
          <button
            onClick={() => setOpen((o) => !o)}
            aria-label={open ? "Close menu" : "Open menu"}
            className="grid size-9 place-items-center rounded-xl text-zinc-600 hover:bg-zinc-100 lg:hidden dark:text-zinc-400 dark:hover:bg-zinc-800/60"
          >
            {open ? <CloseIcon className="size-5" /> : <MenuIcon className="size-5" />}
          </button>
          <div className="lg:hidden">
            <Logo className="text-base" />
          </div>
          <div className="ml-auto flex items-center gap-1">
            <FullscreenButton />
          </div>
        </header>
        <main className="w-full flex-1 px-4 py-6 sm:px-8 sm:py-8">{children}</main>
      </div>
    </div>
  );
}
