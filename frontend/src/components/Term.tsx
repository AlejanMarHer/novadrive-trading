"use client";
// Tooltip "¿Qué significa?" que toma la definición del glosario del backend.
import Link from "next/link";
import { createContext, useContext, useId, useState, type ReactNode } from "react";
import type { GlossaryTerm } from "@/lib/types";

export const GlossaryCtx = createContext<Record<string, GlossaryTerm>>({});

export function Term({ k, children }: { k: string; children?: ReactNode }) {
  const glossary = useContext(GlossaryCtx);
  const [open, setOpen] = useState(false);
  const id = useId();
  const t = glossary[k];
  return (
    <span className="relative inline-flex items-center gap-1">
      {children ?? t?.term ?? k}
      <button
        type="button"
        aria-label={`¿Qué significa ${t?.term ?? k}?`}
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
        className="inline-flex h-5 w-5 items-center justify-center rounded-full border border-teal-300 text-[11px] font-bold text-teal-800 hover:bg-teal-50"
      >
        ?
      </button>
      {open && (
        <span
          id={id}
          role="tooltip"
          className="absolute left-0 top-7 z-30 w-72 rounded-xl border border-slate-200 bg-white p-3 text-left text-sm font-normal text-slate-700 shadow-lg"
        >
          <strong className="block text-slate-900">{t?.term ?? k}</strong>
          {t ? t.short : "Definición no disponible."}
          {t && (
            <Link href={`/aprender#${k}`} className="mt-2 block text-teal-800 underline">
              Ver en el glosario
            </Link>
          )}
        </span>
      )}
    </span>
  );
}
