"use client";
// Listas editables de deudas y objetivos. Se guardan de inmediato en el backend.
import { useState } from "react";
import { Term } from "@/components/Term";
import { Badge, Button, ErrorBox, Field, MoneyInput, PctInput, Select, TextInput, Money } from "@/components/ui";
import { ApiError, del, post, useApi } from "@/lib/api";
import { formatDate, formatPct } from "@/lib/format";
import { DEBT_LABELS, type Debt, type Goal } from "@/lib/types";

export function DebtsEditor() {
  const list = useApi<Debt[]>("/debts");
  const [form, setForm] = useState({ name: "", kind: "tarjeta_credito", balance: null as number | null, rate: null as number | null, payment: null as number | null });
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await post("/debts", { name: form.name, kind: form.kind, balance: form.balance ?? 0, rate_ea: form.rate ?? 0, monthly_payment: form.payment ?? 0 });
      setForm({ name: "", kind: "tarjeta_credito", balance: null, rate: null, payment: null });
      await list.reload();
    } catch (err) {
      setError(err as ApiError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      {(list.data ?? []).length === 0 ? (
        <p className="text-sm text-slate-600">No tienes deudas registradas. Si no tienes, puedes seguir.</p>
      ) : (
        <ul className="space-y-2">
          {list.data!.map((d) => (
            <li key={d.id} className="flex items-center justify-between gap-2 rounded-xl border border-slate-200 p-3 text-sm">
              <span>
                <strong>{d.name}</strong> · {DEBT_LABELS[d.kind]}
                <span className="block text-slate-600">
                  Saldo <Money value={d.balance} /> · {formatPct(d.rate_ea)} EA · cuota <Money value={d.monthly_payment} />
                </span>
              </span>
              <Button variant="danger" onClick={async () => { await del(`/debts/${d.id}`); list.reload(); }} aria-label={`Eliminar ${d.name}`}>
                Quitar
              </Button>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={add} className="grid gap-3 rounded-xl bg-slate-50 p-3 sm:grid-cols-2">
        <Field label="Nombre">
          <TextInput required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Ej.: Tarjeta Banco X" />
        </Field>
        <Field label="Tipo">
          <Select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}>
            {Object.entries(DEBT_LABELS).map(([k, v]) => (
              <option key={k} value={k}>{v}</option>
            ))}
          </Select>
        </Field>
        <Field label="Saldo pendiente">
          <MoneyInput value={form.balance} onChange={(v) => setForm({ ...form, balance: v })} />
        </Field>
        <Field label={<Term k="tasa_ea">Tasa efectiva anual (EA)</Term>} hint="Aparece en tu extracto como «tasa E.A.». Si solo ves la mensual, pregúntale al banco por la EA.">
          <PctInput value={form.rate} onChange={(v) => setForm({ ...form, rate: v })} placeholder="Ej.: 28,5" />
        </Field>
        <Field label="Cuota mensual">
          <MoneyInput value={form.payment} onChange={(v) => setForm({ ...form, payment: v })} />
        </Field>
        <div className="flex items-end">
          <Button type="submit" variant="secondary" disabled={busy || !form.name || form.balance === null || form.rate === null}>
            Agregar deuda
          </Button>
        </div>
        <div className="sm:col-span-2"><ErrorBox error={error} /></div>
      </form>
    </div>
  );
}

const PRIORITY = { 1: "Alta", 2: "Media", 3: "Baja" } as Record<number, string>;

export function GoalsEditor() {
  const list = useApi<Goal[]>("/goals");
  const [form, setForm] = useState({ name: "", amount: null as number | null, date: "", priority: 2, saved: null as number | null });
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await post("/goals", { name: form.name, target_amount: form.amount, target_date: form.date, priority: form.priority, current_saved: form.saved ?? 0 });
      setForm({ name: "", amount: null, date: "", priority: 2, saved: null });
      await list.reload();
    } catch (err) {
      setError(err as ApiError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      {(list.data ?? []).length === 0 ? (
        <p className="text-sm text-slate-600">Aún no tienes objetivos. Ejemplo: «Cuota inicial de vivienda, $40.000.000, en 4 años».</p>
      ) : (
        <ul className="space-y-2">
          {list.data!.map((g) => (
            <li key={g.id} className="flex items-center justify-between gap-2 rounded-xl border border-slate-200 p-3 text-sm">
              <span>
                <strong>{g.name}</strong> <Badge>{PRIORITY[g.priority]}</Badge>
                <span className="block text-slate-600">
                  <Money value={g.target_amount} /> para el {formatDate(g.target_date)} · ahorrado <Money value={g.current_saved} />
                </span>
              </span>
              <Button variant="danger" onClick={async () => { await del(`/goals/${g.id}`); list.reload(); }} aria-label={`Eliminar ${g.name}`}>
                Quitar
              </Button>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={add} className="grid gap-3 rounded-xl bg-slate-50 p-3 sm:grid-cols-2">
        <Field label="Objetivo">
          <TextInput required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Ej.: Cuota inicial de vivienda" />
        </Field>
        <Field label="Monto que necesitas">
          <MoneyInput value={form.amount} onChange={(v) => setForm({ ...form, amount: v })} />
        </Field>
        <Field label="¿Para cuándo?">
          <TextInput type="date" required value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} />
        </Field>
        <Field label="Prioridad">
          <Select value={form.priority} onChange={(e) => setForm({ ...form, priority: Number(e.target.value) })}>
            <option value={1}>Alta</option>
            <option value={2}>Media</option>
            <option value={3}>Baja</option>
          </Select>
        </Field>
        <Field label="¿Cuánto llevas ahorrado para esto?" hint="Opcional. No incluyas tu fondo de emergencia.">
          <MoneyInput value={form.saved} onChange={(v) => setForm({ ...form, saved: v })} />
        </Field>
        <div className="flex items-end">
          <Button type="submit" variant="secondary" disabled={busy || !form.name || !form.amount || !form.date}>
            Agregar objetivo
          </Button>
        </div>
        <div className="sm:col-span-2"><ErrorBox error={error} /></div>
      </form>
    </div>
  );
}
