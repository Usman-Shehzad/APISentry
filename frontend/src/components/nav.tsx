import Link from "next/link";

export function Nav() {
  return (
    <header className="border-b border-zinc-200 dark:border-zinc-800">
      <nav className="mx-auto flex max-w-5xl items-center gap-6 px-6 py-4 text-sm">
        <Link href="/" className="text-base font-semibold">
          API Sentinel
        </Link>
        <Link href="/apis" className="text-zinc-600 hover:text-foreground dark:text-zinc-400">
          API Inventory
        </Link>
        <Link href="/findings" className="text-zinc-600 hover:text-foreground dark:text-zinc-400">
          Findings
        </Link>
      </nav>
    </header>
  );
}
