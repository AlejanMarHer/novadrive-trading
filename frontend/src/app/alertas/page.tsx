"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, ErrorBox, Field, Loading, Notice, Select } from "@/components/ui";
import { ApiError, post, put, useApi } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { AlertItem } from "@/lib/types";

const KIND: Record<AlertItem["kind"], { label: string; tone: "rose" | "teal" | "slate" | "amber" }> = {
  riesgo: { label: "Riesgo", tone: "rose" },
  prioritaria: { label: "Prioritaria", tone: "amber" },
  seguimiento: { label: "Seguimiento", tone: "teal" },
  resumen: { label: "Resumen", tone: "slate" },
  sistema: { label: "Sistema", tone: "slate" },
};
const DELIVERY: Record<string, string> = { enviada: "Enviada por Telegram", enviando: "Envío sin confirmar", error: "No se pudo enviar por Telegram", omitida: "Solo en la app" };

interface Prefs { telegram_enabled: boolean; daily_summary: boolean; daily_summary_hour: number; risk_alerts: boolean; follow_up_alerts: boolean; opportunity_alerts: boolean; max_per_day: number }

const hourLabel = (h: number) => `${h % 12 || 12}:00 ${h < 12 ? "a. m." : "p. m."}`;

function Preferences() {
  const q = useApi<Prefs>("/alert-preferences");
  const [p, setP] = useState<Prefs | null>(null);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => setP(q.data), [q.data]);
  if (!p) return <Card title="Preferencias">{q.error ? <ErrorBox error={q.error} onRetry={q.reload} /> : <Loading />}</Card>;
  const check = (key: "telegram_enabled" | "daily_summary" | "risk_alerts" | "follow_up_alerts" | "opportunity_alerts", label: string) => (
    <label className="flex min-h-11 items-center gap-3 text-sm">
      <input type="checkbox" className="h-5 w-5 accent-teal-700" checked={p[key]} onChange={(e) => setP({ ...p, [key]: e.target.checked })} />
      {label}
    </label>
  );
  async function save() {
    setMsg("");
    setError(null);
    try {
      q.setData(await put<Prefs>("/alert-preferences", p));
      setMsg("Preferencias guardadas.");
    } catch (e) {
      setError(e as ApiError);
    }
  }
  return (
    <Card title="Preferencias" id="preferencias">
      {check("telegram_enabled", "Enviarme avisos por Telegram")}
      {check("daily_summary", "Un resumen al día")}
      {check("follow_up_alerts", "Vencimientos, guías listas y revisiones del diario")}
      {check("risk_alerts", "Riesgos sobre lo que tengo registrado")}
      {check("opportunity_alerts", "ETF que cumplen muy bien los criterios (solo con el semáforo en verde)")}
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <Field label="Hora del resumen" hint="Puede llegar hasta 45 minutos después.">
          <Select value={p.daily_summary_hour} onChange={(e) => setP({ ...p, daily_summary_hour: Number(e.target.value) })}>
            {Array.from({ length: 18 }, (_, i) => i + 5).map((h) => <option key={h} value={h}>{hourLabel(h)}</option>)}
          </Select>
        </Field>
        <Field label="Máximo de mensajes al día">
          <Select value={p.max_per_day} onChange={(e) => setP({ ...p, max_per_day: Number(e.target.value) })}>
            {[1, 2, 3, 5, 10, 20].map((n) => <option key={n} value={n}>{n}</option>)}
          </Select>
        </Field>
      </div>
      <div className="mt-3 flex items-center gap-3"><Button onClick={save}>Guardar</Button><span role="status" className="text-sm text-emerald-800">{msg}</span></div>
      <ErrorBox error={error} />
      <p className="mt-3 text-xs text-slate-500">Los mensajes de Telegram no incluyen montos. Telegram se conecta en <Link className="underline" href="/configuracion#telegram">Ajustes</Link>.</p>
    </Card>
  );
}

function Alerts() {
  const q = useApi<{ unread: number; alerts: AlertItem[] }>("/alerts");
  const [filter, setFilter] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  const rows = (q.data?.alerts ?? []).filter((a) => !filter || a.kind === filter);
  async function read(path: string) {
    try {
      await post(path, {});
      q.reload();
    } catch (e) {
      setError(e as ApiError);
    }
  }
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold">Alertas</h1>
        <p className="text-sm text-slate-600">Recordatorios y avisos sobre lo que registraste. Ninguno te pide decidir rápido.</p>
      </div>
      <div className="flex flex-wrap items-end justify-between gap-2">
        <Field label="Mostrar">
          <Select value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">Todas</option>
            <option value="riesgo">Riesgo</option>
            <option value="prioritaria">Prioritarias</option>
            <option value="seguimiento">Seguimiento</option>
            <option value="resumen">Resúmenes</option>
          </Select>
        </Field>
        {(q.data?.unread ?? 0) > 0 && <Button variant="secondary" onClick={() => read("/alerts/read-all")}>Marcar todas como leídas</Button>}
      </div>
      <ErrorBox error={q.error ?? error} onRetry={q.reload} />
      {q.loading && !q.data && <Loading />}
      {q.data && rows.length === 0 && <Notice>No hay alertas. Eso es buena noticia.</Notice>}
      <ul className="space-y-3">
        {rows.map((a) => (
          <li key={a.id} className={`rounded-2xl border bg-white p-4 shadow-sm ${a.read ? "border-slate-200" : "border-teal-400"}`}>
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={KIND[a.kind].tone}>{KIND[a.kind].label}</Badge>
              {!a.read && <Badge tone="teal">Sin leer</Badge>}
            </div>
            <p className="mt-2 font-medium">{a.title}</p>
            <p className="text-sm text-slate-700">{a.body}</p>
            <p className="mt-2 text-xs text-slate-500">
              {a.source} · {formatDateTime(a.data_as_of ?? a.created_at)}
              {a.delivery && <> · {DELIVERY[a.delivery.status]}{a.delivery.status !== "enviada" && a.delivery.detail && ` (${a.delivery.detail})`}</>}
            </p>
            <div className="mt-2 flex flex-wrap gap-2">
              {a.link && a.link !== "/" && <Link href={a.link} className="inline-flex min-h-11 items-center text-sm text-teal-800 underline">Ver</Link>}
              {!a.read && <Button variant="ghost" onClick={() => read(`/alerts/${a.id}/read`)}>Marcar como leída</Button>}
            </div>
          </li>
        ))}
      </ul>
      <Preferences />
    </div>
  );
}

export default function Page() {
  return (
    <AppShell>
      <Alerts />
    </AppShell>
  );
}
