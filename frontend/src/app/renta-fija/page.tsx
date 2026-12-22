"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { FreshBadge, SourceLine } from "@/components/market";
import { StartGuide } from "@/components/StartGuide";
import { Term } from "@/components/Term";
import { Badge, Button, Card, ErrorBox, Field, Loading, Money, MoneyInput, Notice, PctInput, Select, TextArea, TextInput } from "@/components/ui";
import { ApiError, del, post, useApi } from "@/lib/api";
import { formatCOP, formatDate, formatPct, localToday } from "@/lib/format";
import { PAYMENT_LABELS, type Comparison, type Entity, type Funds, type Indicator, type Offer, type ReferenceTable } from "@/lib/types";

const TABS = [
  ["comparar", "Comparar CDT"],
  ["promedios", "Promedios"],
  ["fondos", "Fondos"],
  ["entidades", "Entidades"],
  ["datos", "Datos y CSV"],
] as const;
type Tab = (typeof TABS)[number][0];

const useDebounced = <T,>(value: T, ms = 500) => {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
};

// ---------- Comparador ----------
function OfferForm({ onSaved, onCancel }: { onSaved: () => void; onCancel: () => void }) {
  const entities = useApi<Entity[]>("/entities");
  const [f, setF] = useState({
    entity_id: "", entity_name: "", term_days: "360", rate: null as number | null, rate_type: "ea", periods: "12",
    min_amount: null as number | null, payment: "vencimiento", observed_at: localToday(), source: "", source_url: "", notes: "",
  });
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const other = f.entity_id === "otra";
  const set = (patch: Partial<typeof f>) => setF((x) => ({ ...x, ...patch }));

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await post("/fixed-income/offers", {
        entity_id: other ? null : f.entity_id,
        entity_name: other ? f.entity_name : null,
        term_days: Number(f.term_days),
        rate: f.rate,
        rate_type: f.rate_type,
        periods_per_year: f.rate_type === "nominal" ? Number(f.periods) : null,
        min_amount: f.min_amount,
        payment: f.payment,
        observed_at: f.observed_at,
        source: f.source,
        source_url: f.source_url || null,
        notes: f.notes || null,
      });
      onSaved();
    } catch (err) {
      setError(err as ApiError);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save} className="grid gap-3 rounded-xl bg-slate-50 p-3 sm:grid-cols-2">
      <Field label="Entidad" hint="Lista oficial de la Superintendencia Financiera.">
        <Select required value={f.entity_id} onChange={(e) => set({ entity_id: e.target.value })}>
          <option value="">Elige…</option>
          {(entities.data ?? []).filter((e) => e.supervised !== false).map((e) => (
            <option key={e.id} value={e.id}>{e.name}</option>
          ))}
          <option value="otra">Otra (no está en la lista)</option>
        </Select>
      </Field>
      {other && (
        <Field label="Nombre de la entidad" hint="Si no está en la lista oficial, la guía no podrá continuar con ella.">
          <TextInput required value={f.entity_name} onChange={(e) => set({ entity_name: e.target.value })} />
        </Field>
      )}
      <Field label="Plazo en días">
        <TextInput type="number" min={1} max={3650} required value={f.term_days} onChange={(e) => set({ term_days: e.target.value })} />
      </Field>
      <Field label={<Term k="tasa_ea">Tasa que te ofrecen</Term>}>
        <PctInput value={f.rate} onChange={(rate) => set({ rate })} placeholder="Ej.: 11,5" />
      </Field>
      <Field label={<Term k="tasa_nominal">¿La tasa es EA o nominal?</Term>}>
        <Select value={f.rate_type} onChange={(e) => set({ rate_type: e.target.value })}>
          <option value="ea">Efectiva anual (EA)</option>
          <option value="nominal">Nominal</option>
        </Select>
      </Field>
      {f.rate_type === "nominal" && (
        <Field label="Nominal, ¿cada cuánto?" hint="La convertimos a EA para poder comparar.">
          <Select value={f.periods} onChange={(e) => set({ periods: e.target.value })}>
            <option value="12">Mes vencido</option>
            <option value="4">Trimestre vencido</option>
            <option value="2">Semestre vencido</option>
            <option value="1">Año vencido</option>
          </Select>
        </Field>
      )}
      <Field label="¿Cuándo paga los intereses?">
        <Select value={f.payment} onChange={(e) => set({ payment: e.target.value })}>
          {Object.entries(PAYMENT_LABELS).map(([k, v]) => (
            <option key={k} value={k}>{v}</option>
          ))}
        </Select>
      </Field>
      <Field label="Monto mínimo (opcional)">
        <MoneyInput value={f.min_amount} onChange={(min_amount) => set({ min_amount })} />
      </Field>
      <Field label="¿Qué día la consultaste?">
        <TextInput type="date" required max={localToday()} value={f.observed_at} onChange={(e) => set({ observed_at: e.target.value })} />
      </Field>
      <Field label="¿Dónde la viste?">
        <TextInput required minLength={3} value={f.source} onChange={(e) => set({ source: e.target.value })} placeholder="Ej.: app del banco" />
      </Field>
      <Field label="Enlace (opcional)">
        <TextInput type="url" value={f.source_url} onChange={(e) => set({ source_url: e.target.value })} placeholder="https://…" />
      </Field>
      <Field label="Notas (opcional)">
        <TextInput value={f.notes} onChange={(e) => set({ notes: e.target.value })} />
      </Field>
      <div className="flex gap-2 sm:col-span-2">
        <Button type="submit" disabled={busy || !f.rate || !f.entity_id}>Guardar oferta</Button>
        <Button type="button" variant="secondary" onClick={onCancel}>Cancelar</Button>
      </div>
      <div className="sm:col-span-2"><ErrorBox error={error ?? entities.error} /></div>
    </form>
  );
}

function OfferCard({ o, amount, best, reload }: { o: Offer; amount: number; best: boolean; reload: () => void }) {
  const [starting, setStarting] = useState(false);
  const r = o.outcome;
  return (
    <li className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="font-semibold text-slate-900">{o.entity_name}</p>
          <p className="text-sm text-slate-600">
            {o.term_days} días · {formatPct(o.rate_ea, 2)} EA · paga {PAYMENT_LABELS[o.payment].toLowerCase()}
          </p>
        </div>
        <div className="flex flex-wrap gap-1">
          {best && <Badge tone="teal">Mejor tasa neta</Badge>}
          <FreshBadge status={o.status} />
        </div>
      </div>

      <p className="mt-3 text-sm text-slate-600">Recibirías, después de impuestos</p>
      <p className="text-2xl font-semibold tabular-nums text-slate-900">{formatCOP(r.final_amount)}</p>
      <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-4">
        <div><dt className="text-slate-500">Ganancia neta</dt><dd className="tabular-nums">{formatCOP(r.net_gain)}</dd></div>
        <div><dt className="text-slate-500">Retención{r.gmf > 0 && " + 4x1000"}</dt><dd className="tabular-nums">{formatCOP(r.withholding + r.gmf)}</dd></div>
        <div><dt className="text-slate-500">Tasa neta</dt><dd className="tabular-nums">{formatPct(r.net_ea, 2)} EA</dd></div>
        <div>
          <dt className="text-slate-500"><Term k="rentabilidad_real">Contra la inflación</Term></dt>
          <dd className={`tabular-nums ${r.real_ea != null && r.real_ea < 0 ? "text-rose-700" : ""}`}>{r.real_ea == null ? "Sin dato" : `${r.real_ea >= 0 ? "+" : ""}${formatPct(r.real_ea, 2)} al año`}</dd>
        </div>
      </dl>

      <ul className="mt-3 space-y-1 text-sm text-slate-700">
        {o.reference ? (
          <li>
            Promedio oficial a {o.reference.term_label}: {formatPct(o.reference.rate_ea, 2)} EA
            {o.reference.entity_rate_ea !== null && <> (esta entidad: {formatPct(o.reference.entity_rate_ea, 2)})</>}.
            {o.reference.rate_ea - o.rate_ea >= 0.005 && <> Esta oferta paga {formatPct(o.reference.rate_ea - o.rate_ea, 1).replace("%", "puntos")} menos: vale la pena comparar.</>}
          </li>
        ) : (
          <li>Sin promedio oficial para comparar este plazo.</li>
        )}
        <li>
          {o.entity.supervised === true ? "Vigilada por la Superintendencia Financiera" : o.entity.supervised === false ? "No aparece en la lista de entidades vigiladas" : "Vigilancia sin comprobar"}
          {" · "}
          {o.entity.fogafin === true ? "inscrita en Fogafín" : o.entity.fogafin === false ? "no aparece en Fogafín" : "Fogafín sin comprobar"}
        </li>
      </ul>
      {(o.coverage.excess ?? 0) > 0 && (
        <div className="mt-3"><Notice tone="amber">Tendrías {formatCOP(o.coverage.total)} en esta entidad: {formatCOP(o.coverage.excess)} quedarían sin <Term k="fogafin">seguro de Fogafín</Term>.</Notice></div>
      )}
      {o.below_minimum && <div className="mt-3"><Notice tone="amber">Pide mínimo {formatCOP(o.min_amount)} para esta tasa.</Notice></div>}
      {o.fraud.level !== "sin_senales" && (
        <div className="mt-3"><Notice tone="amber">Tiene {o.fraud.signals.length} señal(es) de alerta. Revísala con calma: la guía te las explica.</Notice></div>
      )}
      {o.status === "desactualizada" && (
        <div className="mt-3"><Notice tone="amber">La consultaste el {formatDate(o.observed_at)}. Verifica la tasa de nuevo y regístrala con la fecha de hoy para usarla en la guía.</Notice></div>
      )}
      <div className="mt-3"><SourceLine prefix="Oferta registrada por ti" source={o.source} url={o.source_url} asOf={o.observed_at} /></div>

      {starting ? (
        <StartGuide offerId={o.id} amount={amount} onCancel={() => setStarting(false)} />
      ) : (
        <div className="mt-3 flex flex-wrap gap-2">
          <Button onClick={() => setStarting(true)}>Ver guía paso a paso</Button>
          <Button variant="ghost" onClick={async () => { if (confirm("¿Archivar esta oferta?")) { await del(`/fixed-income/offers/${o.id}`); reload(); } }}>Archivar</Button>
        </div>
      )}
    </li>
  );
}

function Compare() {
  const [amount, setAmount] = useState<number | null>(5_000_000);
  const [gmf, setGmf] = useState(false);
  const [adding, setAdding] = useState(false);
  const q = useDebounced(amount && amount > 0 ? amount : null);
  const list = useApi<Comparison>(q ? `/fixed-income/offers?amount=${q}&gmf=${gmf}` : null);
  const d = list.data;
  return (
    <div className="space-y-4">
      <Card title="¿Cuánto te dejaría cada CDT?">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Monto a comparar"><MoneyInput value={amount} onChange={setAmount} /></Field>
          <label className="flex items-center gap-2 self-end pb-2 text-sm text-slate-700">
            <input type="checkbox" className="h-5 w-5 accent-teal-700" checked={gmf} onChange={(e) => setGmf(e.target.checked)} />
            <span>Descontar el <Term k="gmf">4x1000</Term> al retirar</span>
          </label>
        </div>
        {d && (
          <p className="mt-3 text-sm text-slate-600">
            Inflación usada: {d.inflation.value === null ? "sin dato" : formatPct(d.inflation.value, 2)}
            {d.inflation.as_of && <> ({d.inflation.source}, {formatDate(d.inflation.as_of)})</>} · Retención: {formatPct(d.tax.withholding_rate, 1)} de los intereses.
            {d.tax.unverified.length > 0 && <> Los impuestos son estimados hasta que los <Link href="/configuracion#parametros" className="underline">verifiques</Link>.</>}
          </p>
        )}
        {d && d.inflation.status !== "vigente" && (
          <div className="mt-3"><Notice tone="amber">El dato de inflación está {d.inflation.value === null ? "sin registrar" : "desactualizado"}. Actualízalo en «Datos y CSV».</Notice></div>
        )}
      </Card>

      {adding ? (
        <Card title="Registrar una oferta que consultaste">
          <OfferForm onSaved={() => { setAdding(false); list.reload(); }} onCancel={() => setAdding(false)} />
        </Card>
      ) : (
        <Button onClick={() => setAdding(true)}>Registrar una oferta</Button>
      )}

      <ErrorBox error={list.error} onRetry={list.reload} />
      {list.loading && !d && <Loading />}
      {d && d.offers.length === 0 && !adding && (
        <Notice>
          Todavía no hay ofertas. Consulta la tasa en la app o página de 2 o 3 entidades y regístralas aquí: la app calcula cuánto te quedaría en pesos con cada una.
          Los promedios oficiales te sirven de guía, pero no son ofertas.
        </Notice>
      )}
      <ul className="space-y-3">
        {d?.offers.map((o, i) => (
          <OfferCard key={o.id} o={o} amount={d.amount} best={i === 0 && d.offers.length > 1 && o.status === "vigente" && o.fraud.level !== "alto"} reload={list.reload} />
        ))}
      </ul>
    </div>
  );
}

// ---------- Promedios oficiales ----------
function Averages() {
  const ref = useApi<ReferenceTable>("/fixed-income/reference");
  const [open, setOpen] = useState<string | null>(null);
  if (ref.loading && !ref.data) return <Loading />;
  if (!ref.data) return <ErrorBox error={ref.error} onRetry={ref.reload} />;
  const d = ref.data;
  if (d.terms.length === 0) return <Notice tone="amber">Aún no hay promedios oficiales. Puedes pedir la actualización en Ajustes → Fuentes.</Notice>;
  const max = Math.max(...d.terms.map((t) => t.rate_ea));
  return (
    <Card title="Lo que pagaron en promedio los CDT">
      <div className="mb-3 flex flex-wrap items-center gap-2 text-sm text-slate-600">
        <FreshBadge status={d.status} />
        <span>Promedio reportado entre el {formatDate(d.window_start)} y el {formatDate(d.as_of)}. No es una oferta.</span>
      </div>
      <ul className="divide-y divide-slate-100">
        {d.terms.map((t) => (
          <li key={t.term_key} className="py-2">
            <button className="w-full text-left" aria-expanded={open === t.term_key} onClick={() => setOpen(open === t.term_key ? null : t.term_key)}>
              <span className="flex justify-between text-sm"><span>{t.label}</span><span className="font-medium tabular-nums">{formatPct(t.rate_ea, 2)} EA</span></span>
              <span className="mt-1 block h-2 rounded-full bg-slate-100"><span className="block h-2 rounded-full bg-teal-600" style={{ width: `${(t.rate_ea / max) * 100}%` }} /></span>
              <span className="mt-1 block text-xs text-teal-800 underline">{open === t.term_key ? "Ocultar entidades" : `Ver ${t.entities.length} entidades`}</span>
            </button>
            {open === t.term_key && (
              <ul className="mt-2 space-y-1 rounded-xl bg-slate-50 p-3 text-sm">
                {t.entities.map((e) => (
                  <li key={e.name} className="flex justify-between gap-3"><span>{e.name}</span><span className="tabular-nums">{formatPct(e.rate_ea, 2)}</span></li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ul>
      <div className="mt-3"><SourceLine source={d.source} url={d.source_url} asOf={d.as_of} /></div>
    </Card>
  );
}

// ---------- Fondos ----------
function FundsTab() {
  const [q, setQ] = useState("");
  const [all, setAll] = useState(false);
  const [starting, setStarting] = useState<number | null>(null);
  const dq = useDebounced(q);
  const funds = useApi<Funds>(`/funds?q=${encodeURIComponent(dq)}&only_money_market=${!all}`);
  const d = funds.data;
  return (
    <div className="space-y-4">
      <Card title={<Term k="fic">Fondos de liquidez</Term>}>
        <p className="text-sm text-slate-600">
          Sirven para dinero que podrías necesitar pronto. No tienen tasa fija ni seguro de Fogafín, y su valor puede bajar algunos días.
        </p>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <Field label="Buscar por nombre o entidad"><TextInput value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ej.: Bancolombia" /></Field>
          <label className="flex items-center gap-2 self-end pb-2 text-sm text-slate-700">
            <input type="checkbox" className="h-5 w-5 accent-teal-700" checked={all} onChange={(e) => setAll(e.target.checked)} />
            Incluir fondos de tipo general
          </label>
        </div>
        {all && <div className="mt-3"><Notice tone="amber">El tipo general mezcla fondos tranquilos con otros de más riesgo. Revisa la ficha técnica antes de elegir.</Notice></div>}
      </Card>
      <ErrorBox error={funds.error} onRetry={funds.reload} />
      {funds.loading && !d && <Loading />}
      {d && (
        <>
          <div className="flex flex-wrap items-center gap-2"><FreshBadge status={d.status} /><SourceLine source={d.source} url={d.source_url} asOf={d.as_of} /></div>
          {d.total > d.funds.length && <p className="text-sm text-slate-600">Mostramos los {d.funds.length} más grandes de {d.total}. Usa el buscador para encontrar otro.</p>}
          {d.total === 0 && <Notice>No encontramos fondos con esa búsqueda.</Notice>}
          <ul className="space-y-3">
            {d.funds.map((f) => (
              <li key={f.id} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                <p className="font-semibold text-slate-900">{f.name}</p>
                <p className="text-sm text-slate-600">{f.entity_name} · participación {f.participation}</p>
                <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-4">
                  <div><dt className="text-slate-500">Último mes</dt><dd>{formatPct(f.return_monthly)} EA</dd></div>
                  <div><dt className="text-slate-500">6 meses</dt><dd>{formatPct(f.return_semester)} EA</dd></div>
                  <div><dt className="text-slate-500">Último año</dt><dd>{formatPct(f.return_annual)} EA</dd></div>
                  <div><dt className="text-slate-500">Personas</dt><dd>{f.investors?.toLocaleString("es-CO") ?? "—"}</dd></div>
                </dl>
                <p className="mt-1 text-xs text-slate-500">Lo que pasó antes no garantiza lo que viene.</p>
                {starting === f.id ? (
                  <StartGuide fundId={f.id} amount={null} onCancel={() => setStarting(null)} />
                ) : (
                  <Button className="mt-3" variant="secondary" onClick={() => setStarting(f.id)}>Ver guía paso a paso</Button>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

// ---------- Entidades y señales de fraude ----------
function YesNo({ v, yes, no }: { v: boolean | null; yes: string; no: string }) {
  if (v === null) return <Badge tone="amber">Sin comprobar</Badge>;
  return <Badge tone={v ? "green" : "rose"}>{v ? yes : no}</Badge>;
}

interface FraudResult { level: "alto" | "medio" | "sin_senales"; entity: Entity; signals: { code: string; text: string }[]; lookup_url: string }

function FraudCheck() {
  const [f, setF] = useState({ entity_name: "", rate: null as number | null, text: "" });
  const [res, setRes] = useState<FraudResult | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  async function check(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      setRes(await post<FraudResult>("/fraud-check", { entity_name: f.entity_name, rate_ea: f.rate || null, text: f.text }));
    } catch (err) {
      setError(err as ApiError);
    }
  }
  return (
    <Card title="¿Te ofrecieron una inversión? Revísala">
      <form onSubmit={check} className="grid gap-3 sm:grid-cols-2">
        <Field label="¿Quién la ofrece?"><TextInput required minLength={2} value={f.entity_name} onChange={(e) => setF({ ...f, entity_name: e.target.value })} /></Field>
        <Field label="¿Qué ganancia anual promete? (opcional)"><PctInput value={f.rate} onChange={(rate) => setF({ ...f, rate })} /></Field>
        <div className="sm:col-span-2">
          <Field label="Pega el mensaje que te enviaron (opcional)" hint="No se guarda."><TextArea value={f.text} maxLength={4000} onChange={(e) => setF({ ...f, text: e.target.value })} /></Field>
        </div>
        <div><Button type="submit">Buscar señales de alerta</Button></div>
      </form>
      <ErrorBox error={error} />
      {res && (
        <div className="mt-4 space-y-2 text-sm" role="status">
          <Badge tone={res.level === "alto" ? "rose" : res.level === "medio" ? "amber" : "green"}>
            {res.level === "alto" ? "Señales fuertes de alerta" : res.level === "medio" ? "Una señal para revisar" : "Sin señales en lo que escribiste"}
          </Badge>
          <ul className="list-disc space-y-1 pl-5">{res.signals.map((s) => <li key={s.code}>{s.text}</li>)}</ul>
          <p className="text-slate-600">
            Esta revisión es una ayuda, no una garantía. Confirma siempre en la{" "}
            <a className="underline" href={res.lookup_url} target="_blank" rel="noreferrer noopener">Superintendencia Financiera</a>.
          </p>
        </div>
      )}
    </Card>
  );
}

function Entities() {
  const [q, setQ] = useState("");
  const list = useApi<Entity[]>("/entities?kind=todas");
  const norm = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const rows = (list.data ?? []).filter((e) => norm(`${e.name} ${e.official_name}`).includes(norm(q)));
  return (
    <div className="space-y-4">
      <FraudCheck />
      <Card title={<Term k="sfc">Entidades vigiladas y seguro de depósitos</Term>}>
        <Field label="Buscar entidad"><TextInput value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ej.: Bancolombia" /></Field>
        {list.loading && <Loading />}
        <ErrorBox error={list.error} onRetry={list.reload} />
        {list.data?.length === 0 && <div className="mt-3"><Notice tone="amber">Aún no hemos podido traer las listas oficiales.</Notice></div>}
        <ul className="mt-3 divide-y divide-slate-100">
          {rows.map((e) => (
            <li key={e.id} className="py-3 text-sm">
              <p className="font-medium">{e.name}</p>
              <p className="text-xs text-slate-500">{e.type_name}{e.website && <> · <a className="underline" href={`https://${e.website}`} target="_blank" rel="noreferrer noopener">{e.website}</a></>}</p>
              <div className="mt-1 flex flex-wrap gap-1">
                <YesNo v={e.supervised} yes="Vigilada" no="No aparece como vigilada" />
                <YesNo v={e.fogafin} yes="Con seguro Fogafín" no="Sin Fogafín" />
              </div>
              <p className="mt-1 text-xs text-slate-500">Revisado: vigilancia {formatDate(e.sfc_checked_at)} · Fogafín {formatDate(e.fogafin_checked_at)}</p>
            </li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-slate-500">
          Las cooperativas financieras tienen un seguro distinto al de Fogafín, que esta app todavía no comprueba. Los fondos de las fiduciarias y comisionistas no son depósitos.
        </p>
      </Card>
    </div>
  );
}

// ---------- Datos y CSV ----------
interface CsvResult { valid: number; saved: number; errors: { line: number; message: string }[]; rows: Record<string, unknown>[] }

const TEMPLATES = {
  ofertas_cdt: "entidad;plazo_dias;tasa_ea;monto_minimo;pago;fecha;fuente;enlace;notas",
  indicadores: "indicador;fecha;valor;fuente;enlace",
};

function CsvImport({ onSaved }: { onSaved: () => void }) {
  const [kind, setKind] = useState<keyof typeof TEMPLATES>("ofertas_cdt");
  const [text, setText] = useState("");
  const [res, setRes] = useState<CsvResult | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  async function send(dry_run: boolean) {
    setError(null);
    try {
      const r = await post<CsvResult>("/fixed-income/csv", { kind, text, dry_run });
      setRes(r);
      if (!dry_run) {
        setText("");
        onSaved();
      }
    } catch (e) {
      setRes(null);
      setError(e as ApiError);
    }
  }
  return (
    <Card title="Importar desde un archivo CSV">
      <div className="space-y-3">
        <Field label="¿Qué vas a importar?">
          <Select value={kind} onChange={(e) => { setKind(e.target.value as keyof typeof TEMPLATES); setRes(null); }}>
            <option value="ofertas_cdt">Ofertas de CDT</option>
            <option value="indicadores">Indicadores (inflación, tasa de política, DTF, TRM)</option>
          </Select>
        </Field>
        <p className="break-words text-xs text-slate-600">Primera fila con estas columnas: <code>{TEMPLATES[kind]}</code>. Las tasas van en porcentaje (11,5) y las fechas como 2026-12-31 o 31/12/2026.{kind === "indicadores" && " Nombres: inflacion, tasa_politica, dtf o trm."}</p>
        <Field label="Archivo">
          <input type="file" accept=".csv,text/csv,text/plain" className="block w-full text-sm" onChange={async (e) => { const f = e.target.files?.[0]; if (f) { setText(await f.text()); setRes(null); } }} />
        </Field>
        <Field label="O pega el contenido"><TextArea rows={5} value={text} onChange={(e) => { setText(e.target.value); setRes(null); }} className="font-mono text-xs" /></Field>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" disabled={!text.trim()} onClick={() => send(true)}>Revisar</Button>
          <Button disabled={!res || res.errors.length > 0 || res.valid === 0 || res.saved > 0} onClick={() => send(false)}>Guardar{res && res.saved === 0 ? ` ${res.valid} fila(s)` : ""}</Button>
        </div>
        <ErrorBox error={error} />
        {res && (
          <div className="space-y-2 text-sm" role="status">
            <p>{res.saved > 0 ? `Listo: guardamos ${res.saved} fila(s).` : `${res.valid} fila(s) correctas y ${res.errors.length} con error.`}</p>
            {res.errors.length > 0 && <ul className="list-disc pl-5 text-rose-800">{res.errors.map((e) => <li key={e.line}>Fila {e.line}: {e.message}</li>)}</ul>}
          </div>
        )}
      </div>
    </Card>
  );
}

function Data() {
  const ind = useApi<Indicator[]>("/indicators");
  const [f, setF] = useState({ key: "inflation_12m", as_of: localToday(), value: null as number | null, source: "", source_url: "" });
  const [error, setError] = useState<ApiError | null>(null);
  const [msg, setMsg] = useState("");
  const isTrm = f.key === "trm";
  async function save(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMsg("");
    try {
      await post("/indicators", { ...f, source_url: f.source_url || null });
      setMsg("Guardado.");
      ind.reload();
    } catch (err) {
      setError(err as ApiError);
    }
  }
  return (
    <div className="space-y-4">
      <Card title="Indicadores">
        {ind.loading && !ind.data && <Loading />}
        <ul className="divide-y divide-slate-100">
          {(ind.data ?? []).map((i) => (
            <li key={i.key} className="py-2 text-sm">
              <div className="flex items-center justify-between gap-2">
                <span>{i.label}</span>
                <span className="flex items-center gap-2 tabular-nums">{i.value === null ? "—" : i.key === "trm" ? <Money value={i.value} /> : formatPct(i.value, 2)} <FreshBadge status={i.status} /></span>
              </div>
              <SourceLine source={i.source} url={i.source_url} asOf={i.as_of} />
            </li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-slate-500">El DANE publica la inflación en los primeros días de cada mes en dane.gov.co. El Banco de la República no ofrece hoy un servicio automático que podamos usar.</p>
      </Card>
      <Card title="Registrar un indicador">
        <form onSubmit={save} className="grid gap-3 sm:grid-cols-2">
          <Field label="Indicador">
            <Select value={f.key} onChange={(e) => setF({ ...f, key: e.target.value, value: null })}>
              <option value="inflation_12m">Inflación anual (DANE)</option>
              <option value="policy_rate">Tasa de política monetaria</option>
              <option value="dtf">DTF</option>
              <option value="trm">TRM</option>
            </Select>
          </Field>
          <Field label="Valor">
            {isTrm ? <MoneyInput value={f.value} onChange={(value) => setF({ ...f, value })} /> : <PctInput key={f.key} value={f.value} onChange={(value) => setF({ ...f, value })} placeholder="Ej.: 6,62" />}
          </Field>
          <Field label="Fecha de publicación"><TextInput type="date" required max={localToday()} value={f.as_of} onChange={(e) => setF({ ...f, as_of: e.target.value })} /></Field>
          <Field label="Fuente"><TextInput required minLength={3} value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })} placeholder="Ej.: DANE, boletín de noviembre" /></Field>
          <div className="sm:col-span-2 flex items-center gap-3"><Button type="submit" disabled={f.value === null}>Guardar</Button><span role="status" className="text-sm text-emerald-800">{msg}</span></div>
          <div className="sm:col-span-2"><ErrorBox error={error} /></div>
        </form>
      </Card>
      <CsvImport onSaved={ind.reload} />
    </div>
  );
}

function FixedIncome() {
  const [tab, setTab] = useState<Tab>("comparar");
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold">Renta fija</h1>
        <p className="text-sm text-slate-600">Compara <Term k="cdt">CDT</Term> y fondos de liquidez en pesos, después de impuestos y contra la inflación.</p>
      </div>
      <div className="-mx-4 overflow-x-auto px-4">
        <div className="flex w-max gap-2" role="tablist" aria-label="Secciones de renta fija">
          {TABS.map(([k, label]) => (
            <button
              key={k}
              role="tab"
              aria-selected={tab === k}
              onClick={() => setTab(k)}
              className={`min-h-11 whitespace-nowrap rounded-full px-4 text-sm ${tab === k ? "bg-teal-700 font-medium text-white" : "border border-slate-300 bg-white text-slate-700"}`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      {tab === "comparar" && <Compare />}
      {tab === "promedios" && <Averages />}
      {tab === "fondos" && <FundsTab />}
      {tab === "entidades" && <Entities />}
      {tab === "datos" && <Data />}
    </div>
  );
}

export default function Page() {
  return (
    <AppShell>
      <FixedIncome />
    </AppShell>
  );
}
