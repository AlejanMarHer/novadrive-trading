"use client";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { ApiError, post, useApi } from "@/lib/api";
import type { Lesson } from "@/lib/types";
import { Term } from "./Term";
import { Badge, Button, Card, ErrorBox, Loading, Notice } from "./ui";

type Result = { completed: boolean; results: { key: string; correct: boolean; explanation: string }[] };

function LessonView({ l, next, illustrative, onDone, go }: { l: Lesson; next?: Lesson; illustrative: boolean; onDone: () => void; go: (key: string | null) => void }) {
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  async function check() {
    setBusy(true);
    setError(null);
    try {
      const r = await post<Result>(`/lessons/${l.key}/answers`, { answers });
      setResult(r);
      if (r.completed) onDone();
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card title={l.title}>
      <div className="space-y-3 text-slate-800">
        {l.paragraphs.map((p) => <p key={p}>{p}</p>)}
        <Notice tone="teal">
          <strong className="block">Con números</strong>
          {l.example}
          {illustrative && <span className="mt-1 block text-xs">Algunas cifras son de ejemplo porque falta registrar algún dato tuyo.</span>}
        </Notice>
        <p className="flex flex-wrap gap-3 text-sm">{l.glossary.map((k) => <Term key={k} k={k} />)}</p>
        <h3 className="border-t border-slate-100 pt-3 font-semibold">Para comprobar que quedó claro</h3>
        {l.quiz.map((q) => {
          const r = result?.results.find((x) => x.key === q.key);
          return (
            <fieldset key={q.key} className="space-y-2">
              <legend className="mb-1 font-medium">{q.text}</legend>
              {q.options.map((o) => (
                <label key={o.key} className={`flex min-h-11 cursor-pointer items-center gap-3 rounded-xl border px-3 py-2 text-sm ${answers[q.key] === o.key ? "border-teal-600 bg-teal-50" : "border-slate-200"}`}>
                  <input type="radio" name={q.key} className="h-4 w-4 accent-teal-700" checked={answers[q.key] === o.key} onChange={() => { setAnswers({ ...answers, [q.key]: o.key }); setResult(null); }} />
                  {o.text}
                </label>
              ))}
              {r && <Notice tone={r.correct ? "teal" : "amber"}>{r.correct ? "¡Correcto! " : "Todavía no. "}{r.explanation}</Notice>}
            </fieldset>
          );
        })}
        <ErrorBox error={error} />
        <div className="flex flex-wrap items-center gap-2" role="status">
          {result?.completed ? (
            <>
              <Badge tone="green">Lección completada</Badge>
              {next && <Button onClick={() => go(next.key)}>Seguir con «{next.title}»</Button>}
            </>
          ) : (
            <Button disabled={busy || l.quiz.some((q) => !answers[q.key])} onClick={check}>{result ? "Revisar otra vez" : "Revisar mis respuestas"}</Button>
          )}
          <Button variant="secondary" onClick={() => go(null)}>Ver todas las lecciones</Button>
        </div>
      </div>
    </Card>
  );
}

/** Ruta de aprendizaje: lecciones cortas con ejemplos calculados sobre los montos de la persona. */
export function Lessons() {
  const q = useApi<{ lessons: Lesson[]; done: number; illustrative: boolean }>("/lessons");
  const router = useRouter();
  const open = useSearchParams().get("leccion");
  if (!q.data) return q.error ? <ErrorBox error={q.error} onRetry={q.reload} /> : <Loading />;
  const { lessons, done, illustrative } = q.data;
  const i = lessons.findIndex((l) => l.key === open);
  const go = (key: string | null) => router.push(key ? `/aprender?leccion=${key}` : "/aprender");
  if (i >= 0) return <LessonView key={open} l={lessons[i]} next={lessons[i + 1]} illustrative={illustrative} onDone={q.reload} go={go} />;
  return (
    <section className="space-y-3" aria-labelledby="ruta">
      <div>
        <h2 id="ruta" className="text-base font-semibold text-slate-800">Tu ruta de aprendizaje</h2>
        <p className="text-sm text-slate-600">{done} de {lessons.length} lecciones completadas. Cada una toma unos 5 minutos.</p>
      </div>
      <ol className="grid gap-3 lg:grid-cols-2">
        {lessons.map((l, n) => (
          <li key={l.key}>
            <button onClick={() => go(l.key)} className="h-full w-full rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-sm hover:bg-slate-50">
              <span className="flex flex-wrap items-center justify-between gap-2"><span className="font-medium">{n + 1}. {l.title}</span>{l.completed_at && <Badge tone="green">Completada</Badge>}</span>
              <span className="mt-1 block text-sm text-slate-600">{l.summary}</span>
              {l.unlocks && !l.completed_at && <span className="mt-1 block text-xs text-slate-500">{l.unlocks}</span>}
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
}
