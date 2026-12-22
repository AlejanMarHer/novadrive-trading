"use client";
import { useState } from "react";
import { AppShell } from "@/components/AppShell";
import { Term } from "@/components/Term";
import { Badge, Button, Card, ErrorBox, Field, Loading, Money, MoneyInput, Notice, PctInput, Select, TextArea, TextInput } from "@/components/ui";
import { ApiError, del, post, put, useApi } from "@/lib/api";
import { formatCOP, formatDate, formatPct, localToday } from "@/lib/format";
import { PRODUCT_LABELS, type JournalEntry, type PortfolioSummary, type Position } from "@/lib/types";

type PosForm = {
  product_type: string;
  name: string;
  entity: string;
  currency: "COP" | "USD";
  amount_invested: number | null;
  rate_ea: number | null;
  start_date: string;
  maturity_date: string;
  current_value: number | null;
  current_value_date: string;
  status: "activa" | "cerrada";
  notes: string;
};

const EMPTY_POS: PosForm = {
  product_type: "cdt",
  name: "",
  entity: "",
  currency: "COP",
  amount_invested: null,
  rate_ea: null,
  start_date: "",
  maturity_date: "",
  current_value: null,
  current_value_date: "",
  status: "activa",
  notes: "",
};

function toForm(p: Position): PosForm {
  return {
    product_type: p.product_type,
    name: p.name,
    entity: p.entity ?? "",
    currency: p.currency,
    amount_invested: Number(p.amount_invested),
    rate_ea: p.rate_ea === null ? null : Number(p.rate_ea),
    start_date: p.start_date,
    maturity_date: p.maturity_date ?? "",
    current_value: p.current_value === null ? null : Number(p.current_value),
    current_value_date: p.current_value_date ?? "",
    status: p.status,
    notes: p.notes ?? "",
  };
}

function PositionForm({ initial, onSaved, onCancel, id }: { initial: PosForm; onSaved: () => void; onCancel?: () => void; id?: string }) {
  const [f, setF] = useState<PosForm>(initial);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const set = <K extends keyof PosForm>(k: K, v: PosForm[K]) => setF((x) => ({ ...x, [k]: v }));

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const body = {
      ...f,
      entity: f.entity || null,
      maturity_date: f.maturity_date || null,
      current_value_date: f.current_value_date || null,
      notes: f.notes || null,
    };
    try {
      if (id) await put(`/portfolio/positions/${id}`, body);
      else await post("/portfolio/positions", body);
      onSaved();
    } catch (err) {
      setError(err as ApiError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save} className="grid gap-3 sm:grid-cols-2">
      <Field label="Tipo de producto">
        <Select value={f.product_type} onChange={(e) => set("product_type", e.target.value)}>
          {Object.entries(PRODUCT_LABELS).map(([k, v]) => (
            <option key={k} value={k}>{v}</option>
          ))}
        </Select>
      </Field>
      <Field label="Nombre">
        <TextInput required value={f.name} onChange={(e) => set("name", e.target.value)} placeholder="Ej.: CDT 360 días" />
      </Field>
      <Field label="Entidad">
        <TextInput value={f.entity} onChange={(e) => set("entity", e.target.value)} placeholder="Ej.: Banco X" />
      </Field>
      <Field label="Moneda">
        <Select value={f.currency} onChange={(e) => set("currency", e.target.value as "COP" | "USD")}>
          <option value="COP">Pesos (COP)</option>
          <option value="USD">Dólares (USD)</option>
        </Select>
      </Field>
      <Field label="Monto invertido">
        <MoneyInput value={f.amount_invested} onChange={(v) => set("amount_invested", v)} />
      </Field>
      <Field label={<Term k="tasa_ea">Tasa pactada EA (si aplica)</Term>}>
        <PctInput value={f.rate_ea} onChange={(v) => set("rate_ea", v)} placeholder="Ej.: 9,8" />
      </Field>
      <Field label="Fecha de inicio">
        <TextInput type="date" required value={f.start_date} onChange={(e) => set("start_date", e.target.value)} />
      </Field>
      <Field label="Fecha de vencimiento (si aplica)">
        <TextInput type="date" value={f.maturity_date} onChange={(e) => set("maturity_date", e.target.value)} />
      </Field>
      <Field label="Valor actual (opcional)" hint="Según tu extracto. Si lo dejas vacío usamos el monto invertido.">
        <MoneyInput value={f.current_value} onChange={(v) => set("current_value", v)} />
      </Field>
      <Field label="Fecha de ese valor">
        <TextInput type="date" value={f.current_value_date} onChange={(e) => set("current_value_date", e.target.value)} />
      </Field>
      <Field label="Estado">
        <Select value={f.status} onChange={(e) => set("status", e.target.value as "activa" | "cerrada")}>
          <option value="activa">Activa</option>
          <option value="cerrada">Cerrada</option>
        </Select>
      </Field>
      <Field label="Notas">
        <TextInput value={f.notes} onChange={(e) => set("notes", e.target.value)} />
      </Field>
      <div className="flex gap-2 sm:col-span-2">
        <Button type="submit" disabled={busy || !f.name || f.amount_invested === null || !f.start_date}>
          {id ? "Guardar cambios" : "Registrar inversión"}
        </Button>
        {onCancel && (
          <Button type="button" variant="secondary" onClick={onCancel}>
            Cancelar
          </Button>
        )}
      </div>
      <div className="sm:col-span-2"><ErrorBox error={error} /></div>
    </form>
  );
}

function Journal({ positions }: { positions: Position[] }) {
  const list = useApi<JournalEntry[]>("/journal");
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ title: "", decision_date: "", why: "", expected: "", exit_condition: "", position_id: "" });
  const [review, setReview] = useState<{ id: string; m: number; text: string; learned: string } | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const today = localToday();

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await post("/journal", { ...f, position_id: f.position_id || null });
      setF({ title: "", decision_date: "", why: "", expected: "", exit_condition: "", position_id: "" });
      setOpen(false);
      list.reload();
    } catch (err) {
      setError(err as ApiError);
    }
  }

  return (
    <Card title="Diario de decisiones" id="diario">
      <p className="mb-3 text-sm text-slate-600">
        Anota por qué decides algo, qué esperas y qué te haría salir. A los 3, 6 y 12 meses compararás lo que esperabas con lo que pasó:
        así se aprende sin engañarse. Lo registrado no se edita; solo se agregan revisiones.
      </p>
      {list.loading && <Loading />}
      <ul className="space-y-3">
        {(list.data ?? []).map((e) => (
          <li key={e.id} className="rounded-xl border border-slate-200 p-3 text-sm">
            <p className="font-medium">{e.title} <span className="font-normal text-slate-500">· {formatDate(e.decision_date)}</span></p>
            <p className="mt-1"><span className="text-slate-500">Por qué:</span> {e.why}</p>
            <p><span className="text-slate-500">Qué esperaba:</span> {e.expected}</p>
            <p><span className="text-slate-500">Qué me haría salir:</span> {e.exit_condition}</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {[3, 6, 12].map((m) => {
                const done = e.reviews.find((r) => r.milestone_months === m);
                const due = e.review_dates[String(m)] <= today;
                if (done) return <Badge key={m} tone="green">Revisión {m} meses hecha</Badge>;
                if (due)
                  return (
                    <Button key={m} variant="secondary" onClick={() => setReview({ id: e.id, m, text: "", learned: "" })}>
                      Hacer revisión de {m} meses
                    </Button>
                  );
                return <Badge key={m}>Revisión {m} meses: {formatDate(e.review_dates[String(m)])}</Badge>;
              })}
            </div>
            {e.reviews.map((r) => (
              <p key={r.milestone_months} className="mt-2 rounded-lg bg-slate-50 p-2">
                <strong>{r.milestone_months} meses:</strong> {r.what_happened}
                {r.learned && <> · Aprendí: {r.learned}</>}
              </p>
            ))}
            {review?.id === e.id && (
              <div className="mt-3 space-y-2">
                <Field label={`¿Qué pasó en estos ${review.m} meses?`}>
                  <TextArea value={review.text} onChange={(x) => setReview({ ...review, text: x.target.value })} />
                </Field>
                <Field label="¿Qué aprendiste? (opcional)">
                  <TextArea value={review.learned} onChange={(x) => setReview({ ...review, learned: x.target.value })} />
                </Field>
                <Button
                  disabled={!review.text}
                  onClick={async () => {
                    try {
                      await post(`/journal/${e.id}/reviews`, { milestone_months: review.m, what_happened: review.text, learned: review.learned || null });
                      setReview(null);
                      list.reload();
                    } catch (err) {
                      setError(err as ApiError);
                    }
                  }}
                >
                  Guardar revisión
                </Button>
              </div>
            )}
          </li>
        ))}
      </ul>
      <ErrorBox error={error} />
      {open ? (
        <form onSubmit={create} className="mt-4 grid gap-3 rounded-xl bg-slate-50 p-3 sm:grid-cols-2">
          <Field label="Decisión">
            <TextInput required value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} placeholder="Ej.: Abrir CDT a 1 año" />
          </Field>
          <Field label="Fecha">
            <TextInput type="date" required value={f.decision_date} onChange={(e) => setF({ ...f, decision_date: e.target.value })} />
          </Field>
          <Field label="Inversión relacionada (opcional)">
            <Select value={f.position_id} onChange={(e) => setF({ ...f, position_id: e.target.value })}>
              <option value="">Ninguna</option>
              {positions.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </Select>
          </Field>
          <div className="sm:col-span-2 grid gap-3">
            <Field label="¿Por qué lo decides?"><TextArea required value={f.why} onChange={(e) => setF({ ...f, why: e.target.value })} /></Field>
            <Field label="¿Qué esperas que pase?"><TextArea required value={f.expected} onChange={(e) => setF({ ...f, expected: e.target.value })} /></Field>
            <Field label="¿Qué te haría salir o cambiar de opinión?"><TextArea required value={f.exit_condition} onChange={(e) => setF({ ...f, exit_condition: e.target.value })} /></Field>
          </div>
          <div className="flex gap-2">
            <Button type="submit">Guardar en el diario</Button>
            <Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancelar</Button>
          </div>
        </form>
      ) : (
        <Button variant="secondary" className="mt-4" onClick={() => setOpen(true)}>
          Nueva entrada
        </Button>
      )}
    </Card>
  );
}

function Portfolio() {
  const summary = useApi<PortfolioSummary>("/portfolio/summary");
  const positions = useApi<Position[]>("/portfolio/positions");
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<string | null>(null);
  const reload = () => {
    summary.reload();
    positions.reload();
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold">Mi portafolio</h1>
        <p className="text-sm text-slate-600">
          La app nunca compra ni vende por ti. Aquí registras lo que invertiste por tu cuenta para hacerle seguimiento.
        </p>
      </div>

      {summary.data && (
        <Card title="Resumen">
          <p className="text-3xl font-semibold"><Money value={summary.data.total} /></p>
          <p className="text-sm text-slate-600">{summary.data.note}</p>
          {summary.data.usd_count > 0 && (
            <p className="mt-1 text-sm text-slate-700">
              {summary.data.usd_share === null ? "Además" : "Incluye"}: USD {summary.data.usd_total.toLocaleString("es-CO")} en {summary.data.usd_count} posición(es)
              {summary.data.trm && <> · TRM {formatCOP(summary.data.trm.value)} del {formatDate(summary.data.trm.as_of)}</>}.
            </p>
          )}
          {Object.keys(summary.data.by_type).length > 0 && (
            <ul className="mt-3 space-y-2">
              {Object.entries(summary.data.by_type).map(([k, v]) => (
                <li key={k} className="text-sm">
                  <div className="flex justify-between"><span>{PRODUCT_LABELS[k]}</span><span><Money value={v.amount} /> · {formatPct(v.share, 0)}</span></div>
                  <div className="mt-1 h-2 rounded-full bg-slate-100"><div className="h-2 rounded-full bg-teal-600" style={{ width: `${v.share * 100}%` }} /></div>
                </li>
              ))}
            </ul>
          )}
          {summary.data.warnings.map((w, i) => (
            <div key={i} className="mt-3">
              <Notice tone="amber">
                {w.code === "supera_fogafin" ? (
                  <>
                    En «{w.entity}» tienes <Money value={w.amount} /> en depósitos: <Money value={w.excess} /> quedarían por fuera del{" "}
                    <Term k="fogafin">seguro de Fogafín</Term>. Considera repartir entre entidades.
                  </>
                ) : w.code === "supera_limite_usd" ? (
                  <>Tienes {formatPct(w.share ?? 0, 0)} en dólares: supera tu límite de exposición al dólar.</>
                ) : (
                  <>«{w.name}» representa {formatPct(w.share ?? 0, 0)} del total y supera tu límite por activo.</>
                )}
              </Notice>
            </div>
          ))}
        </Card>
      )}

      {(summary.data?.speculative_plans ?? []).map((s) => (
        <Card key={s.position_id} title={`«${s.name}» ha caído ${formatPct(Math.abs(s.change), 0)}`}>
          <p className="text-sm text-slate-700">Antes de hacer algo, lee lo que escribiste con calma cuando empezaste:</p>
          <dl className="mt-2 space-y-2 text-sm">
            <div><dt className="font-medium">Por qué entraste</dt><dd className="text-slate-700">{s.why ?? "No quedó registrado en tu diario."}</dd></div>
            <div><dt className="font-medium">Cuándo dijiste que saldrías</dt><dd className="whitespace-pre-line text-slate-700">{s.exit_condition ?? "No quedó registrado en tu diario."}</dd></div>
          </dl>
          <p className="mt-3 text-sm text-slate-600">Poner más dinero para recuperarte aumenta lo que puedes perder.</p>
        </Card>
      ))}

      <Card title="Inversiones registradas">
        {positions.loading && <Loading />}
        <ul className="space-y-3">
          {(positions.data ?? []).map((p) => (
            <li key={p.id} className="rounded-xl border border-slate-200 p-3 text-sm">
              {editing === p.id ? (
                <PositionForm id={p.id} initial={toForm(p)} onSaved={() => { setEditing(null); reload(); }} onCancel={() => setEditing(null)} />
              ) : (
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <p className="font-medium">
                      {p.name} <Badge tone={p.status === "activa" ? "teal" : "slate"}>{p.status}</Badge>
                    </p>
                    <p className="text-slate-600">
                      {PRODUCT_LABELS[p.product_type]}{p.entity ? ` · ${p.entity}` : ""} · {p.currency === "USD" ? `USD ${Number(p.amount_invested).toLocaleString("es-CO")}` : <Money value={p.amount_invested} />}
                      {p.rate_ea !== null && <> · {formatPct(p.rate_ea, 2)} EA</>}
                    </p>
                    <p className="text-slate-500">
                      Desde {formatDate(p.start_date)}{p.maturity_date && <> · vence {formatDate(p.maturity_date)}</>}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <Button variant="secondary" onClick={() => setEditing(p.id)}>Editar</Button>
                    <Button variant="danger" onClick={async () => { if (confirm("¿Eliminar este registro?")) { await del(`/portfolio/positions/${p.id}`); reload(); } }}>
                      Eliminar
                    </Button>
                  </div>
                </div>
              )}
            </li>
          ))}
        </ul>
        {adding ? (
          <div className="mt-4 rounded-xl bg-slate-50 p-3">
            <PositionForm initial={EMPTY_POS} onSaved={() => { setAdding(false); reload(); }} onCancel={() => setAdding(false)} />
          </div>
        ) : (
          <Button className="mt-4" onClick={() => setAdding(true)}>Registrar una inversión</Button>
        )}
      </Card>

      <Journal positions={positions.data ?? []} />
    </div>
  );
}

export default function Page() {
  return (
    <AppShell>
      <Portfolio />
    </AppShell>
  );
}
