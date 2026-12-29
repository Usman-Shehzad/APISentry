"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { useAuth } from "@/components/auth-provider";
import { AuthLayout } from "@/components/auth-layout";
import { Logo } from "@/components/logo";
import { useOrg } from "@/components/org-provider";
import { roleAtLeast } from "@/lib/api";
import { RoleBadge } from "@/components/ui";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { IconAction } from "@/components/icon-action";
import { cn } from "@/lib/utils";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  ArrowLeftIcon,
  BellIcon,
  BugIcon,
  HistoryIcon,
  CloseIcon,
  CollapseIcon,
  CollapseSidebarIcon,
  ExpandIcon,
  ExpandSidebarIcon,
  HomeIcon,
  LogoutIcon,
  MenuIcon,
  ShieldIcon,
  FileTextIcon,
  ServerIcon,
  UserIcon,
  UsersIcon,
} from "@/components/icons";

const NAV = [
  { href: "/", label: "Overview", icon: HomeIcon, exact: true },
  { href: "/apis", label: "API Inventory", icon: ServerIcon },
  { href: "/findings", label: "Findings", icon: BugIcon },
  { href: "/coverage", label: "OWASP Coverage", icon: ShieldIcon },
  { href: "/reports", label: "Reports", icon: FileTextIcon },
  { href: "/notifications", label: "Notifications", icon: BellIcon, minRole: "admin" as const },
  { href: "/audit", label: "Audit Log", icon: HistoryIcon, minRole: "admin" as const },
];

/** One sidebar link; icon-only (with a tooltip) when the sidebar is collapsed. */
function NavItem({
  href,
  label,
  icon: Icon,
  active,
  collapsed,
  onNavigate,
}: {
  href: string;
  label: string;
  icon: (p: { className?: string }) => ReactNode;
  active: boolean;
  collapsed: boolean;
  onNavigate: () => void;
}) {
  const link = (
    <Link
      href={href}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      className={cn(
        "relative flex items-center gap-3 rounded-xl py-2.5 text-sm transition",
        collapsed ? "justify-center px-0" : "px-3",
        active ? "bg-brand/12 font-medium text-brand dark:text-indigo-300" : "text-muted-foreground hover:bg-muted hover:text-foreground",
      )}
    >
      {active && <span className="absolute inset-y-2 left-0 w-1 rounded-full bg-brand" />}
      <Icon className="size-5 shrink-0" />
      {!collapsed && label}
    </Link>
  );
  if (!collapsed) return link;
  return (
    <Tooltip>
      <TooltipTrigger asChild>{link}</TooltipTrigger>
      <TooltipContent side="right">{label}</TooltipContent>
    </Tooltip>
  );
}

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
        {NAV.filter((n) => !n.minRole || (current && roleAtLeast(current.role, n.minRole))).map(({ href, label, icon, exact }) => (
          <NavItem
            key={href}
            href={href}
            label={label}
            icon={icon}
            collapsed={collapsed}
            active={exact ? pathname === href : pathname === href || pathname.startsWith(`${href}/`)}
            onNavigate={onNavigate}
          />
        ))}
      </nav>

    </div>
  );
}

/** Avatar button with a dropdown (shadcn DropdownMenu): who you are, the workspace switcher, account links.
 * Lives in the top bar so it stays reachable when the sidebar is collapsed to icons. */
function ProfileMenu() {
  const { user, logout } = useAuth();
  const { orgs, current, switchOrg } = useOrg();
  if (!user) return null;
  const initial = (user.full_name || user.email || "?").charAt(0).toUpperCase();

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          aria-label="Account menu"
          className="rounded-full outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <Avatar className="size-9">
            <AvatarFallback className="bg-linear-to-br from-brand to-brand-2 text-sm font-semibold text-white">
              {initial}
            </AvatarFallback>
          </Avatar>
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-72">
        <DropdownMenuLabel className="font-normal">
          <p className="truncate text-sm font-medium text-foreground">{user.full_name || "Account"}</p>
          <p className="truncate text-xs text-muted-foreground">{user.email}</p>
          {current && (
            <p className="mt-2 flex items-center gap-2 text-xs text-muted-foreground">
              <RoleBadge role={current.role} />
              <span className="truncate">in {current.name}</span>
            </p>
          )}
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        {orgs.length > 0 && (
          <>
            <DropdownMenuGroup>
              <DropdownMenuLabel className="text-[11px] tracking-wider uppercase">Workspace</DropdownMenuLabel>
              <DropdownMenuRadioGroup
                value={String(current?.id ?? "")}
                onValueChange={(v) => Number(v) !== current?.id && switchOrg(Number(v))}
              >
                {orgs.map((o) => (
                  <DropdownMenuRadioItem key={o.id} value={String(o.id)}>
                    <span className="min-w-0 flex-1 truncate">{o.name}</span>
                    <RoleBadge role={o.role} />
                  </DropdownMenuRadioItem>
                ))}
              </DropdownMenuRadioGroup>
            </DropdownMenuGroup>
            <DropdownMenuSeparator />
          </>
        )}
        <DropdownMenuItem asChild>
          <Link href="/organization">
            <UsersIcon className="size-4" />
            Organization &amp; members
          </Link>
        </DropdownMenuItem>
        <DropdownMenuItem asChild>
          <Link href="/account">
            <UserIcon className="size-4" />
            Account &amp; activity
          </Link>
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem variant="destructive" onSelect={() => void logout()}>
          <LogoutIcon className="size-4" />
          Log out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

const PARENT_LABELS: Record<string, string> = { "/": "Overview", "/apis": "API Inventory", "/findings": "Findings" };

/** Goes up one level (e.g. an API page back to the inventory; any top-level page back to Overview). */
function BackButton() {
  const pathname = usePathname();
  if (pathname === "/") return null;
  const parent = pathname.split("/").slice(0, -1).join("/") || "/";
  return (
    <Button asChild variant="ghost" className="text-muted-foreground">
      <Link href={parent}>
        <ArrowLeftIcon className="size-4" />
        {PARENT_LABELS[parent] ?? "Back"}
      </Link>
    </Button>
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
    <IconAction label={full ? "Exit full screen" : "Full screen"} onClick={() => void toggle()} className="size-9">
      {full ? <CollapseIcon className="size-5" /> : <ExpandIcon className="size-5" />}
    </IconAction>
  );
}

/** Collapse / expand control at the bottom of the sidebar. */
function SidebarToggle({ collapsed, onToggle }: { collapsed: boolean; onToggle: () => void }) {
  const label = collapsed ? "Expand sidebar" : "Collapse sidebar";
  const button = (
    <Button variant="ghost" onClick={onToggle} aria-label={label} className={cn("h-10 w-full text-muted-foreground", collapsed ? "justify-center px-0" : "justify-start gap-3 px-3")}>
      {collapsed ? <ExpandSidebarIcon className="size-5" /> : <CollapseSidebarIcon className="size-5" />}
      {!collapsed && "Collapse"}
    </Button>
  );
  if (!collapsed) return button;
  return (
    <Tooltip>
      <TooltipTrigger asChild>{button}</TooltipTrigger>
      <TooltipContent side="right">{label}</TooltipContent>
    </Tooltip>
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
        <div className="border-t p-3">
          <SidebarToggle collapsed={sidebar.collapsed} onToggle={sidebar.toggle} />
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
          <Button variant="ghost" size="icon" className="lg:hidden" aria-label={open ? "Close menu" : "Open menu"} onClick={() => setOpen((o) => !o)}>
            {open ? <CloseIcon className="size-5" /> : <MenuIcon className="size-5" />}
          </Button>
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
