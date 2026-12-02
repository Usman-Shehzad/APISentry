import type { ReactNode } from "react";
import { ShieldIcon } from "@/components/icons";

/** Floating "API activity" chips that drift behind the sign-in card (decorative). */
const CHIPS = [
  { text: "GET /v1/users/{id}", status: "200", tone: "text-emerald-300", pos: "left-[6%] top-[14%]", dur: "9s", delay: "0s" },
  { text: "POST /auth/login", status: "401", tone: "text-amber-300", pos: "right-[7%] top-[20%]", dur: "11s", delay: "-3s" },
  { text: "BOLA suspected", status: "high", tone: "text-rose-300", pos: "left-[9%] bottom-[22%]", dur: "10s", delay: "-5s" },
  { text: "JWT alg=none", status: "rejected", tone: "text-sky-300", pos: "right-[8%] bottom-[16%]", dur: "12s", delay: "-2s" },
  { text: "GET /v1/orders", status: "403", tone: "text-violet-300", pos: "left-[34%] top-[6%]", dur: "13s", delay: "-7s" },
];

export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="auth-dark relative isolate flex min-h-screen flex-col items-center justify-center overflow-hidden bg-[#060816] px-5 py-10 text-white">
      {/* Aurora blobs */}
      <div aria-hidden className="pointer-events-none absolute inset-0 -z-10">
        <div className="animate-aurora absolute -top-40 -left-32 size-[34rem] rounded-full bg-indigo-600/40 blur-[120px]" />
        <div
          className="animate-aurora absolute -right-40 top-1/4 size-[32rem] rounded-full bg-violet-600/35 blur-[120px]"
          style={{ animationDelay: "-6s", animationDuration: "22s" }}
        />
        <div
          className="animate-aurora absolute -bottom-48 left-1/3 size-[30rem] rounded-full bg-cyan-500/25 blur-[120px]"
          style={{ animationDelay: "-11s", animationDuration: "26s" }}
        />
        {/* Grid that fades toward the edges */}
        <div className="absolute inset-0 opacity-[0.12] [background-image:linear-gradient(white_1px,transparent_1px),linear-gradient(90deg,white_1px,transparent_1px)] [background-size:56px_56px] [mask-image:radial-gradient(ellipse_at_center,black,transparent_70%)]" />
      </div>

      {/* Drifting chips (large screens only) */}
      <div aria-hidden className="pointer-events-none absolute inset-0 -z-10 hidden md:block">
        {CHIPS.map((c) => (
          <div
            key={c.text}
            className={`animate-float absolute ${c.pos} flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3.5 py-1.5 font-mono text-xs text-white/70 backdrop-blur-md`}
            style={{ animationDuration: c.dur, animationDelay: c.delay }}
          >
            <span className={`size-1.5 rounded-full bg-current ${c.tone}`} />
            {c.text}
            <span className={c.tone}>{c.status}</span>
          </div>
        ))}
      </div>

      <div className="flex w-full max-w-md flex-col items-center gap-8">
        <div className="animate-fade-up flex flex-col items-center gap-4 text-center">
          <div className="relative">
            <span className="animate-ring absolute inset-0 rounded-2xl bg-indigo-500/60" />
            <span className="relative grid size-14 place-items-center rounded-2xl bg-linear-to-br from-indigo-500 to-violet-500 shadow-2xl shadow-indigo-500/40 ring-1 ring-white/25">
              <ShieldIcon className="size-8" />
            </span>
          </div>
          <div>
            <div className="text-2xl font-semibold tracking-tight">
              API<span className="bg-linear-to-r from-indigo-300 to-violet-300 bg-clip-text text-transparent">Sentry</span>
            </div>
            <p className="mt-1 text-sm text-indigo-200/70">API security testing, with proof.</p>
          </div>
        </div>

        <div
          className="animate-fade-up w-full rounded-3xl border border-white/10 bg-white/[0.06] p-7 shadow-2xl shadow-black/40 ring-1 ring-white/5 backdrop-blur-2xl sm:p-8"
          style={{ animationDelay: "0.12s" }}
        >
          {children}
        </div>

        <p className="animate-fade-up text-center text-xs text-indigo-200/50" style={{ animationDelay: "0.3s" }}>
          Use only on systems you own or are explicitly authorized to test.
        </p>
      </div>
    </div>
  );
}
