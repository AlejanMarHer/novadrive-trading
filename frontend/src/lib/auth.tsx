"use client";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import type { Session } from "@supabase/supabase-js";
import { forgetActivity, markActivity, sessionIsIdle } from "./idle";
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
  if (!data.session) {
    forgetActivity();
    return { state: "signed_out", session: null };
  }
  if (sessionIsIdle()) {
    await sb.auth.signOut({ scope: "local" });
    forgetActivity();
    return { state: "signed_out", session: null };
  }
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

  // Cierre por inactividad: se anota cuándo se usó la app por última vez y se revisa al volver y cada medio minuto.
  const signedIn = value.state === "ready" || value.state === "needs_mfa";
  useEffect(() => {
    if (!signedIn) return;
    let last = Date.now();
    markActivity();
    const check = () => {
      if (!document.hidden && sessionIsIdle()) refresh();
    };
    const used = () => {
      if (Date.now() - last < 15_000) return;
      if (sessionIsIdle()) return check(); // tocar la pantalla después de mucho tiempo no revive la sesión
      last = Date.now();
      markActivity();
    };
    const events = ["pointerdown", "keydown", "scroll"] as const;
    events.forEach((e) => window.addEventListener(e, used, { passive: true }));
    document.addEventListener("visibilitychange", check);
    const timer = setInterval(check, 30_000);
    return () => {
      events.forEach((e) => window.removeEventListener(e, used));
      document.removeEventListener("visibilitychange", check);
      clearInterval(timer);
    };
  }, [signedIn]);

  return <Ctx.Provider value={{ ...value, refresh }}>{children}</Ctx.Provider>;
}

export const useAuth = () => useContext(Ctx);

export async function signOut() {
  const { error } = await getSupabase().auth.signOut();
  if (error) await getSupabase().auth.signOut({ scope: "local" }); // sin conexión: al menos se cierra aquí
  forgetActivity();
  if (typeof window !== "undefined") {
    sessionStorage.clear();
    window.location.href = "/login";
  }
}
