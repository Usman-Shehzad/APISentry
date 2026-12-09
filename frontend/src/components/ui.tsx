import type { ReactNode } from "react";

export const inputClass = "input";

export const buttonClass = "btn";

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1 text-sm">
      <span className="text-zinc-600 dark:text-zinc-400">{label}</span>
      {children}
    </label>
  );
}

export function ErrorText({ message }: { message: string | null }) {
  return message ? (
    <p role="alert" className="text-sm text-red-600 dark:text-red-400">
      {message}
    </p>
  ) : null;
}

const tones = {
  critical: "bg-red-600 text-white",
  high: "bg-orange-100 text-orange-800 dark:bg-orange-900/40 dark:text-orange-300",
  medium: "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300",
  info: "bg-zinc-200 text-zinc-700 dark:bg-zinc-700 dark:text-zinc-200",
  low: "bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-300",
  green: "bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-300",
  red: "bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300",
  gray: "bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300",
};

export function Badge({ tone, children }: { tone: keyof typeof tones; children: ReactNode }) {
  return <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${tones[tone]}`}>{children}</span>;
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
        {description && <p className="mt-1 text-sm text-zinc-500">{description}</p>}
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
    <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium capitalize ${roleTones[role] ?? roleTones.viewer}`}>
      {role}
    </span>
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
    <span
      className={`inline-block min-w-16 rounded-md px-2 py-0.5 text-center font-mono text-[11px] font-semibold ${
        methodTones[method] ?? "bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300"
      }`}
    >
      {method}
    </span>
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
    <section className={`card overflow-hidden ${danger ? "border-red-500/30!" : ""}`}>
      <header className="flex items-start justify-between gap-3 border-b border-zinc-200 px-5 py-4 dark:border-zinc-800">
        <div>
          <h2 className={`font-semibold ${danger ? "text-red-500" : ""}`}>{title}</h2>
          {description && <p className="mt-0.5 text-sm text-zinc-500">{description}</p>}
        </div>
        {right}
      </header>
      <div className="p-5">{children}</div>
    </section>
  );
}
