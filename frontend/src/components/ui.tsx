import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { Badge as BadgeBase } from "@/components/ui/badge";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";


export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <Label className="text-muted-foreground">{label}</Label>
      {children}
    </div>
  );
}

export function ErrorText({ message }: { message: string | null }) {
  return message ? (
    <p role="alert" className="text-sm text-destructive">
      {message}
    </p>
  ) : null;
}

const tones = {
  critical: "bg-red-600 text-white dark:bg-red-600",
  high: "bg-orange-100 text-orange-800 dark:bg-orange-500/15 dark:text-orange-300",
  medium: "bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300",
  info: "bg-zinc-200 text-zinc-700 dark:bg-zinc-700/60 dark:text-zinc-200",
  low: "bg-blue-100 text-blue-800 dark:bg-blue-500/15 dark:text-blue-300",
  green: "bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300",
  red: "bg-red-100 text-red-800 dark:bg-red-500/15 dark:text-red-300",
  gray: "bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300",
};

/** A colored status pill (shadcn Badge with our severity/status tones). */
export function Badge({ tone, children, className }: { tone: keyof typeof tones; children: ReactNode; className?: string }) {
  return (
    <BadgeBase variant="secondary" className={cn("h-5 px-2.5", tones[tone], className)}>
      {children}
    </BadgeBase>
  );
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}

const roleTones: Record<string, string> = {
  owner: "bg-violet-100 text-violet-800 dark:bg-violet-500/20 dark:text-violet-300",
  admin: "bg-indigo-100 text-indigo-800 dark:bg-indigo-500/20 dark:text-indigo-300",
  analyst: "bg-emerald-100 text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-300",
  viewer: "bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300",
};

/** Organization role as a colored pill. */
export function RoleBadge({ role }: { role: string }) {
  return (
    <BadgeBase variant="secondary" className={cn("h-5 px-2.5 capitalize", roleTones[role] ?? roleTones.viewer)}>
      {role}
    </BadgeBase>
  );
}

const statusTones = { open: "medium", confirmed: "red", false_positive: "gray", fixed: "green" } as const;

/** Finding triage status as a colored pill. */
export function StatusBadge({ status }: { status: keyof typeof statusTones }) {
  return <Badge tone={statusTones[status]}>{status.replace("_", " ")}</Badge>;
}

const methodTones: Record<string, string> = {
  GET: "bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300",
  POST: "bg-sky-100 text-sky-800 dark:bg-sky-500/15 dark:text-sky-300",
  PUT: "bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300",
  PATCH: "bg-violet-100 text-violet-800 dark:bg-violet-500/15 dark:text-violet-300",
  DELETE: "bg-rose-100 text-rose-800 dark:bg-rose-500/15 dark:text-rose-300",
};

/** HTTP method as a fixed-width colored tag. */
export function MethodBadge({ method }: { method: string }) {
  return (
    <BadgeBase
      variant="secondary"
      className={cn(
        "min-w-16 rounded-md px-2 font-mono text-[11px] font-semibold",
        methodTones[method] ?? "bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300",
      )}
    >
      {method}
    </BadgeBase>
  );
}

/** A titled card with a header strip; the standard container for a page section. */
export function Section({
  title,
  description,
  right,
  danger = false,
  children,
}: {
  title: string;
  description?: string;
  right?: ReactNode;
  danger?: boolean;
  children: ReactNode;
}) {
  return (
    <Card className={cn("gap-0 py-0", danger && "ring-destructive/40")}>
      <CardHeader className="border-b px-5 py-4">
        <CardTitle className={cn("text-base font-semibold", danger && "text-destructive")}>{title}</CardTitle>
        {description && <CardDescription>{description}</CardDescription>}
        {right && <CardAction>{right}</CardAction>}
      </CardHeader>
      <CardContent className="p-5">{children}</CardContent>
    </Card>
  );
}

/** Shared table styling so every table in the app has the same header and cell spacing. */
export const thClass = "h-11 px-4 text-xs font-medium tracking-wider text-muted-foreground uppercase";
export const tdClass = "px-4 py-3";

/** Card that frames a table (no padding, clips the corners). */
export function TableCard({ children }: { children: ReactNode }) {
  return <Card className="gap-0 overflow-hidden py-0 shadow-sm">{children}</Card>;
}
