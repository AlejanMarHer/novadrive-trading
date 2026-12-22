"use client";
// Secciones de Ajustes de la Fase 2: Telegram, fuentes, copias y tareas automáticas.
import { useState } from "react";
import { api, ApiError, download, post, useApi } from "@/lib/api";
import { formatDate, formatDateTime, localToday } from "@/lib/format";
import type { SystemStatus } from "@/lib/types";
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

interface Backup { id: string; status: "ok" | "error"; detail: string | null; size_bytes: number | null; rows: number; created_at: string }

export function BackupsSection({ configured }: { configured: boolean }) {
  const list = useApi<Backup[]>("/backups");
  const a = useAction();
  return (
    <Card title="Copias de seguridad" id="copias">
      <p className="text-sm text-slate-600">Cada semana se guarda una copia cifrada fuera de la base de datos. También puedes descargar tus datos cuando quieras.</p>
      {!configured && <div className="mt-3"><Notice tone="amber">Las copias automáticas aún no están configuradas en el servidor.</Notice></div>}
      <div className="mt-3 flex flex-wrap gap-2">
        <Button variant="secondary" disabled={!!a.busy || !configured} onClick={() => a.run("create", async () => { try { await post("/backups", {}); return "Copia creada y comprobada."; } finally { list.reload(); } })}>{a.busy === "create" ? "Creando…" : "Hacer una copia ahora"}</Button>
        <Button variant="secondary" disabled={!!a.busy} onClick={() => a.run("export", async () => { await download("/export", `mis-datos-${localToday()}.json`); return "Descargado. Guárdalo en un lugar seguro: no va cifrado."; })}>Descargar mis datos</Button>
      </div>
      {a.view}
      <ul className="mt-2 divide-y divide-slate-100">
        {(list.data ?? []).slice(0, 8).map((b) => (
          <li key={b.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
            <span>{formatDateTime(b.created_at)} {b.status === "ok" ? <span className="text-slate-500">· {b.rows} registros</span> : <span className="text-rose-800">· {b.detail}</span>}</span>
            {b.status === "ok" ? <Button variant="ghost" onClick={() => a.run(b.id, async () => { await download(`/backups/${b.id}/file`, `copia-${b.created_at.slice(0, 10)}.iia`); return "Copia cifrada descargada."; })}>Descargar</Button> : <Badge tone="rose">Falló</Badge>}
          </li>
        ))}
      </ul>
    </Card>
  );
}

const JOB: Record<string, string> = { fuente: "Actualizar fuente", avisos: "Revisar avisos", resumen: "Resumen diario", enviar: "Enviar por Telegram", copia: "Copia de seguridad", limpieza: "Limpieza" };
interface Run { id: number; kind: string; status: string; detail: string | null; started_at: string }

export function SystemSection({ status, error, reload }: { status: SystemStatus | null; error: ApiError | null; reload: () => void }) {
  const [open, setOpen] = useState(false);
  const runs = useApi<Run[]>(open ? "/job-runs" : null);
  return (
    <Card title="Estado del sistema" id="sistema">
      {!status ? <ErrorBox error={error} onRetry={reload} /> : (
        <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
          <dt className="text-slate-500">Base de datos</dt><dd>Funcionando</dd>
          <dt className="text-slate-500">Tareas automáticas</dt>
          <dd>{status.worker.ok ? "Funcionando" : "Sin señal reciente"} <span className="text-slate-500">({formatDateTime(status.worker.last_run_at)})</span></dd>
          {status.worker.last_error && <><dt className="text-slate-500">Último problema</dt><dd>{status.worker.last_error}</dd></>}
          <dt className="text-slate-500">Parámetros pendientes</dt><dd>{status.parameters_pending.length}</dd>
          <dt className="text-slate-500">Gasto de IA</dt><dd>$0 (la IA llega en la Fase 3)</dd>
          <dt className="text-slate-500">Fase</dt><dd>{status.phase}</dd>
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
