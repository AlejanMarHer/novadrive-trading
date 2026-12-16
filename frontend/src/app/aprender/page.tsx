"use client";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { Card, Loading, Notice, TextInput } from "@/components/ui";
import { useApi } from "@/lib/api";
import type { GlossaryTerm } from "@/lib/types";

const norm = (s: string) => s.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase();

function Learn() {
  const g = useApi<{ terms: GlossaryTerm[] }>("/glossary");
  const [q, setQ] = useState("");

  useEffect(() => {
    if (g.data && window.location.hash) document.getElementById(window.location.hash.slice(1))?.scrollIntoView();
  }, [g.data]);

  const terms = (g.data?.terms ?? []).filter((t) => !q || norm(t.term + " " + t.short).includes(norm(q)));
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">Aprender</h1>
      <Notice tone="teal">
        La ruta de lecciones cortas (fondo de emergencia, interés compuesto, inflación, CDT, fondos, ETF, riesgo, criptoactivos y fraudes)
        llega en la Fase 3. Por ahora tienes el glosario completo.
      </Notice>
      <TextInput placeholder="Buscar un término (ej.: CDT, inflación)" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Buscar en el glosario" />
      {g.loading && <Loading />}
      <div className="space-y-3">
        {terms.map((t) => (
          <Card key={t.key} id={t.key} title={t.term}>
            <p className="font-medium text-slate-800">{t.short}</p>
            <p className="mt-2 text-sm text-slate-700">{t.body}</p>
            <p className="mt-2 rounded-lg bg-slate-50 p-2 text-sm text-slate-700">
              <span className="font-medium">Ejemplo: </span>
              {t.example}
            </p>
          </Card>
        ))}
      </div>
    </div>
  );
}

export default function Page() {
  return (
    <AppShell>
      <Learn />
    </AppShell>
  );
}
