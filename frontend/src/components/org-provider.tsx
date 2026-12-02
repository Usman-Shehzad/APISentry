"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, roleAtLeast, type Organization, type Role } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import { setCurrentOrgId } from "@/lib/session";

const STORAGE_KEY = "sentinel.org";

interface OrgContext {
  orgs: Organization[];
  current: Organization | null;
  ready: boolean;
  switchOrg: (id: number) => void;
  reload: (preferId?: number) => Promise<void>;
}

const Ctx = createContext<OrgContext | null>(null);

export function useOrg(): OrgContext {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useOrg must be used inside <OrgProvider>");
  return ctx;
}

/** What the signed-in user may do in the current organization (the server enforces this too). */
export function usePermissions(): { role: Role | null; canWrite: boolean; canAuthorize: boolean } {
  const { current } = useOrg();
  const role = current?.role ?? null;
  return {
    role,
    canWrite: role !== null && roleAtLeast(role, "analyst"), // inventory, imports, triage
    canAuthorize: role !== null && roleAtLeast(role, "admin"), // attest an API may be tested
  };
}

function remembered(): number | null {
  try {
    const v = Number(localStorage.getItem(STORAGE_KEY));
    return Number.isInteger(v) && v > 0 ? v : null;
  } catch {
    return null; // storage unavailable (private mode etc.): fall back to the first organization
  }
}

function remember(id: number | null) {
  try {
    if (id) localStorage.setItem(STORAGE_KEY, String(id));
    else localStorage.removeItem(STORAGE_KEY);
  } catch {
    /* non-essential convenience */
  }
}

export function OrgProvider({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const [orgs, setOrgs] = useState<Organization[]>([]);
  const [currentId, setCurrentId] = useState<number | null>(null);
  const [ready, setReady] = useState(false);

  const select = useCallback((id: number | null) => {
    setCurrentOrgId(id); // set synchronously so requests made right after use the new organization
    remember(id);
    setCurrentId(id);
  }, []);

  const reload = useCallback(
    async (preferId?: number) => {
      const list = await api.listOrgs();
      setOrgs(list);
      const wanted = preferId ?? currentId ?? remembered();
      select((list.find((o) => o.id === wanted) ?? list[0])?.id ?? null);
      setReady(true);
    },
    [currentId, select],
  );

  useEffect(() => {
    if (status === "authenticated") {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      void reload().catch(() => setReady(true));
    } else if (status === "anonymous") {
      setOrgs([]);
      select(null);
      setReady(false);
    }
    // Only re-run when the auth status changes, not when `reload` identity changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status]);

  const value = useMemo<OrgContext>(
    () => ({
      orgs,
      current: orgs.find((o) => o.id === currentId) ?? null,
      ready,
      switchOrg: select,
      reload,
    }),
    [orgs, currentId, ready, select, reload],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
