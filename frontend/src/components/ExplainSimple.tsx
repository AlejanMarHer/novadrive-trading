"use client";
import { useState } from "react";
import { ApiError, post } from "@/lib/api";
import type { Explained } from "@/lib/types";
import { Badge, Button, ErrorBox } from "./ui";

/** «Explícamelo simple»: el texto lo redacta la IA (o una plantilla) y siempre se muestran los datos de donde salió. */
export function ExplainSimple({ kind, refId }: { kind: "diagnostico" | "activo" | "guia"; refId?: string }) {
  const [data, setData] = useState<Explained | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  async function ask() {
    setBusy(true);
    setError(null);
    try {
      setData(await post<Explained>("/explain", { kind, ref: refId ?? null }));
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(false);
    }
  }

  if (!data)
    return (
      <div className="space-y-2">
        <Button variant="secondary" onClick={ask} disabled={busy}>
          {busy ? "Preparando la explicación…" : "Explícamelo simple"}
        </Button>
        <ErrorBox error={error} />
      </div>
    );
  return (
    <section className="rounded-2xl border border-teal-200 bg-teal-50/60 p-4" aria-label="Explicación simple" aria-live="polite">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold text-teal-950">Explicado simple</h3>
        <Badge tone="teal">{data.by === "ia" ? "Redactado con IA, cifras revisadas" : "Explicación fija"}</Badge>
      </div>
      <p className="mt-2 text-slate-800">{data.content.resumen}</p>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-slate-800">
        {data.content.puntos.map((p) => (
          <li key={p}>{p}</li>
        ))}
      </ul>
      <p className="mt-2 text-slate-800">
        <strong>Ten en cuenta: </strong>
        {data.content.ojo}
      </p>
      {data.note && <p className="mt-2 text-xs text-slate-600">{data.note}</p>}
      <details className="mt-3 text-sm text-slate-700" open={data.by === "ia"}>
        <summary className="min-h-8 cursor-pointer text-teal-900">Datos que usó la explicación</summary>
        <ul className="mt-1 list-disc space-y-1 pl-5">
          {data.facts.map((f) => (
            <li key={f}>{f}</li>
          ))}
        </ul>
      </details>
    </section>
  );
}
