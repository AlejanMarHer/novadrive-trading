"use client";
// Secciones de Ajustes: Telegram, precios e IA, fuentes, copias y tareas automáticas.
import { useState } from "react";
import { api, ApiError, download, post, put, useApi } from "@/lib/api";
import { formatDate, formatDateTime, formatUSD, localToday } from "@/lib/format";
import type { Health, SystemStatus, Usage } from "@/lib/types";
import { SourceBadge } from "./market";
import { Badge, Button, Card, ErrorBox, Loading, Notice } from "./ui";

function useAction() {
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  async function run(key: string, fn: () => Promise<string>) {
    setBusy(key);
    setMsg("");
    setError(null);
    try {
      setMsg(await fn());
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(null);
    }
  }
  const view = (
    <>
      <p role="status" className="mt-2 text-sm text-emerald-800">{msg}</p>
      <ErrorBox error={error} />
    </>
  );
  return { busy, run, view };
}

export function TelegramSection() {
  const st = useApi<{ token: boolean; chat: boolean }>("/telegram");
  const a = useAction();
  const s = st.data;
  return (
    <Card title="Telegram" id="telegram">
      {!s ? (st.error ? <ErrorBox error={st.error} onRetry={st.reload} /> : <Loading />) : s.token && s.chat ? (
        <div className="space-y-2 text-sm">
          <Badge tone="green">Conectado</Badge>
          <p>Los avisos llegan solo a tu chat autorizado.</p>
          <Button variant="secondary" disabled={!!a.busy} onClick={() => a.run("test", async () => { await post("/telegram/test", {}); return "Mensaje enviado. Míralo en Telegram."; })}>Enviar mensaje de prueba</Button>
        </div>
      ) : (
        <div className="space-y-3 text-sm text-slate-700">
          <Badge tone="amber">{s.token ? "Falta tu chat" : "Sin conectar"}</Badge>
          <p>Es opcional: sin Telegram, las alertas quedan guardadas en la app.</p>
          <ol className="list-decimal space-y-1 pl-5">
            <li>En Telegram, abre <strong>@BotFather</strong>, escribe <code>/newbot</code> y sigue los pasos. Te dará un token.</li>
            <li>En Vercel, proyecto <strong>investment-intelligence-api</strong> → Settings → Environment Variables, guarda el token como <code>TELEGRAM_BOT_TOKEN</code>. No lo compartas ni lo pegues en un chat.</li>
            <li>Vuelve a desplegar, escríbele «hola» a tu bot y pulsa el botón de abajo para ver el número de tu chat.</li>
            <li>Guarda ese número en Vercel como <code>TELEGRAM_CHAT_ID</code> y despliega otra vez.</li>
          </ol>
          <Button variant="secondary" disabled={!s.token || !!a.busy} onClick={() => a.run("chats", async () => {
            const chats = await api<{ chat_id: string; name: string }[]>("/telegram/chats");
            return chats.length ? chats.map((c) => `${c.name}: ${c.chat_id}`).join(" · ") : "No vemos mensajes todavía. Escríbele «hola» a tu bot e intenta de nuevo.";
          })}>Buscar mi número de chat</Button>
        </div>
      )}
      {a.view}
    </Card>
  );
}

const AI_STATE: Record<Usage["ai"]["state"], { label: string; tone: "green" | "amber" | "slate" }> = {
  lista: { label: "Activada", tone: "green" },
  sin_permiso: { label: "Apagada", tone: "slate" },
  sin_clave: { label: "Sin conectar", tone: "amber" },
  sin_precio: { label: "Falta el precio del modelo", tone: "amber" },
};

/** Servicios con cupo: precios de mercado e IA. Las claves viven solo en el servidor. */
export function ServicesSection() {
  const q = useApi<Usage>("/usage");
  const a = useAction();
  const [paid, setPaid] = useState(false);
  const u = q.data;
  const setAi = (enabled: boolean) => a.run("ia", async () => {
    q.setData(await put<Usage>("/ai-settings", { enabled, paid_project: paid }));
    return enabled ? "IA activada para «Explícamelo simple»." : "IA apagada. Seguirás viendo explicaciones fijas.";
  });
  return (
    <Card title="Precios de mercado e IA" id="servicios">
      {!u ? (q.error ? <ErrorBox error={q.error} onRetry={q.reload} /> : <Loading />) : (
        <div className="divide-y divide-slate-100 text-sm text-slate-700">
          <div className="space-y-2 pb-4">
            <p className="flex flex-wrap items-center gap-2 font-medium text-slate-900">Precios de ETF y acciones (Alpha Vantage) <Badge tone={u.market.configured ? "green" : "amber"}>{u.market.configured ? "Conectado" : "Sin conectar"}</Badge></p>
            {u.market.configured
              ? <p>Consultas usadas hoy: {u.market.used_today} de {u.market.daily_cap}.</p>
              : <p>Pide una clave gratuita en alphavantage.co/support y guárdala en Vercel (proyecto <strong>investment-intelligence-api</strong>) como <code>ALPHA_VANTAGE_API_KEY</code>. Luego vuelve a desplegar. No la pegues en un chat.</p>}
            <p className="text-slate-600">La clave gratuita es para uso personal y no comercial, con 25 consultas al día. Los precios son cierres de mercado, no en vivo.</p>
          </div>
          <div className="space-y-2 py-4">
            <p className="flex flex-wrap items-center gap-2 font-medium text-slate-900">Cuentas de empresas (SEC) <Badge tone={u.reports.configured ? "green" : "amber"}>{u.reports.configured ? "Listo" : "Sin configurar"}</Badge></p>
            {!u.reports.configured && <p>Solo hace falta si quieres seguir acciones. La entidad pide un nombre y un correo de contacto: escríbelos en Vercel como <code>SEC_EDGAR_USER_AGENT</code>, por ejemplo «Mi app personal correo@ejemplo.com».</p>}
          </div>
          <div className="space-y-3 pt-4">
            <p className="flex flex-wrap items-center gap-2 font-medium text-slate-900">IA para «Explícamelo simple» (Gemini) <Badge tone={AI_STATE[u.ai.state].tone}>{AI_STATE[u.ai.state].label}</Badge></p>
            <p>Es opcional. Solo redacta: los cálculos los hace la app y cada cifra se revisa antes de mostrarla.</p>
            <p>Gasto de este mes: {formatUSD(u.ai.spent_month_usd)} de un tope de {formatUSD(u.ai.monthly_cap_usd)} · {u.ai.calls_month} consultas.</p>
            {u.ai.state === "sin_clave" && <p>Usa un proyecto de Google con facturación y un tope de gasto. Guarda la clave en Vercel como <code>GEMINI_API_KEY</code> y vuelve a desplegar.</p>}
            {u.ai.state === "sin_permiso" && (
              <>
                <label className="flex gap-3 rounded-xl border border-slate-200 p-3">
                  <input type="checkbox" className="mt-0.5 h-5 w-5 shrink-0 accent-teal-700" checked={paid} onChange={(e) => setPaid(e.target.checked)} />
                  <span>Mi clave es de un proyecto con facturación. Entiendo que se enviarán a Google montos y porcentajes de mi diagnóstico, sin mi nombre ni mi correo.</span>
                </label>
                <Button variant="secondary" disabled={!paid || !!a.busy} onClick={() => setAi(true)}>Activar la IA</Button>
              </>
            )}
            {u.ai.enabled && <Button variant="secondary" disabled={!!a.busy} onClick={() => setAi(false)}>Apagar la IA</Button>}
          </div>
        </div>
      )}
      {a.view}
    </Card>
  );
}

export function SourcesSection({ status, reload }: { status: SystemStatus | null; reload: () => void }) {
  const a = useAction();
  return (
    <Card title="Fuentes de datos" id="fuentes">
      {!status ? <Loading /> : (
        <ul className="divide-y divide-slate-100">
          {status.external_sources.map((s) => (
            <li key={s.key} className="py-3 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <a href={s.url} target="_blank" rel="noreferrer noopener" className="font-medium underline">{s.label}</a>
                <SourceBadge source={s} />
              </div>
              {s.key !== "banrep" && <p className="text-xs text-slate-500">Dato del {formatDate(s.data_as_of)} · última consulta {formatDateTime(s.last_success_at)}</p>}
              {s.last_error && <p className="mt-1 text-xs text-amber-900">{s.last_error}</p>}
              {s.key !== "banrep" && (
                <Button variant="ghost" className="-ml-4" disabled={!!a.busy} onClick={() => a.run(s.key, async () => {
                  try {
                    const r = await post<{ as_of: string }>(`/sources/${s.key}/refresh`, {});
                    return `Actualizado: dato del ${formatDate(r.as_of)}.`;
                  } finally {
                    reload();
                  }
                })}>{a.busy === s.key ? "Consultando…" : "Actualizar"}</Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {a.view}
    </Card>
  );
}

interface Backup {
  id: string; status: "ok" | "error"; detail: string | null; size_bytes: number | null; rows: number; created_at: string;
  restore: { status: "ok" | "error"; detail: string; tested_at: string } | null;
}

export function BackupsSection({ configured }: { configured: boolean }) {
  const list = useApi<Backup[]>("/backups");
  const a = useAction();
  return (
    <Card title="Copias de seguridad" id="copias">
      <p className="text-sm text-slate-600">Cada semana se guarda una copia cifrada fuera de la base de datos. Una vez al mes la app comprueba que la última se puede restaurar completa, sin tocar tus datos.</p>
      {!configured && <div className="mt-3"><Notice tone="amber">Las copias automáticas aún no están configuradas en el servidor.</Notice></div>}
      <div className="mt-3 flex flex-wrap gap-2">
        <Button variant="secondary" disabled={!!a.busy || !configured} onClick={() => a.run("create", async () => { try { await post("/backups", {}); return "Copia creada y comprobada."; } finally { list.reload(); } })}>{a.busy === "create" ? "Creando…" : "Hacer una copia ahora"}</Button>
        <Button variant="secondary" disabled={!!a.busy} onClick={() => a.run("export", async () => { await download("/export", `mis-datos-${localToday()}.json`); return "Descargado. Guárdalo en un lugar seguro: no va cifrado."; })}>Descargar mis datos</Button>
      </div>
      {a.view}
      <ul className="mt-2 divide-y divide-slate-100">
        {(list.data ?? []).slice(0, 8).map((b) => (
          <li key={b.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
            <span className="min-w-0">{formatDateTime(b.created_at)} {b.status === "ok" ? <span className="text-slate-500">· {b.rows} registros</span> : <span className="text-rose-800">· {b.detail}</span>}
              {b.restore && <span className={`block text-xs ${b.restore.status === "ok" ? "text-emerald-800" : "text-rose-800"}`}>{b.restore.status === "ok" ? "Probada" : "La prueba falló"} el {formatDateTime(b.restore.tested_at)}: {b.restore.detail}</span>}
            </span>
            {b.status === "ok" ? <span className="-ml-4 flex sm:ml-0"><Button variant="ghost" disabled={!!a.busy} onClick={() => a.run(`t${b.id}`, async () => {
              const r = await post<Backup>(`/backups/${b.id}/test`, {});
              list.reload();
              return r.restore?.status === "ok" ? `La copia se abrió y se cargó completa: ${r.restore.detail}. Tus datos no se tocaron.` : `La prueba falló: ${r.restore?.detail}. Haz una copia nueva.`;
            })}>{a.busy === `t${b.id}` ? "Probando…" : "Probar"}</Button><Button variant="ghost" disabled={!!a.busy} onClick={() => a.run(b.id, async () => { await download(`/backups/${b.id}/file`, `copia-${b.created_at.slice(0, 10)}.iia`); return "Copia cifrada descargada."; })}>Descargar</Button></span> : <Badge tone="rose">Falló</Badge>}
          </li>
        ))}
      </ul>
    </Card>
  );
}

const JOB: Record<string, string> = { fuente: "Actualizar fuente", avisos: "Revisar avisos", resumen: "Resumen diario", enviar: "Enviar por Telegram", copia: "Copia de seguridad", limpieza: "Limpieza", precio: "Precio de cierre", evaluacion: "Historia de ETF y acciones", reportes: "Reportes de empresas", restauracion: "Prueba de restauración", lab_velas: "Precios del laboratorio", lab_historia: "Historia del laboratorio", lab_senales: "Señales del laboratorio", lab_prueba: "Prueba con historia", lab_cotizacion: "Segunda fuente de precios" }
const HEALTH = { ok: { tone: "green", label: "Bien" }, opcional: { tone: "slate", label: "Opcional" }, aviso: { tone: "amber", label: "Revisar" }, problema: { tone: "rose", label: "Problema" } } as const;
interface Run { id: number; kind: string; status: string; detail: string | null; started_at: string }

export function SystemSection({ status, error, reload }: { status: SystemStatus | null; error: ApiError | null; reload: () => void }) {
  const [open, setOpen] = useState(false);
  const runs = useApi<Run[]>(open ? "/job-runs" : null);
  const health = useApi<Health>("/system/health");
  return (
    <Card title="Estado del sistema" id="sistema">
      {!health.data ? (health.error ? <ErrorBox error={health.error} onRetry={health.reload} /> : <Loading />) : (
        <>
          <p className="text-sm text-slate-600">{{ ok: "Todo funciona.", aviso: "Funciona, con algo por revisar.", problema: "Algo dejó de funcionar. Mira qué hacer:" }[health.data.status]}</p>
          <ul className="mt-2 divide-y divide-slate-100 text-sm">
            {health.data.checks.map((c) => (
              <li key={c.key} className="py-2.5">
                <div className="flex items-center justify-between gap-2"><span className="font-medium">{c.label}</span><Badge tone={HEALTH[c.status].tone}>{HEALTH[c.status].label}</Badge></div>
                <p className="mt-0.5 text-slate-600">{c.message} {c.link && c.status !== "ok" && <a href={c.link} className="text-teal-800 underline">Ver</a>}</p>
              </li>
            ))}
          </ul>
        </>
      )}
      {!status ? <ErrorBox error={error} onRetry={reload} /> : (
        <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 border-t border-slate-100 pt-3 text-sm">
          <dt className="text-slate-500">Última tarea</dt><dd>{formatDateTime(status.worker.last_run_at)}</dd>
          {status.worker.last_error && <><dt className="text-slate-500">Último problema</dt><dd>{status.worker.last_error}</dd></>}
          <dt className="text-slate-500">Parámetros pendientes</dt><dd>{status.parameters_pending.length}</dd>
        </dl>
      )}
      <Button variant="ghost" className="-ml-4 mt-2" onClick={() => setOpen(!open)}>{open ? "Ocultar historial" : "Ver últimas tareas"}</Button>
      {open && (runs.data ? (
        <ul className="divide-y divide-slate-100 text-sm">
          {runs.data.map((r) => <li key={r.id} className="py-2"><Badge tone={r.status === "hecha" ? "green" : "rose"}>{r.status}</Badge> {JOB[r.kind] ?? r.kind} <span className="text-slate-500">· {formatDateTime(r.started_at)}{r.detail && ` · ${r.detail}`}</span></li>)}
        </ul>
      ) : <Loading />)}
    </Card>
  );
}
