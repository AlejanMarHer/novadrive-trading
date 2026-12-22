"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { onWaking, useApi } from "@/lib/api";
import { signOut, useAuth } from "@/lib/auth";
import { supabaseConfigured } from "@/lib/supabase";
import type { GlossaryTerm } from "@/lib/types";
import { GlossaryCtx } from "./Term";
import { Loading, Notice } from "./ui";

export const DISCLAIMER =
  "Esta herramienta es de apoyo personal para tomar decisiones informadas. No es asesoría financiera profesional ni reemplaza a un asesor certificado. La decisión final y su ejecución son del usuario. Las rentabilidades pasadas no garantizan rentabilidades futuras.";

const NAV: { href: string; label: string; short?: string; icon: string; header?: boolean }[] = [
  { href: "/", label: "Inicio", icon: "⌂" },
  { href: "/diagnostico", label: "Diagnóstico", icon: "◎" },
  { href: "/renta-fija", label: "Renta fija", icon: "％" },
  { href: "/oportunidades", label: "Oportunidades", short: "Explorar", icon: "◇" },
  { href: "/portafolio", label: "Portafolio", icon: "▦" },
  { href: "/aprender", label: "Aprender", icon: "✎" },
  { href: "/configuracion", label: "Ajustes", icon: "⚙", header: true }, // en móvil va arriba: abajo solo caben seis
];

export function Disclaimer() {
  return <p className="text-[11px] leading-snug text-slate-500">{DISCLAIMER}</p>;
}

function WakingBanner() {
  const [waking, setWaking] = useState(false);
  useEffect(() => {
    const off = onWaking(setWaking);
    return () => {
      off();
    };
  }, []);
  if (!waking) return null;
  return (
    <div className="bg-amber-100 px-4 py-2 text-center text-sm text-amber-900" role="status">
      El servidor está arrancando. Puede tardar unos segundos…
    </div>
  );
}

/** Envuelve todas las páginas privadas: exige sesión con MFA, muestra navegación y el aviso permanente. */
export function AppShell({ children }: { children: ReactNode }) {
  const { state } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (state === "signed_out") router.replace("/login");
    if (state === "needs_mfa") router.replace("/mfa");
  }, [state, router]);

  if (!supabaseConfigured() && process.env.NODE_ENV === "production") {
    return <div className="p-6">Falta configurar NEXT_PUBLIC_SUPABASE_URL y NEXT_PUBLIC_SUPABASE_ANON_KEY.</div>;
  }
  if (state !== "ready") {
    return (
      <div className="mx-auto max-w-md p-6">
        <Loading text="Verificando tu sesión…" />
      </div>
    );
  }
  return <ReadyShell pathname={pathname}>{children}</ReadyShell>;
}

function ReadyShell({ children, pathname }: { children: ReactNode; pathname: string }) {
  const glossary = useApi<{ terms: GlossaryTerm[] }>("/glossary");
  const alerts = useApi<{ unread: number }>("/alerts");
  const unread = alerts.data?.unread ?? 0;
  const map = useMemo(() => Object.fromEntries((glossary.data?.terms ?? []).map((t) => [t.key, t])), [glossary.data]);
  const active = (href: string) => (href === "/" ? pathname === "/" : pathname.startsWith(href) || (href === "/oportunidades" && pathname === "/laboratorio"));

  return (
    <GlossaryCtx.Provider value={map}>
      <WakingBanner />
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-1.5">
          <Link href="/" className="font-semibold text-teal-900">
            Investment Intelligence
          </Link>
          <nav className="hidden gap-0.5 lg:flex" aria-label="Principal">
            {NAV.map((n) => (
              <Link
                key={n.href}
                href={n.href}
                className={`rounded-lg px-2.5 py-2 text-sm ${active(n.href) ? "bg-teal-50 font-medium text-teal-900" : "text-slate-600 hover:bg-slate-50"}`}
              >
                {n.label}
              </Link>
            ))}
          </nav>
          <div className="flex items-center gap-1">
            <Link
              href="/alertas"
              className={`relative inline-flex min-h-11 items-center rounded-lg px-3 text-sm ${active("/alertas") ? "font-medium text-teal-900" : "text-slate-600 hover:text-slate-900"}`}
            >
              Alertas
              {unread > 0 && (
                <span className="ml-1.5 rounded-full bg-amber-200 px-1.5 text-xs font-semibold text-amber-950" aria-label={`${unread} sin leer`}>
                  {unread}
                </span>
              )}
            </Link>
            <Link href="/configuracion" aria-label="Ajustes" className={`inline-flex min-h-11 min-w-11 items-center justify-center text-lg lg:hidden ${active("/configuracion") ? "text-teal-800" : "text-slate-500"}`}>
              <span aria-hidden>⚙</span>
            </Link>
            <button onClick={signOut} className="min-h-11 px-2 text-sm text-slate-500 hover:text-slate-800">
              Salir
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 pb-20 pt-4 lg:pb-24">
        {glossary.error && glossary.error.code === "not_allowed" ? <Notice tone="amber">{glossary.error.message}</Notice> : children}
        {/* En móvil el aviso va al final de cada página para no tapar el contenido; en escritorio queda fijo abajo. */}
        <div className="mt-8 border-t border-slate-200 pt-3 lg:hidden">
          <Disclaimer />
        </div>
      </main>
      <footer className="fixed inset-x-0 bottom-0 z-20 border-t border-slate-200 bg-white">
        <div className="mx-auto hidden max-w-5xl px-4 py-2 lg:block">
          <Disclaimer />
        </div>
        <nav className="grid grid-cols-6 border-t border-slate-100 lg:hidden" aria-label="Principal móvil">
          {NAV.filter((n) => !n.header).map((n) => (
            <Link
              key={n.href}
              href={n.href}
              className={`flex flex-col items-center py-2 text-[10px] ${active(n.href) ? "font-semibold text-teal-800" : "text-slate-500"}`}
            >
              <span className="text-lg leading-none" aria-hidden>
                {n.icon}
              </span>
              {n.short ?? n.label}
            </Link>
          ))}
        </nav>
      </footer>
    </GlossaryCtx.Provider>
  );
}
