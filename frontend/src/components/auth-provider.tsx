"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, refreshSession, type TokenResponse, type User } from "@/lib/api";
import { setAccessToken, setSessionExpiredHandler } from "@/lib/session";

type Status = "loading" | "authenticated" | "anonymous";

interface AuthContext {
  user: User | null;
  status: Status;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName?: string) => Promise<void>;
  logout: () => Promise<void>;
}

const Ctx = createContext<AuthContext | null>(null);

export function useAuth(): AuthContext {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [status, setStatus] = useState<Status>("loading");

  const accept = useCallback((tokens: TokenResponse) => {
    setAccessToken(tokens.access_token);
    setUser(tokens.user);
    setStatus("authenticated");
  }, []);

  const clear = useCallback(() => {
    setAccessToken(null);
    setUser(null);
    setStatus("anonymous");
  }, []);

  // Restore the session after a page load using the httpOnly refresh cookie.
  useEffect(() => {
    let cancelled = false;
    void refreshSession().then((tokens) => {
      if (cancelled) return;
      if (tokens) accept(tokens);
      else clear();
    });
    return () => {
      cancelled = true;
    };
  }, [accept, clear]);

  useEffect(() => {
    setSessionExpiredHandler(clear);
    return () => setSessionExpiredHandler(null);
  }, [clear]);

  const value = useMemo<AuthContext>(
    () => ({
      user,
      status,
      login: async (email, password) => accept(await api.login(email, password)),
      register: async (email, password, fullName) => accept(await api.register(email, password, fullName)),
      logout: async () => {
        try {
          await api.logout();
        } finally {
          clear();
        }
      },
    }),
    [user, status, accept, clear],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
