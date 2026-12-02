"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { useAuth } from "@/components/auth-provider";
import { buttonClass, ErrorText, Field, inputClass } from "@/components/ui";
import { safeNext } from "@/lib/redirect";

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const { login, register } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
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

  return (
    <form onSubmit={submit} className="card mx-auto mt-10 flex w-full max-w-sm flex-col gap-4 p-6">
      <h1 className="text-2xl font-semibold">{isLogin ? "Sign in" : "Create your account"}</h1>
      {!isLogin && (
        <Field label="Full name (optional)">
          <input name="full_name" autoComplete="name" maxLength={120} className={inputClass} />
        </Field>
      )}
      <Field label="Email">
        <input name="email" type="email" required autoComplete="email" className={inputClass} />
      </Field>
      <Field label={isLogin ? "Password" : "Password (min. 10 characters)"}>
        <input
          name="password"
          type="password"
          required
          minLength={isLogin ? undefined : 10}
          maxLength={128}
          autoComplete={isLogin ? "current-password" : "new-password"}
          className={inputClass}
        />
      </Field>
      <ErrorText message={error} />
      <button className={buttonClass} disabled={busy}>
        {busy ? "Please wait…" : isLogin ? "Sign in" : "Create account"}
      </button>
      <p className="text-sm text-zinc-600 dark:text-zinc-400">
        {isLogin ? "New here? " : "Already have an account? "}
        <Link href={otherHref} className="underline">
          {isLogin ? "Create an account" : "Sign in"}
        </Link>
      </p>
    </form>
  );
}
