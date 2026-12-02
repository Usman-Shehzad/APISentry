import Link from "next/link";
import type { ReactNode } from "react";
import { LockIcon } from "@/components/icons";
import { LogoTile, Wordmark } from "@/components/logo";
import { Radar } from "@/components/radar";

export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="auth-dark grid min-h-screen bg-[#060816] text-white lg:grid-cols-[1.15fr_1fr]">
      {/* Radar side: only the radar, as large as the panel allows */}
      <aside className="relative isolate hidden items-center justify-center overflow-hidden p-8 lg:flex">
        <div aria-hidden className="absolute inset-0 -z-10">
          <div className="animate-aurora absolute -top-40 -left-40 size-[36rem] rounded-full bg-indigo-600/35 blur-[130px]" />
          <div
            className="animate-aurora absolute -right-32 bottom-0 size-[30rem] rounded-full bg-cyan-500/20 blur-[130px]"
            style={{ animationDelay: "-9s", animationDuration: "24s" }}
          />
          <div className="absolute inset-0 opacity-[0.10] [background-image:linear-gradient(white_1px,transparent_1px),linear-gradient(90deg,white_1px,transparent_1px)] [background-size:52px_52px] [mask-image:radial-gradient(ellipse_at_50%_50%,black,transparent_75%)]" />
        </div>
        <div className="animate-fade-up flex w-full flex-col items-center gap-5" style={{ animationDelay: "0.1s" }}>
          <Radar />
          <p className="max-w-sm text-center text-xs leading-relaxed text-zinc-500">
            Maps your API attack surface and flags risks as they appear, on the APIs you are authorized to test.
          </p>
        </div>
      </aside>

      {/* Form side: logo and name above the form */}
      <main className="relative flex flex-col justify-center border-white/10 bg-[#080b1c] px-6 py-10 sm:px-12 lg:border-l">
        <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden lg:hidden">
          <div className="animate-aurora absolute -top-32 -left-24 size-[22rem] rounded-full bg-indigo-600/30 blur-[100px]" />
          <div className="absolute -right-24 bottom-0 size-[18rem] rounded-full bg-cyan-500/15 blur-[100px]" />
        </div>
        <div className="relative mx-auto w-full max-w-sm">
          <Link href="/" className="animate-fade-up mb-3 flex items-center justify-center gap-3 text-2xl font-semibold">
            <LogoTile size="size-11" icon="size-6" />
            <Wordmark onDark />
          </Link>
          {children}
          <div className="animate-fade-up mt-8 flex items-center justify-center gap-2 text-center text-xs text-indigo-200/50" style={{ animationDelay: "0.7s" }}>
            <LockIcon className="size-4 shrink-0" />
            Use only on systems you own or are explicitly authorized to test.
          </div>
        </div>
      </main>
    </div>
  );
}
