"use client";

import { useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import { buttonClass, ErrorText, Field, inputClass } from "@/components/ui";

export function AccountForm() {
  const { user, logout } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await api.changePassword(String(f.get("current")), String(f.get("next")));
      // The server signed out every session; sign in again with the new password.
      await logout();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not change password");
      setBusy(false);
    }
  }

  return (
    <div className="flex max-w-sm flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold">Account</h1>
        <p className="text-sm text-zinc-600 dark:text-zinc-400">{user?.email}</p>
      </div>
      <form onSubmit={submit} className="flex flex-col gap-3">
        <h2 className="font-medium">Change password</h2>
        <Field label="Current password">
          <input name="current" type="password" required autoComplete="current-password" className={inputClass} />
        </Field>
        <Field label="New password (min. 10 characters)">
          <input name="next" type="password" required minLength={10} maxLength={128} autoComplete="new-password" className={inputClass} />
        </Field>
        <ErrorText message={error} />
        <button className={buttonClass} disabled={busy}>
          Change password
        </button>
        <p className="text-xs text-zinc-500">You will be signed out of all devices.</p>
      </form>
    </div>
  );
}
