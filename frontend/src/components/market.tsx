"use client";
import type { ReactNode } from "react";
import { formatDate } from "@/lib/format";
import type { Freshness, GuideCheck, Source } from "@/lib/types";
import { Badge } from "./ui";

const FRESH: Record<Freshness, { label: string; tone: "green" | "amber" | "rose" | "slate" }> = {
  vigente: { label: "Vigente", tone: "green" },
  desactualizada: { label: "Desactualizada", tone: "amber" },
  no_disponible: { label: "No disponible", tone: "rose" },
  manual: { label: "Cargada a mano", tone: "slate" },
};

export function FreshBadge({ status }: { status: Freshness }) {
  return <Badge tone={FRESH[status].tone}>{FRESH[status].label}</Badge>;
}

/** Estado de una fuente. Recién instalada todavía no se ha consultado: eso no es una falla. */
export function SourceBadge({ source }: { source: Source }) {
  if (source.key === "banrep") return <Badge>Se carga a mano</Badge>;
  if (!source.last_success_at && !source.last_error) return <Badge>Esperando primera consulta</Badge>;
  return <FreshBadge status={source.status} />;
}

/** Fuente y fecha: ningún dato de mercado se muestra sin esto. */
export function SourceLine({ source, url, asOf, prefix = "Fuente" }: { source?: string | null; url?: string | null; asOf?: string | null; prefix?: string }) {
  if (!source) return null;
  return (
    <p className="text-xs text-slate-500">
      {prefix}:{" "}
      {url ? (
        <a href={url} target="_blank" rel="noreferrer noopener" className="underline">
          {source}
        </a>
      ) : (
        source
      )}
      {asOf && <> · dato del {formatDate(asOf)}</>}
    </p>
  );
}

const LEVEL = {
  ok: { icon: "✓", cls: "bg-emerald-100 text-emerald-800", label: "Bien" },
  aviso: { icon: "!", cls: "bg-amber-100 text-amber-900", label: "Aviso" },
  bloquea: { icon: "✕", cls: "bg-rose-100 text-rose-800", label: "Detiene la guía" },
};

export function CheckRow({ level, children }: { level: GuideCheck["level"]; children: ReactNode }) {
  const l = LEVEL[level];
  return (
    <li className="flex gap-3 text-sm text-slate-800">
      <span className={`mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs font-bold ${l.cls}`} role="img" aria-label={l.label}>
        {l.icon}
      </span>
      <span>{children}</span>
    </li>
  );
}
