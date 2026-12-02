"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState, type FormEvent, type ReactNode } from "react";
import { useAuth } from "@/components/auth-provider";
import { ArrowRightIcon, EyeIcon, EyeOffIcon, LockIcon, MailIcon, UserIcon } from "@/components/icons";
import { safeNext } from "@/lib/redirect";

/** A labelled input with a leading icon and optional trailing control. */
function IconField({
  label,
  icon,
  trailing,
  ...input
}: {
  label: string;
  icon: ReactNode;
  trailing?: ReactNode;
} & React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className="flex flex-col gap-1.5 text-sm">
      <span>{label}</span>
      <span className="relative block">
        <span className="pointer-events-none absolute inset-y-0 left-3.5 grid place-items-center text-indigo-200/50">{icon}</span>
        <input {...input} className="input h-11 rounded-xl pr-11 pl-11" />
        {trailing && <span className="absolute inset-y-0 right-2 grid place-items-center">{trailing}</span>}
      </span>
    </label>
  );
}

function stagger(i: number) {
  return { animationDelay: `${0.25 + i * 0.07}s` };
}

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const { login, register } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [show, setShow] = useState(false);
  const isLogin = mode === "login";
  const next = safeNext(useSearchParams().get("next"));
  const otherHref = `${isLogin ? "/register" : "/login"}${next ? `?next=${encodeURIComponent(next)}` : ""}`;

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const email = String(f.get("email"));
    const password = String(f.get("password"));
    setBusy(true);
    setError(null);
    try {
      if (isLogin) await login(email, password);
      else await register(email, password, String(f.get("full_name") ?? ""));
      // AuthGate redirects to the app once the session is set.
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
      setBusy(false);
    }
  }

  let i = 0;
  return (
    <form onSubmit={submit} className="flex w-full flex-col gap-5">
      <div className="animate-fade-up text-center" style={stagger(i++)}>
        <h1 className="text-2xl font-semibold tracking-tight">{isLogin ? "Welcome back" : "Create your account"}</h1>
        <p className="mt-1 text-sm text-indigo-200/60">
          {isLogin ? "Sign in to continue to your workspace." : "Start assessing your APIs in minutes."}
        </p>
      </div>

      {!isLogin && (
        <div className="animate-fade-up" style={stagger(i++)}>
          <IconField label="Full name (optional)" icon={<UserIcon className="size-[18px]" />} name="full_name" autoComplete="name" maxLength={120} placeholder="Ada Lovelace" />
        </div>
      )}
      <div className="animate-fade-up" style={stagger(i++)}>
        <IconField label="Email" icon={<MailIcon className="size-[18px]" />} name="email" type="email" required autoComplete="email" placeholder="you@company.com" />
      </div>
      <div className="animate-fade-up" style={stagger(i++)}>
        <IconField
          label={isLogin ? "Password" : "Password (min. 10 characters)"}
          icon={<LockIcon className="size-[18px]" />}
          name="password"
          type={show ? "text" : "password"}
          required
          minLength={isLogin ? undefined : 10}
          maxLength={128}
          autoComplete={isLogin ? "current-password" : "new-password"}
          placeholder="••••••••••"
          trailing={
            <button
              type="button"
              onClick={() => setShow((s) => !s)}
              aria-label={show ? "Hide password" : "Show password"}
              className="grid size-8 place-items-center rounded-lg text-indigo-200/60 transition hover:bg-white/10 hover:text-white"
            >
              {show ? <EyeOffIcon className="size-[18px]" /> : <EyeIcon className="size-[18px]" />}
            </button>
          }
        />
      </div>

      {error && (
        <p role="alert" className="animate-fade-up rounded-xl border border-rose-400/30 bg-rose-500/10 px-3.5 py-2.5 text-sm text-rose-200">
          {error}
        </p>
      )}

      <button
        disabled={busy}
        className="animate-fade-up group relative inline-flex h-11 items-center justify-center gap-2 overflow-hidden rounded-xl bg-linear-to-r from-indigo-500 to-violet-500 text-sm font-medium text-white shadow-lg shadow-indigo-500/30 transition hover:shadow-indigo-500/50 active:scale-[0.985] disabled:opacity-70"
        style={stagger(i++)}
      >
        <span aria-hidden className="animate-shimmer absolute inset-y-0 -left-1/2 w-1/2 -skew-x-12 bg-white/25 blur-sm" />
        <span className="relative flex items-center gap-2">
          {busy ? (
            <>
              <span className="size-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />
              Please wait…
            </>
          ) : (
            <>
              {isLogin ? "Sign in" : "Create account"}
              <ArrowRightIcon className="size-4 transition group-hover:translate-x-0.5" />
            </>
          )}
        </span>
      </button>

      <p className="animate-fade-up text-center text-sm text-indigo-200/60" style={stagger(i)}>
        {isLogin ? "New here? " : "Already have an account? "}
        <Link href={otherHref} className="font-medium text-indigo-300 underline-offset-4 hover:text-white hover:underline">
          {isLogin ? "Create an account" : "Sign in"}
        </Link>
      </p>
    </form>
  );
}
