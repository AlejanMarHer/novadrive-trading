"use client";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { Lessons } from "@/components/Lessons";
import { Card, Loading, TextInput } from "@/components/ui";
import { useApi } from "@/lib/api";
import type { GlossaryTerm } from "@/lib/types";

const norm = (s: string) => s.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase();

function Learn() {
  const g = useApi<{ terms: GlossaryTerm[] }>("/glossary");
  const [q, setQ] = useState("");
  const lesson = useSearchParams().get("leccion");

  useEffect(() => {
    if (g.data && window.location.hash) document.getElementById(window.location.hash.slice(1))?.scrollIntoView();
  }, [g.data]);

  const terms = (g.data?.terms ?? []).filter((t) => !q || norm(t.term + " " + t.short).includes(norm(q)));
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">Aprender</h1>
      <Lessons />
      {!lesson && <>
      <h2 className="pt-2 text-base font-semibold text-slate-800">Glosario</h2>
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
      </>}
    </div>
  );
}

export default function Page() {
  return (
    <AppShell>
      <Suspense fallback={<Loading />}>
        <Learn />
      </Suspense>
    </AppShell>
  );
}
