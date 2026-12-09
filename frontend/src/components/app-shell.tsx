"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { useAuth } from "@/components/auth-provider";
import { AuthLayout } from "@/components/auth-layout";
import { Logo } from "@/components/logo";
import { useOrg } from "@/components/org-provider";
import { roleAtLeast } from "@/lib/api";
import { RoleBadge } from "@/components/ui";
import {
  ArrowLeftIcon,
  BugIcon,
  CheckIcon,
  HistoryIcon,
  CloseIcon,
  CollapseIcon,
  CollapseSidebarIcon,
  ExpandIcon,
  ExpandSidebarIcon,
  HomeIcon,
  LogoutIcon,
  MenuIcon,
  ServerIcon,
  UserIcon,
  UsersIcon,
} from "@/components/icons";

const NAV = [
  { href: "/", label: "Overview", icon: HomeIcon, exact: true },
  { href: "/apis", label: "API Inventory", icon: ServerIcon },
  { href: "/findings", label: "Findings", icon: BugIcon },
  { href: "/audit", label: "Audit Log", icon: HistoryIcon, minRole: "admin" as const },
];

function SidebarContent({
  onNavigate,
  collapsed = false,
}: {
  onNavigate: () => void;
  collapsed?: boolean;
}) {
  const pathname = usePathname();
  const { current } = useOrg();

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-6 overflow-y-auto p-4">
      <Logo className={`pt-1 ${collapsed ? "justify-center px-0" : "px-2"}`} iconOnly={collapsed} />

      <nav className="flex flex-col gap-1">
        {NAV.filter((n) => !n.minRole || (current && roleAtLeast(current.role, n.minRole))).map(({ href, label, icon: Icon, exact }) => {
          const active = exact ? pathname === href : pathname === href || pathname.startsWith(`${href}/`);
          return (
            <Link
              key={href}
              href={href}
              onClick={onNavigate}
              title={collapsed ? label : undefined}
              aria-current={active ? "page" : undefined}
              className={`group relative flex items-center gap-3 rounded-xl py-2.5 text-sm transition ${
                collapsed ? "justify-center px-0" : "px-3"
              } ${
                active
                  ? "bg-accent/12 font-medium text-accent dark:text-indigo-300"
                  : "text-zinc-600 hover:bg-zinc-100 hover:text-foreground dark:text-zinc-400 dark:hover:bg-zinc-800/60"
              }`}
            >
              {active && <span className="absolute inset-y-2 left-0 w-1 rounded-full bg-accent" />}
              <Icon className="size-5 shrink-0" />
              {!collapsed && label}
            </Link>
          );
        })}
      </nav>

    </div>
  );
}

/** Avatar + name/e-mail + sign-out, as a dropdown. Lives in the top bar, not the sidebar, so it
 * stays reachable even when the sidebar is collapsed to icons. */
function ProfileMenu() {
  const { user, logout } = useAuth();
  const { orgs, current, switchOrg } = useOrg();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const initial = (user?.full_name || user?.email || "?").charAt(0).toUpperCase();

  useEffect(() => {
    if (!open) return;
    const onPointer = (e: PointerEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  if (!user) return null;
  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="Account menu"
        title="Account"
        className="grid size-9 place-items-center rounded-full bg-linear-to-br from-accent to-accent-2 text-sm font-semibold text-white shadow-sm ring-2 ring-transparent transition hover:ring-accent/40 aria-expanded:ring-accent/60"
      >
        {initial}
      </button>
      {open && (
        <div
          role="menu"
          className="absolute top-full right-0 z-30 mt-2 w-64 overflow-hidden rounded-xl border border-zinc-200 bg-surface py-1 text-sm shadow-lg dark:border-zinc-800"
        >
          <div className="border-b border-zinc-200 px-3 py-2 dark:border-zinc-800">
            <p className="truncate font-medium">{user.full_name || "Account"}</p>
            <p className="truncate text-xs text-zinc-500">{user.email}</p>
            {current && (
              <p className="mt-2 flex items-center gap-2 text-xs text-zinc-500">
                <RoleBadge role={current.role} />
                <span className="truncate">in {current.name}</span>
              </p>
            )}
          </div>
          {orgs.length > 0 && (
            <div className="border-b border-zinc-200 py-1 dark:border-zinc-800">
              <p className="px-3 pt-1.5 pb-1 text-[11px] font-medium tracking-wider text-zinc-500 uppercase">Workspace</p>
              <div className="max-h-44 overflow-y-auto">
                {orgs.map((o) => (
                  <button
                    key={o.id}
                    role="menuitemradio"
                    aria-checked={o.id === current?.id}
                    onClick={() => {
                      setOpen(false);
                      if (o.id !== current?.id) switchOrg(o.id);
                    }}
                    className="flex w-full items-center gap-2.5 px-3 py-1.5 text-left transition hover:bg-zinc-100 dark:hover:bg-zinc-800/60"
                  >
                    <span className="grid size-5 shrink-0 place-items-center text-accent">
                      {o.id === current?.id && <CheckIcon className="size-4" />}
                    </span>
                    <span className="min-w-0 flex-1 truncate">{o.name}</span>
                    <RoleBadge role={o.role} />
                  </button>
                ))}
              </div>
            </div>
          )}
          <Link
            href="/organization"
            role="menuitem"
            onClick={() => setOpen(false)}
            className="flex items-center gap-2.5 px-3 py-2 transition hover:bg-zinc-100 dark:hover:bg-zinc-800/60"
          >
            <UsersIcon className="size-4 text-zinc-500" />
            Organization & members
          </Link>
          <Link
            href="/account"
            role="menuitem"
            onClick={() => setOpen(false)}
            className="flex items-center gap-2.5 px-3 py-2 transition hover:bg-zinc-100 dark:hover:bg-zinc-800/60"
          >
            <UserIcon className="size-4 text-zinc-500" />
            Account & activity
          </Link>
          <button
            role="menuitem"
            onClick={() => void logout()}
            className="flex w-full items-center gap-2.5 px-3 py-2 text-left text-red-600 transition hover:bg-red-500/10 dark:text-red-400"
          >
            <LogoutIcon className="size-4" />
            Log out
          </button>
        </div>
      )}
    </div>
  );
}

const PARENT_LABELS: Record<string, string> = { "/": "Overview", "/apis": "API Inventory", "/findings": "Findings" };

/** Goes up one level (e.g. an API page back to the inventory; any top-level page back to Overview). */
function BackButton() {
  const pathname = usePathname();
  if (pathname === "/") return null;
  const parent = pathname.split("/").slice(0, -1).join("/") || "/";
  return (
    <Link
      href={parent}
      className="flex items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-sm text-zinc-600 transition hover:bg-zinc-100 hover:text-foreground dark:text-zinc-400 dark:hover:bg-zinc-800/60"
    >
      <ArrowLeftIcon className="size-4" />
      <span>{PARENT_LABELS[parent] ?? "Back"}</span>
    </Link>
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

const SIDEBAR_KEY = "apisentry:sidebar-collapsed";

function useSidebarCollapsed() {
  // Lazy init (not an effect): this shell only ever renders client-side, after sign-in, so there is
  // no server-rendered markup to hydrate against here.
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem(SIDEBAR_KEY) === "1";
    } catch {
      return false; // private browsing / blocked storage: default to expanded
    }
  });

  const toggle = () => {
    setCollapsed((c) => {
      const next = !c;
      try {
        localStorage.setItem(SIDEBAR_KEY, next ? "1" : "0");
      } catch {
        /* nothing to persist to; the toggle still works for this page view */
      }
      return next;
    });
  };

  return { collapsed, toggle };
}

export function AppShell({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const [open, setOpen] = useState(false);
  const sidebar = useSidebarCollapsed();

  if (status === "loading") return <div className="grid min-h-screen place-items-center">{children}</div>;
  if (status !== "authenticated") return <AuthLayout>{children}</AuthLayout>;

  return (
    <div className="min-h-screen">
      {/* Desktop sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-20 hidden border-r border-zinc-200 bg-surface/80 backdrop-blur-md transition-[width] duration-200 lg:flex lg:flex-col dark:border-zinc-800 ${
          sidebar.collapsed ? "w-18" : "w-64"
        }`}
      >
        <SidebarContent onNavigate={() => {}} collapsed={sidebar.collapsed} />
        {/* Collapse / expand lives at the bottom of the sidebar */}
        <div className="border-t border-zinc-200 p-3 dark:border-zinc-800">
          <button
            onClick={sidebar.toggle}
            aria-label={sidebar.collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={sidebar.collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className={`flex w-full items-center gap-3 rounded-xl py-2.5 text-sm text-zinc-600 transition hover:bg-zinc-100 hover:text-foreground dark:text-zinc-400 dark:hover:bg-zinc-800/60 ${
              sidebar.collapsed ? "justify-center px-0" : "px-3"
            }`}
          >
            {sidebar.collapsed ? <ExpandSidebarIcon className="size-5" /> : <CollapseSidebarIcon className="size-5" />}
            {!sidebar.collapsed && "Collapse"}
          </button>
        </div>
      </aside>

      {/* Mobile drawer */}
      <div className={`fixed inset-0 z-30 lg:hidden ${open ? "" : "pointer-events-none"}`}>
        <div
          onClick={() => setOpen(false)}
          className={`absolute inset-0 bg-black/50 transition-opacity ${open ? "opacity-100" : "opacity-0"}`}
        />
        <aside
          className={`absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col border-r border-zinc-200 bg-surface transition-transform dark:border-zinc-800 ${
            open ? "translate-x-0" : "-translate-x-full"
          }`}
        >
          <SidebarContent onNavigate={() => setOpen(false)} />
        </aside>
      </div>

      <div className={`flex min-h-screen flex-col transition-[padding] duration-200 ${sidebar.collapsed ? "lg:pl-18" : "lg:pl-64"}`}>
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
          <BackButton />
          <div className="ml-auto flex items-center gap-2">
            <FullscreenButton />
            <ProfileMenu />
          </div>
        </header>
        <main className="w-full flex-1 px-4 py-6 sm:px-8 sm:py-8">{children}</main>
      </div>
    </div>
  );
}
