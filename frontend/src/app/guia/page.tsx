"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CheckRow, FreshBadge, SourceLine } from "@/components/market";
import { ExplainSimple } from "@/components/ExplainSimple";
import { Term } from "@/components/Term";
import { Badge, Button, Card, ErrorBox, Field, Loading, MoneyInput, Notice, PctInput, TextArea, TextInput } from "@/components/ui";
import { ApiError, post, useApi } from "@/lib/api";
import { formatCOP, formatDate, formatDateTime, formatPct, localToday, parseMoney } from "@/lib/format";
import type { Comparison, Freshness, Guide, GuideCheck, GuideStep, GuideSummary, Outcome } from "@/lib/types";

type Act = (path: string, body: unknown) => Promise<boolean>;
interface StepProps { g: Guide; c: any; act: Act; busy: boolean; done: boolean } // eslint-disable-line @typescript-eslint/no-explicit-any

function What({ c }: StepProps) {
  return (
    <div className="space-y-3 text-slate-800">
      {c.paragraphs.map((p: string) => <p key={p}>{p}</p>)}
      <Notice tone="teal">{c.analogy}</Notice>
      <p className="flex flex-wrap gap-3 text-sm">{c.glossary.map((k: string) => <Term key={k} k={k} />)}</p>
    </div>
  );
}

interface DataItem { key: string; label: string; status: Freshness; as_of: string | null; source: string | null; source_url: string | null; fix: string }

function Why({ g, c, act, busy, done }: StepProps) {
  const offers = useApi<Comparison>(!done && g.product_type === "cdt" ? `/fixed-income/offers?amount=${g.amount}` : null);
  const fresh = offers.data?.offers.find((o) => o.status === "vigente" && o.entity_name === g.subject.entity_name && o.term_days === g.subject.term_days);
  const stale = c.data.some((d: DataItem) => d.status !== "vigente");
  return (
    <div className="space-y-4">
      <ul className="list-disc space-y-1 pl-5 text-slate-800">{c.reasons.map((r: string) => <li key={r}>{r}</li>)}</ul>
      <h3 className="text-sm font-semibold text-slate-700">Datos que usamos</h3>
      <ul className="divide-y divide-slate-100">
        {c.data.map((d: DataItem) => (
          <li key={d.key} className="py-2 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2"><span>{d.label}</span><FreshBadge status={d.status} /></div>
            <SourceLine source={d.source} url={d.source_url} asOf={d.as_of} />
            {d.status !== "vigente" && !done && <p className="mt-1 text-amber-900">{d.fix}</p>}
          </li>
        ))}
      </ul>
      {!done && stale && (
        <div className="flex flex-wrap gap-2">
          {(g.product_type !== "cdt" || fresh) && (
            <Button variant="secondary" disabled={busy} onClick={() => act("refresh", { offer_id: fresh?.id ?? null })}>
              {fresh ? "Usar la oferta que registré después" : "Actualizar datos"}
            </Button>
          )}
          {g.product_type === "cripto"
            ? <Link href="/laboratorio" className="inline-flex min-h-11 items-center text-sm text-teal-800 underline">Ir al laboratorio</Link>
            : g.product_type === "etf"
            ? <Link href="/configuracion#fuentes" className="inline-flex min-h-11 items-center text-sm text-teal-800 underline">Ver las fuentes</Link>
            : <Link href="/renta-fija" className="inline-flex min-h-11 items-center text-sm text-teal-800 underline">Ir a Renta fija</Link>}
        </div>
      )}
    </div>
  );
}

function Fit({ g, c, act, busy, done }: StepProps) {
  const [amount, setAmount] = useState<number | null>(g.amount);
  return (
    <div className="space-y-4">
      <ul className="space-y-2">
        {c.checks.map((k: GuideCheck) => (
          <CheckRow key={k.code} level={k.level}>
            {k.text} {k.link && !done && <Link href={k.link} className="text-teal-800 underline">Revisar</Link>}
          </CheckRow>
        ))}
      </ul>
      {!done && (
        <div className="flex flex-wrap items-end gap-2 rounded-xl bg-slate-50 p-3">
          <div className="min-w-48 flex-1"><Field label="Cambiar el monto"><MoneyInput value={amount} onChange={setAmount} /></Field></div>
          <Button variant="secondary" disabled={busy || !amount || amount === g.amount} onClick={() => act("refresh", { amount })}>Recalcular</Button>
        </div>
      )}
    </div>
  );
}

type Scenario = Outcome & { key: string; inflation: number | null; costs?: number };
const SCENARIO: Record<string, string> = { pesimista: "Si va mal", base: "Lo esperado", optimista: "Si va bien" };

interface EtfCosts { commission: number | null; fx_spread: number | null; custody_year: number | null }

function CostsForm({ g, c, act, busy }: StepProps) {
  const [f, setF] = useState<EtfCosts>(c.costs ?? { commission: null, fx_spread: null, custody_year: null });
  const ready = f.commission !== null && f.fx_spread !== null && f.custody_year !== null;
  return (
    <div className="space-y-3 rounded-xl bg-slate-50 p-3">
      <p className="text-sm font-medium">Costos de {g.subject.entity_name}</p>
      <p className="text-sm text-slate-600">Pídelos a la entidad o búscalos en su página de tarifas. Si uno no aplica, escribe 0.</p>
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Comisión por operación" hint="Se cobra al entrar y al salir."><PctInput value={f.commission} onChange={(commission) => setF({ ...f, commission })} /></Field>
        <Field label="Cambio de moneda" hint="Cuánto se aparta de la TRM."><PctInput value={f.fx_spread} onChange={(fx_spread) => setF({ ...f, fx_spread })} /></Field>
        <Field label="Custodia al año"><PctInput value={f.custody_year} onChange={(custody_year) => setF({ ...f, custody_year })} /></Field>
      </div>
      <Button variant="secondary" disabled={busy || !ready} onClick={() => act("refresh", { costs: f })}>Calcular con estos costos</Button>
    </div>
  );
}

function Numbers(p: StepProps) {
  const { g, c, done } = p;
  const etf = g.product_type === "etf" || g.product_type === "cripto"; // los dos cambian de precio y piden costos
  return (
    <div className="space-y-4">
      {etf && !done && <CostsForm {...p} />}
      <div className="grid gap-3 sm:grid-cols-3">
        {c.scenarios.map((s: Scenario) => (
          <div key={s.key} className={`rounded-xl border p-3 text-sm ${s.key === "base" ? "border-teal-300 bg-teal-50" : "border-slate-200"}`}>
            <p className="font-medium">{etf && s.key === "base" ? "Lo normal" : SCENARIO[s.key]}</p>
            <p className="mt-1 text-xs text-slate-600">Recibirías</p>
            <p className="text-lg font-semibold tabular-nums">{formatCOP(s.final_amount)}</p>
            <dl className="mt-1 space-y-0.5 text-slate-700">
              <div className="flex justify-between"><dt>Pones</dt><dd className="tabular-nums">{formatCOP(s.capital)}</dd></div>
              <div className="flex justify-between"><dt>{etf ? "Cambio de valor" : "Rendimiento"}</dt><dd className="tabular-nums">{formatCOP(s.gross_interest)}</dd></div>
              {etf && <div className="flex justify-between"><dt>Costos</dt><dd className="tabular-nums">{s.costs ? `-${formatCOP(s.costs)}` : "$0"}</dd></div>}
              <div className="flex justify-between"><dt>{etf ? "Impuestos" : "Retención"}</dt><dd className="tabular-nums">{g.product_type === "cripto" ? "Sin contar" : s.withholding ? `-${formatCOP(s.withholding)}` : "$0"}</dd></div>
              {s.gmf > 0 && <div className="flex justify-between"><dt>4x1000</dt><dd className="tabular-nums">-{formatCOP(s.gmf)}</dd></div>}
              <div className="flex justify-between font-medium"><dt>Ganancia</dt><dd className="tabular-nums">{formatCOP(s.net_gain)}</dd></div>
              {s.real_gain !== null && (
                <div className="border-t border-slate-200 pt-1">
                  <dt className="text-xs text-slate-600">En poder de compra de hoy (inflación {formatPct(s.inflation)})</dt>
                  <dd className={`tabular-nums ${s.real_gain < 0 ? "text-rose-700" : "text-emerald-800"}`}>{s.real_gain > 0 ? "+" : ""}{formatCOP(s.real_gain)}</dd>
                </div>
              )}
            </dl>
          </div>
        ))}
      </div>
      <p className="text-sm text-slate-600">{c.assumptions}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        <Notice tone="amber"><strong className="block">Lo peor que podría pasar</strong>{c.worst}{g.product_type === "cdt" && c.worst_amount < 0 && <> Sin seguro quedarían {formatCOP(-c.worst_amount)}.</>}</Notice>
        <Notice><strong className="block">¿Cuándo puedes sacar el dinero?</strong>{c.lockup}</Notice>
      </div>
      {c.max_amount !== null && <p className="text-sm text-slate-700">Monto máximo coherente con tu diagnóstico y tus límites: <strong>{formatCOP(c.max_amount)}</strong>.</p>}
      {c.unverified_taxes.length > 0 && <p className="text-xs text-slate-500">Impuestos estimados ({formatPct(c.withholding_rate)} {etf ? "sobre la ganancia al vender" : "de retención sobre lo que ganas"}). Confírmalos con la entidad o un contador.</p>}
      <ExplainSimple kind="guia" refId={g.id} />
    </div>
  );
}

function Risks({ c }: StepProps) {
  return (
    <div className="space-y-4">
      <ul className="space-y-3">{c.risks.map((r: { title: string; text: string }) => <li key={r.title}><p className="font-medium">{r.title}</p><p className="text-slate-700">{r.text}</p></li>)}</ul>
      <Notice tone="amber">
        <strong className="block">Esto deja de ser buena idea si…</strong>
        <ul className="mt-1 list-disc space-y-1 pl-5">{c.invalidation.map((t: string) => <li key={t}>{t}</li>)}</ul>
      </Notice>
    </div>
  );
}

function Tick({ checked, onChange, children, disabled }: { checked: boolean; onChange: (v: boolean) => void; children: React.ReactNode; disabled?: boolean }) {
  return (
    <label className="flex gap-3 rounded-xl border border-slate-200 p-3 text-sm">
      <input type="checkbox" className="mt-0.5 h-5 w-5 shrink-0 accent-teal-700" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      <span>{children}</span>
    </label>
  );
}

function useTicks() {
  const [ticks, setTicks] = useState<string[]>([]);
  return { ticks, toggle: (k: string) => (v: boolean) => setTicks((t) => (v ? [...t, k] : t.filter((x) => x !== k))) };
}

function Safety({ g, c, act, busy, done }: StepProps) {
  const { ticks, toggle } = useTicks();
  return (
    <div className="space-y-4">
      <ul className="space-y-2">{c.checks.map((k: GuideCheck) => <CheckRow key={k.code} level={k.level}>{k.text}</CheckRow>)}</ul>
      <p className="text-sm">
        {g.product_type === "cripto" ? "La lista de entidades vigiladas está en la" : "Compruébalo tú también en la"} <a className="text-teal-800 underline" href={c.lookup_url} target="_blank" rel="noreferrer noopener">Superintendencia Financiera</a>. Luego marca:
      </p>
      <div className="space-y-2">
        {c.confirmations.map((x: { key: string; text: string; done: boolean }) => (
          <Tick key={x.key} checked={x.done || ticks.includes(x.key)} disabled={done} onChange={toggle(x.key)}>{x.text}</Tick>
        ))}
      </div>
      {!done && <Button disabled={busy || ticks.length < c.confirmations.length || g.blockers.length > 0} onClick={() => act("steps/6", { confirmed: ticks })}>Continuar</Button>}
    </div>
  );
}

interface Q { key: string; text: string; solved: boolean; options: { key: string; text: string }[] }

function Quiz({ g, c, act, busy, done }: StepProps) {
  const [state, setState] = useState<Record<string, { option: string; correct: boolean; explanation: string }>>({});
  const [error, setError] = useState<ApiError | null>(null);
  const ok = (q: Q) => q.solved || state[q.key]?.correct;
  async function answer(q: Q, option: string) {
    setError(null);
    try {
      const r = await post<{ correct: boolean; explanation: string }>(`/guides/${g.id}/quiz`, { question: q.key, option });
      setState((s) => ({ ...s, [q.key]: { option, ...r } }));
    } catch (e) {
      setError(e as ApiError);
    }
  }
  if (done) return <p className="text-slate-700">Respondiste bien las tres preguntas.</p>;
  return (
    <div className="space-y-5">
      <p className="text-sm text-slate-600">No es un examen: si una respuesta no es, te lo explicamos y vuelves a intentar.</p>
      {c.questions.map((q: Q) => {
        const s = state[q.key];
        return (
          <fieldset key={q.key} className="space-y-2">
            <legend className="font-medium">{q.text}</legend>
            {q.options.map((o) => (
              <button
                key={o.key}
                type="button"
                disabled={ok(q)}
                aria-pressed={s?.option === o.key}
                onClick={() => answer(q, o.key)}
                className={`block min-h-11 w-full rounded-xl border px-3 py-2 text-left text-sm ${s?.option === o.key ? (s.correct ? "border-emerald-400 bg-emerald-50" : "border-amber-400 bg-amber-50") : "border-slate-200 hover:bg-slate-50 disabled:hover:bg-white"}`}
              >
                {o.text}
              </button>
            ))}
            <div role="status">
              {s ? <Notice tone={s.correct ? "teal" : "amber"}>{s.correct ? "¡Correcto! " : "Todavía no. "}{s.explanation}</Notice> : q.solved && <Badge tone="green">Ya la respondiste bien</Badge>}
            </div>
          </fieldset>
        );
      })}
      <ErrorBox error={error} />
      <Button disabled={busy || !c.questions.every(ok) || g.blockers.length > 0} onClick={() => act("steps/7", {})}>Continuar</Button>
    </div>
  );
}

function Reflection({ g, c, act, busy, done }: StepProps) {
  const [, tick] = useState(0);
  useEffect(() => {
    const t = setInterval(() => tick((n) => n + 1), 30_000);
    return () => clearInterval(t);
  }, []);
  if (done) return <p className="text-slate-700">Te tomaste el tiempo de pensarlo.</p>;
  const ready = c.ready || (c.until && new Date(c.until) <= new Date());
  return (
    <div className="space-y-3">
      <p>{ready ? "Ya pasó tu período de reflexión. Si sigues pensando lo mismo, continúa." : <>Tómate un tiempo. Puedes continuar desde el <strong>{formatDateTime(c.until)}</strong> y no tienes que hacer nada mientras tanto.</>}</p>
      <Notice>Puedes aprovechar para comparar otras entidades, hablarlo con alguien de confianza o no hacer nada. Cambiar de opinión también está bien.</Notice>
      <Button disabled={busy || !ready || g.blockers.length > 0} onClick={() => act("steps/8", {})}>{ready ? "Continuar" : "Aún en reflexión"}</Button>
    </div>
  );
}

function HowTo({ g, c, act, busy, done }: StepProps) {
  const { ticks, toggle } = useTicks();
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">La app no invierte por ti. Haz esto por tu cuenta, en los canales oficiales de la entidad, y marca cada punto:</p>
      {c.items.map((t: string, i: number) => <Tick key={t} checked={done || ticks.includes(String(i))} disabled={done} onChange={toggle(String(i))}>{t}</Tick>)}
      {!done && <Button disabled={busy || ticks.length < c.items.length || g.blockers.length > 0} onClick={() => act("steps/9", { confirmed: ticks })}>Ya lo hice</Button>}
    </div>
  );
}

function Register({ g, c, act, busy, done }: StepProps) {
  const d = c.defaults;
  const cdt = g.product_type === "cdt";
  const crypto = g.product_type === "cripto";
  const etf = g.product_type === "etf" || crypto;
  const [units, setUnits] = useState("");
  const parsedUnits = parseMoney(units);
  const [f, setF] = useState({ amount: d.amount as number | null, rate_ea: d.rate_ea as number | null, term_days: String(d.term_days ?? ""), start_date: localToday(), receipt: "", why: "" });
  if (done)
    return <p>Inversión registrada. La encuentras en <Link href="/portafolio" className="text-teal-800 underline">tu portafolio</Link>, con su entrada en el diario. {cdt && "Te avisaremos antes del vencimiento. "}Te recordaremos revisarla a los 3, 6 y 12 meses.</p>;
  return (
    <form
      className="grid gap-3 sm:grid-cols-2"
      onSubmit={(e) => {
        e.preventDefault();
        act("register", { amount: f.amount, start_date: f.start_date, rate_ea: cdt ? f.rate_ea : null, term_days: cdt ? Number(f.term_days) : null, units: etf ? parsedUnits : null, receipt: f.receipt || null, why: f.why || null });
      }}
    >
      <p className="text-sm text-slate-600 sm:col-span-2">Escribe lo que pactaste de verdad, aunque sea distinto a lo que habías comparado.</p>
      <Field label={etf ? "Monto total en pesos" : "Monto que invertiste"} hint={etf ? "Lo que salió de tu cuenta, con comisiones." : undefined}><MoneyInput value={f.amount} onChange={(amount) => setF({ ...f, amount })} /></Field>
      <Field label="Fecha"><TextInput type="date" required max={localToday()} value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} /></Field>
      {cdt && <Field label="Tasa EA pactada"><PctInput value={f.rate_ea} onChange={(rate_ea) => setF({ ...f, rate_ea })} /></Field>}
      {cdt && <Field label="Plazo en días"><TextInput type="number" min={1} max={3650} required value={f.term_days} onChange={(e) => setF({ ...f, term_days: e.target.value })} /></Field>}
      {etf && <Field label={crypto ? `Cantidad de ${g.subject.symbol} que recibiste` : "Unidades que recibiste"} hint={crypto ? "Cópiala del comprobante, por ejemplo 0,0015." : "Puede tener decimales, por ejemplo 1,25."}><TextInput inputMode="decimal" required value={units} onChange={(e) => setUnits(e.target.value)} /></Field>}
      <Field label="Número de constancia (opcional)"><TextInput value={f.receipt} maxLength={200} onChange={(e) => setF({ ...f, receipt: e.target.value })} /></Field>
      <div className="sm:col-span-2"><Field label="¿Por qué lo decidiste? (opcional)" hint="Queda en tu diario para compararlo después."><TextArea value={f.why} maxLength={2000} onChange={(e) => setF({ ...f, why: e.target.value })} /></Field></div>
      <div className="sm:col-span-2"><Button type="submit" disabled={busy || !f.amount || (cdt && !f.rate_ea) || (etf && !parsedUnits)}>Registrar mi inversión</Button></div>
    </form>
  );
}

const VIEWS: Record<number, (p: StepProps) => React.ReactNode> = { 1: What, 2: Why, 3: Fit, 4: Numbers, 5: Risks, 6: Safety, 7: Quiz, 8: Reflection, 9: HowTo, 10: Register };
const OWN_BUTTON = new Set([6, 7, 8, 9, 10]);

function GuideView({ id }: { id: string }) {
  const q = useApi<Guide>(`/guides/${id}`);
  const [open, setOpen] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const top = useRef<HTMLDivElement>(null);
  const g = q.data;
  if (!g) return q.error ? <ErrorBox error={q.error} onRetry={q.reload} /> : <Loading text="Abriendo tu guía…" />;

  const last = g.status === "completada" ? 10 : g.current_step;
  const shown = Math.min(open ?? last, last);
  const step = g.steps[shown - 1] as GuideStep;
  const done = shown < g.current_step || g.status !== "en_curso";
  const View = VIEWS[shown];

  const act: Act = async (path, body) => {
    setBusy(true);
    setError(null);
    try {
      q.setData(await post<Guide>(`/guides/${id}/${path}`, body));
      setOpen(null);
      top.current?.scrollIntoView({ behavior: "smooth" });
      return true;
    } catch (e) {
      setError(e as ApiError);
      q.reload();
      return false;
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="scroll-mt-20 space-y-4" ref={top}>
      <div>
        <Link href="/guia" className="text-sm text-teal-800 underline">Todas mis guías</Link>
        <h1 className="mt-1 text-xl font-semibold">{g.title}</h1>
        <p className="text-sm text-slate-600">{formatCOP(g.amount)}{g.status === "cerrada" && " · guía cerrada"}{g.status === "completada" && " · completada"}</p>
      </div>

      <nav aria-label="Pasos de la guía">
        <ol className="flex gap-1">
          {g.steps.map((s) => (
            <li key={s.n} className="flex-1">
              <button
                onClick={() => setOpen(s.n)}
                disabled={s.n > last}
                aria-current={s.n === shown ? "step" : undefined}
                aria-label={`Paso ${s.n}: ${s.title}`}
                className="flex min-h-11 w-full flex-col justify-center gap-1"
              >
                <span className={`h-2 w-full rounded-full ${s.state === "hecho" ? "bg-teal-700" : s.n === last ? "bg-teal-300" : "bg-slate-200"} ${s.n === shown ? "ring-2 ring-teal-700 ring-offset-2" : ""}`} />
                <span className={`text-center text-[11px] ${s.n === shown ? "font-semibold text-teal-900" : "text-slate-500"}`}>{s.n}</span>
              </button>
            </li>
          ))}
        </ol>
      </nav>

      <Card title={<>Paso {shown} de 10 · {step.title}</>}>
        <View key={`${shown}-${g.updated_at}`} g={g} c={step.content} act={act} busy={busy} done={done} />
        {!done && g.blockers.length > 0 && (
          <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-900" role="alert">
            <strong className="block">Por ahora la guía se detiene aquí:</strong>
            <ul className="mt-1 list-disc space-y-1 pl-5">
              {g.blockers.map((b) => (
                <li key={b.text}>
                  {b.text}{" "}
                  {b.step < shown && <button className="underline" onClick={() => setOpen(b.step)}>Ver paso {b.step}</button>}
                  {b.link && <Link href={b.link} className="underline">Revisar</Link>}
                </li>
              ))}
            </ul>
          </div>
        )}
        <div className="mt-4"><ErrorBox error={error} /></div>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          {!done && !OWN_BUTTON.has(shown) && <Button disabled={busy || g.blockers.length > 0} onClick={() => act(`steps/${shown}`, {})}>Entendido, continuar</Button>}
          {done && shown < last && <Button variant="secondary" onClick={() => setOpen(null)}>Volver al paso {last}</Button>}
        </div>
      </Card>

      {g.status === "en_curso" && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-slate-600">
          <span>Tu avance queda guardado.</span>
          <Button variant="ghost" disabled={busy} onClick={async () => { if (confirm("¿Cerrar esta guía? Quedará en tu historial.")) { await post(`/guides/${id}/close`, {}); q.reload(); } }}>Ya no me interesa</Button>
        </div>
      )}
    </div>
  );
}

const STATUS = { en_curso: ["En curso", "teal"], completada: ["Completada", "green"], cerrada: ["Cerrada", "slate"] } as const;

function GuideList() {
  const list = useApi<GuideSummary[]>("/guides");
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold">Mis guías paso a paso</h1>
        <p className="text-sm text-slate-600">Diez pasos para entender una inversión antes de decidir. Se empiezan desde Renta fija o desde Oportunidades.</p>
      </div>
      <ErrorBox error={list.error} onRetry={list.reload} />
      {list.loading && !list.data && <Loading />}
      {list.data?.length === 0 && <Notice>Aún no tienes guías. Registra una oferta en <Link href="/renta-fija" className="underline">Renta fija</Link> y pulsa «Ver guía paso a paso».</Notice>}
      <ul className="space-y-3">
        {(list.data ?? []).map((g) => (
          <li key={g.id}>
            <Link href={`/guia?id=${g.id}`} className="block rounded-2xl border border-slate-200 bg-white p-4 shadow-sm hover:bg-slate-50">
              <span className="flex flex-wrap items-center justify-between gap-2"><span className="font-medium">{g.title}</span><Badge tone={STATUS[g.status][1]}>{STATUS[g.status][0]}</Badge></span>
              <span className="mt-1 block text-sm text-slate-600">{formatCOP(g.amount)} · {g.status === "en_curso" ? `paso ${g.current_step} de 10 · ` : ""}{formatDate(g.updated_at)}</span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Router() {
  const id = useSearchParams().get("id");
  return id ? <GuideView key={id} id={id} /> : <GuideList />;
}

export default function Page() {
  return (
    <AppShell>
      <Suspense fallback={<Loading />}>
        <Router />
      </Suspense>
    </AppShell>
  );
}
