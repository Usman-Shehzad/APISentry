import type { ReactNode } from "react";
import { LockIcon } from "@/components/icons";
import { Logo, LogoTile, Wordmark } from "@/components/logo";
import { Radar } from "@/components/radar";

export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="auth-dark grid min-h-screen bg-[#060816] text-white lg:grid-cols-[1.15fr_1fr]">
      {/* Brand side */}
      <aside className="relative isolate hidden flex-col justify-between overflow-hidden p-12 lg:flex">
        <div aria-hidden className="absolute inset-0 -z-10">
          <div className="animate-aurora absolute -top-40 -left-40 size-[36rem] rounded-full bg-indigo-600/35 blur-[130px]" />
          <div
            className="animate-aurora absolute -right-32 bottom-0 size-[30rem] rounded-full bg-cyan-500/20 blur-[130px]"
            style={{ animationDelay: "-9s", animationDuration: "24s" }}
          />
          <div className="absolute inset-0 opacity-[0.10] [background-image:linear-gradient(white_1px,transparent_1px),linear-gradient(90deg,white_1px,transparent_1px)] [background-size:52px_52px] [mask-image:radial-gradient(ellipse_at_40%_40%,black,transparent_72%)]" />
        </div>

        <div className="animate-fade-up flex items-center gap-3 text-xl font-semibold">
          <LogoTile size="size-10" icon="size-6" />
          <Wordmark onDark />
        </div>

        <div className="my-auto flex flex-col items-center gap-10">
        <div className="animate-fade-up flex w-full justify-center" style={{ animationDelay: "0.1s" }}>
          <Radar />
        </div>

        <div className="animate-fade-up max-w-lg self-start" style={{ animationDelay: "0.2s" }}>
          <h2 className="text-4xl leading-[1.1] font-semibold tracking-tight">
            See every endpoint.
            <br />
            <span className="bg-linear-to-r from-indigo-300 via-violet-300 to-cyan-300 bg-clip-text text-transparent">
              Prove every risk.
            </span>
          </h2>
          <p className="mt-4 text-indigo-200/70">
            Inventory your APIs, test only what you are authorized to test, and keep the request and response
            evidence behind every finding.
          </p>
        </div>
        </div>
      </aside>

      {/* Form side */}
      <main className="relative flex flex-col justify-center border-white/10 bg-[#080b1c] px-6 py-10 sm:px-12 lg:border-l">
        <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden lg:hidden">
          <div className="animate-aurora absolute -top-32 -left-24 size-[22rem] rounded-full bg-indigo-600/30 blur-[100px]" />
          <div className="absolute -right-24 bottom-0 size-[18rem] rounded-full bg-cyan-500/15 blur-[100px]" />
        </div>
        <div className="relative mx-auto w-full max-w-sm">
          <div className="mb-10 lg:hidden">
            <Logo />
          </div>
          {children}
          <div className="animate-fade-up mt-10 flex items-center gap-2 text-xs text-indigo-200/50" style={{ animationDelay: "0.7s" }}>
            <LockIcon className="size-4 shrink-0" />
            Use only on systems you own or are explicitly authorized to test.
          </div>
        </div>
      </main>
    </div>
  );
}
