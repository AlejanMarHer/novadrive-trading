"use client";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import type { Session } from "@supabase/supabase-js";
import { getSupabase } from "./supabase";

export type AuthState = "loading" | "signed_out" | "needs_mfa" | "ready";

const Ctx = createContext<{ state: AuthState; session: Session | null; refresh: () => Promise<void> }>({
  state: "loading",
  session: null,
  refresh: async () => {},
});

async function evaluate(): Promise<{ state: AuthState; session: Session | null }> {
  const sb = getSupabase();
  const { data } = await sb.auth.getSession();
  if (!data.session) return { state: "signed_out", session: null };
  const { data: aal } = await sb.auth.mfa.getAuthenticatorAssuranceLevel();
  // MFA obligatorio: sin nivel aal2 no se muestra nada de la app.
  if (aal?.currentLevel !== "aal2") return { state: "needs_mfa", session: data.session };
  return { state: "ready", session: data.session };
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [value, setValue] = useState<{ state: AuthState; session: Session | null }>({ state: "loading", session: null });

  const refresh = async () => setValue(await evaluate());

  useEffect(() => {
    refresh();
    const { data } = getSupabase().auth.onAuthStateChange(() => {
      refresh();
    });
    return () => data.subscription.unsubscribe();
  }, []);

  return <Ctx.Provider value={{ ...value, refresh }}>{children}</Ctx.Provider>;
}

export const useAuth = () => useContext(Ctx);

export async function signOut() {
  await getSupabase().auth.signOut();
  if (typeof window !== "undefined") {
    sessionStorage.clear();
    window.location.href = "/login";
  }
}
