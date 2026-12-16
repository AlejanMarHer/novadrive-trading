"use client";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { DiagnosticResultView } from "@/components/DiagnosticResult";
import { DebtsEditor, GoalsEditor } from "@/components/Editors";
import { Term } from "@/components/Term";
import { Button, Card, ErrorBox, Field, Loading, Money, MoneyInput, Notice, Select, TextInput } from "@/components/ui";
import { ApiError, post, useApi } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { PROFILE_LABELS, type Diagnostic, type DiagnosticInputs, type Me, type Questionnaire, type QuestionnaireResult } from "@/lib/types";

const STEPS = ["Empecemos", "Ingresos", "Gastos", "Fondo y ahorros", "Deudas", "Gastos próximos", "Objetivos", "Riesgo", "Resultado"];
const STEP_BY_NAME: Record<string, number> = { riesgo: 7, resultado: 8 };
const DRAFT_KEY = "diagnostico-borrador";

type Draft = Omit<DiagnosticInputs, "income_monthly_net" | "essential_expenses_monthly" | "emergency_fund_current" | "available_savings"> & {
  income_monthly_net: number | null;
  essential_expenses_monthly: number | null;
  emergency_fund_current: number | null;
  available_savings: number | null;
};

const EMPTY: Draft = {
  income_monthly_net: null,
  income_stability: "fijo",
  essential_expenses_monthly: null,
  emergency_fund_current: null,
  emergency_fund_location: "",
  available_savings: null,
  upcoming_expenses: [],
};

function Wizard() {
  const params = useSearchParams();
  const router = useRouter();
  const me = useApi<Me>("/me");
  const latest = useApi<Diagnostic | null>("/diagnostics/latest");
  const [step, setStep] = useState<number>(STEP_BY_NAME[params.get("paso") ?? ""] ?? 0);
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [loadedDraft, setLoadedDraft] = useState(false);
  const [result, setResult] = useState<Diagnostic | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);

  // Prellenar con el borrador de esta sesión o con el último diagnóstico.
  useEffect(() => {
    if (loadedDraft || latest.loading) return;
    const saved = typeof window !== "undefined" ? sessionStorage.getItem(DRAFT_KEY) : null;
    if (saved) setDraft(JSON.parse(saved));
    else if (latest.data) setDraft({ ...EMPTY, ...latest.data.inputs, emergency_fund_location: latest.data.inputs.emergency_fund_location ?? "" });
    setLoadedDraft(true);
  }, [latest.loading, latest.data, loadedDraft]);

  useEffect(() => {
    if (loadedDraft) sessionStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
  }, [draft, loadedDraft]);

  useEffect(() => {
    window.scrollTo({ top: 0 });
  }, [step]);

  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setDraft((d) => ({ ...d, [k]: v }));
  const months = me.data?.profile.emergency_months ?? 6;
  const advanced = me.data?.profile.detail_mode === "avanzado";

  async function calculate() {
    setBusy(true);
    setError(null);
    try {
      const d = await post<Diagnostic>("/diagnostics", {
        ...draft,
        income_monthly_net: draft.income_monthly_net ?? 0,
        essential_expenses_monthly: draft.essential_expenses_monthly ?? 0,
        emergency_fund_current: draft.emergency_fund_current ?? 0,
        available_savings: draft.available_savings ?? 0,
        emergency_fund_location: draft.emergency_fund_location || null,
      });
      setResult(d);
      sessionStorage.removeItem(DRAFT_KEY);
      setStep(8);
      router.replace("/diagnostico?paso=resultado");
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(false);
    }
  }

  const canNext =
    (step === 1 && draft.income_monthly_net !== null) ||
    (step === 2 && draft.essential_expenses_monthly !== null) ||
    (step === 3 && draft.emergency_fund_current !== null && draft.available_savings !== null) ||
    ![1, 2, 3].includes(step);

  const shown = result ?? latest.data;

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Mi diagnóstico financiero</h1>
        <p className="text-sm text-slate-600">
          Paso {step + 1} de {STEPS.length}: {STEPS[step]}
        </p>
        <div className="mt-2 flex gap-1" aria-hidden>
          {STEPS.map((s, i) => (
            <div key={s} className={`h-1.5 flex-1 rounded-full ${i <= step ? "bg-teal-600" : "bg-slate-200"}`} />
          ))}
        </div>
      </div>

      {step === 0 && (
        <Card title="Antes de invertir, conozcamos tu base">
          <div className="space-y-3 text-sm text-slate-700">
            <p>Te haremos preguntas sencillas sobre tus ingresos, gastos, ahorros, deudas y objetivos. Toma entre 5 y 10 minutos.</p>
            <p>
              Con eso calcularemos cuánto dinero puedes invertir de verdad (sin poner en riesgo tu tranquilidad) y cuál es tu
              siguiente paso. Si la base aún no está lista, lo más sensato será construirla primero, y eso está bien.
            </p>
            <p className="text-slate-500">Tus datos se guardan en tu base de datos privada y no se comparten con nadie.</p>
            {latest.data && (
              <Notice tone="teal">
                Ya tienes un diagnóstico del {formatDate(latest.data.created_at)}. Los campos vienen prellenados para que solo actualices lo que cambió.
              </Notice>
            )}
          </div>
        </Card>
      )}

      {step === 1 && (
        <Card title="¿Cuánto recibes al mes?">
          <div className="space-y-4">
            <Field label="Ingresos mensuales netos" hint="Lo que realmente llega a tu cuenta, después de descuentos de salud, pensión e impuestos.">
              <MoneyInput value={draft.income_monthly_net} onChange={(v) => set("income_monthly_net", v)} />
            </Field>
            <Field label="¿Qué tan estables son?">
              <Select value={draft.income_stability} onChange={(e) => set("income_stability", e.target.value as Draft["income_stability"])}>
                <option value="fijo">Fijos (salario con contrato)</option>
                <option value="variable">Variables (comisiones, horas extra)</option>
                <option value="independiente">Independiente (honorarios, negocio propio)</option>
              </Select>
            </Field>
          </div>
        </Card>
      )}

      {step === 2 && (
        <Card title="¿Cuánto gastas en lo esencial?">
          <Field
            label="Gastos esenciales mensuales"
            hint="Arriendo o administración, servicios, mercado, transporte, salud, educación. NO incluyas las cuotas de tus deudas: esas van en el paso 5."
          >
            <MoneyInput value={draft.essential_expenses_monthly} onChange={(v) => set("essential_expenses_monthly", v)} />
          </Field>
          {draft.essential_expenses_monthly !== null && (
            <p className="mt-3 text-sm text-slate-600">
              Tu fondo de emergencia objetivo sería de <Money value={draft.essential_expenses_monthly * months} /> ({months} meses). Puedes cambiar
              los meses en Ajustes.
            </p>
          )}
        </Card>
      )}

      {step === 3 && (
        <Card title={<Term k="fondo_emergencia">Tu fondo de emergencia y tus ahorros</Term>}>
          <div className="space-y-4">
            <Field label="¿Cuánto tienes apartado hoy para emergencias?" hint="Dinero que podrías sacar en uno o dos días sin perder.">
              <MoneyInput value={draft.emergency_fund_current} onChange={(v) => set("emergency_fund_current", v)} />
            </Field>
            <Field label="¿Dónde está guardado?" hint="Opcional. Ej.: cuenta de ahorros, fondo de liquidez.">
              <TextInput value={draft.emergency_fund_location} onChange={(e) => set("emergency_fund_location", e.target.value)} />
            </Field>
            <Field
              label="Además del fondo, ¿cuánto dinero tienes disponible y estás pensando invertir?"
              hint="No sumes el fondo de emergencia. Si no tienes más, escribe 0."
            >
              <MoneyInput value={draft.available_savings} onChange={(v) => set("available_savings", v)} />
            </Field>
          </div>
        </Card>
      )}

      {step === 4 && (
        <Card title="Tus deudas">
          <p className="mb-3 text-sm text-slate-600">
            Registra tarjetas, créditos o préstamos. Compararemos en pesos lo que te cuestan frente a lo que rendiría invertir.
          </p>
          <DebtsEditor />
        </Card>
      )}

      {step === 5 && (
        <Card title="Gastos grandes en los próximos 12 meses">
          <p className="mb-3 text-sm text-slate-600">
            Matrículas, un viaje, arreglos de la casa… El dinero que necesitarás en menos de un año no debe ir a inversiones que suben y bajan.
          </p>
          <UpcomingEditor value={draft.upcoming_expenses} onChange={(v) => set("upcoming_expenses", v)} />
        </Card>
      )}

      {step === 6 && (
        <Card title="Tus objetivos">
          <p className="mb-3 text-sm text-slate-600">
            ¿Para qué quieres el dinero y para cuándo? El <Term k="horizonte">horizonte</Term> de cada objetivo decide qué tipo de producto tiene sentido.
          </p>
          <GoalsEditor />
        </Card>
      )}

      {step === 7 && <RiskStep />}

      {step === 8 &&
        (busy ? (
          <Loading text="Calculando tu diagnóstico…" />
        ) : shown ? (
          <DiagnosticResultView d={shown} advanced={advanced} />
        ) : (
          <Card title="Tu resultado">
            <p className="text-sm text-slate-700">Aún no has calculado tu diagnóstico. Revisa los pasos y pulsa «Calcular».</p>
          </Card>
        ))}

      <ErrorBox error={error} />

      <div className="flex flex-wrap items-center justify-between gap-3">
        {step > 0 ? (
          <Button variant="secondary" onClick={() => setStep(step - 1)}>
            Atrás
          </Button>
        ) : (
          <span />
        )}
        {step < 7 && (
          <Button onClick={() => setStep(step + 1)} disabled={!canNext}>
            {step === 0 ? "Comenzar" : "Siguiente"}
          </Button>
        )}
        {step === 7 && (
          <Button onClick={calculate} disabled={busy || draft.income_monthly_net === null || draft.essential_expenses_monthly === null}>
            Calcular mi diagnóstico
          </Button>
        )}
        {step === 8 && (
          <Button variant="secondary" onClick={() => setStep(1)}>
            Actualizar mis datos
          </Button>
        )}
      </div>
    </div>
  );
}

function UpcomingEditor({ value, onChange }: { value: DiagnosticInputs["upcoming_expenses"]; onChange: (v: DiagnosticInputs["upcoming_expenses"]) => void }) {
  const [desc, setDesc] = useState("");
  const [amount, setAmount] = useState<number | null>(null);
  const [date, setDate] = useState("");
  return (
    <div className="space-y-3">
      {value.length === 0 && <p className="text-sm text-slate-600">Sin gastos grandes previstos.</p>}
      {value.map((e, i) => (
        <div key={i} className="flex items-center justify-between rounded-xl border border-slate-200 p-3 text-sm">
          <span>
            <strong>{e.description}</strong> · <Money value={e.amount} /> · {formatDate(e.date)}
          </span>
          <Button variant="danger" onClick={() => onChange(value.filter((_, j) => j !== i))}>
            Quitar
          </Button>
        </div>
      ))}
      <div className="grid gap-3 rounded-xl bg-slate-50 p-3 sm:grid-cols-3">
        <Field label="¿Qué es?">
          <TextInput value={desc} onChange={(e) => setDesc(e.target.value)} placeholder="Ej.: Matrícula" />
        </Field>
        <Field label="Monto">
          <MoneyInput value={amount} onChange={setAmount} />
        </Field>
        <Field label="Fecha aproximada">
          <TextInput type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        </Field>
        <div className="sm:col-span-3">
          <Button
            variant="secondary"
            disabled={!desc || !amount || !date}
            onClick={() => {
              onChange([...value, { description: desc, amount: amount!, date }]);
              setDesc("");
              setAmount(null);
              setDate("");
            }}
          >
            Agregar gasto
          </Button>
        </div>
      </div>
    </div>
  );
}

function RiskStep() {
  const q = useApi<Questionnaire>("/questionnaire");
  const last = useApi<QuestionnaireResult | null>("/questionnaire/latest");
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [redo, setRedo] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  if (q.loading || last.loading) return <Loading />;
  if (last.data && !redo) {
    return (
      <Card title="Tu relación con el riesgo">
        <p className="text-sm text-slate-700">
          Según tus respuestas del {formatDate(last.data.created_at)}, tu perfil es <strong>{PROFILE_LABELS[last.data.profile]}</strong>:{" "}
          {last.data.profile_description}
        </p>
        <p className="mt-2 text-sm text-slate-700">
          Perfil que usará la app: <strong>{PROFILE_LABELS[last.data.effective_profile]}</strong>{" "}
          <Term k="perfil_riesgo">(¿por qué?)</Term>
        </p>
        <Button variant="ghost" className="mt-2" onClick={() => setRedo(true)}>
          Responder de nuevo
        </Button>
      </Card>
    );
  }
  const questions = q.data?.questions ?? [];
  const complete = questions.every((x) => answers[x.id]);

  return (
    <Card title={q.data?.title}>
      <p className="mb-4 text-sm text-slate-600">{q.data?.intro}</p>
      <div className="space-y-5">
        {questions.map((x, i) => (
          <fieldset key={x.id}>
            <legend className="mb-2 text-sm font-medium text-slate-800">
              {i + 1}. {x.text}
            </legend>
            <div className="space-y-2">
              {x.options.map((o) => (
                <label
                  key={o.id}
                  className={`flex min-h-11 cursor-pointer items-center gap-3 rounded-xl border p-3 text-sm ${answers[x.id] === o.id ? "border-teal-600 bg-teal-50" : "border-slate-200"}`}
                >
                  <input type="radio" name={x.id} checked={answers[x.id] === o.id} onChange={() => setAnswers({ ...answers, [x.id]: o.id })} />
                  {o.text}
                </label>
              ))}
            </div>
          </fieldset>
        ))}
      </div>
      <ErrorBox error={error} />
      <Button
        className="mt-4"
        disabled={!complete || busy}
        onClick={async () => {
          setBusy(true);
          try {
            await post("/questionnaire", { answers });
            setRedo(false);
            await last.reload();
          } catch (e) {
            setError(e as ApiError);
          } finally {
            setBusy(false);
          }
        }}
      >
        Guardar respuestas
      </Button>
    </Card>
  );
}

export default function Page() {
  return (
    <AppShell>
      <Suspense fallback={<Loading />}>
        <Wizard />
      </Suspense>
    </AppShell>
  );
}
