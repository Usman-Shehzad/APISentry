import Link from "next/link";

/** Radar-in-hexagon mark: a sentry scanning for anything that moves. */
export function LogoMark({ className = "size-5" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      className={className}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      <path d="M12 2.8 20 7.4v9.2L12 21.2 4 16.6V7.4L12 2.8Z" />
      <circle cx="12" cy="12" r="4.2" opacity=".75" />
      <path d="M12 12 16.6 7.4" />
      <circle cx="12" cy="12" r="1.35" fill="currentColor" stroke="none" />
    </svg>
  );
}

export function LogoTile({ size = "size-9", icon = "size-5" }: { size?: string; icon?: string }) {
  return (
    <span
      className={`${size} grid shrink-0 place-items-center rounded-xl bg-linear-to-br from-accent to-accent-2 text-white shadow-lg shadow-indigo-500/30`}
    >
      <LogoMark className={icon} />
    </span>
  );
}

export function Wordmark({ onDark = false }: { onDark?: boolean }) {
  return (
    <span className="tracking-tight">
      API
      <span
        className={`bg-linear-to-r bg-clip-text text-transparent ${
          onDark ? "from-indigo-300 to-cyan-300" : "from-accent to-accent-2"
        }`}
      >
        Sentry
      </span>
    </span>
  );
}

export function Logo({ className = "", iconOnly = false }: { className?: string; iconOnly?: boolean }) {
  return (
    <Link
      href="/"
      title={iconOnly ? "APISentry" : undefined}
      className={`group flex items-center gap-2.5 text-lg font-semibold ${className}`}
    >
      <span className="transition group-hover:scale-105">
        <LogoTile />
      </span>
      {!iconOnly && <Wordmark />}
    </Link>
  );
}
