"use client";
import { useEffect, useState } from "react";
import { useApi } from "@/lib/api";
import { signOut } from "@/lib/auth";
import { formatDateTime } from "@/lib/format";
import { getIdleMinutes, IDLE_OPTIONS, setIdleMinutes } from "@/lib/idle";
import { signupsOpen } from "@/lib/supabase";
import type { Me } from "@/lib/types";
import { Badge, Button, Card, ErrorBox, Field, Loading, Notice, Select } from "./ui";

const ACTION: Record<string, string> = {
  abrir: "Abriste", actualizar: "Cambiaste", agregar: "Agregaste", archivar: "Archivaste", avanzar: "Avanzaste en", calcular: "Calculaste", cerrar: "Cerraste", completar: "Completaste",
  confirmar: "Confirmaste", crear: "Creaste", division_acciones: "Ajustaste por división", eliminar: "Eliminaste", exportar: "Descargaste", importar: "Cargaste por CSV",
  probar: "Probaste", quitar: "Quitaste", registrar: "Registraste", responder: "Respondiste", revisar: "Revisaste",
};
const ENTITY: Record<string, string> = {
  alert_preferences: "las preferencias de alertas", app_parameters: "un parámetro", investor_profiles: "tu perfil", portfolio_positions: "una inversión del portafolio",
  assets: "un activo de la lista", cdt_offers_manual: "una oferta de CDT", financial_diagnostics: "tu diagnóstico", practice_positions: "una práctica del laboratorio",
  decision_guides: "una guía", learning_progress: "una lección", user_limits: "tus límites", backup_files: "una copia de seguridad", todos: "todos tus datos",
  macro_indicators: "un dato económico", ofertas_cdt: "ofertas de CDT", indicadores: "datos económicos", decision_journal: "una decisión del diario", risk_questionnaire_responses: "el cuestionario de riesgo", goals: "un objetivo", debts: "una deuda",
};
interface Item { id: number; action: string; entity: string; created_at: string }

function Activity() {
  const q = useApi<Item[]>("/activity");
  if (!q.data) return q.error ? <ErrorBox error={q.error} onRetry={q.reload} /> : <Loading />;
  return (
    <>
      <p className="mt-2 text-xs text-slate-500">Si ves algo que no hiciste, cierra la sesión en todos los dispositivos y cambia tu contraseña en Supabase.</p>
      <ul className="mt-1 divide-y divide-slate-100">
        {q.data.map((i) => (
          <li key={i.id} className="py-2">
            {ACTION[i.action] ?? i.action} {ENTITY[i.entity] ?? `datos (${i.entity})`} <span className="text-slate-500">· {formatDateTime(i.created_at)}</span>
          </li>
        ))}
      </ul>
    </>
  );
}

export function SecuritySection({ me }: { me: Me }) {
  const [idle, setIdle] = useState<number | null>(null);
  const [open, setOpen] = useState<boolean | null>(null);
  const [showActivity, setShowActivity] = useState(false);
  useEffect(() => {
    setIdle(getIdleMinutes());
    signupsOpen().then(setOpen);
  }, []);
  return (
    <Card title="Seguridad" id="seguridad">
      <div className="space-y-3 text-sm text-slate-700">
        <p className="break-words">Sesión: {me.email}</p>
        <p className="flex flex-wrap items-center gap-2">Verificación en dos pasos <Badge tone={me.mfa === "aal2" ? "green" : "amber"}>{me.mfa === "aal2" ? "Activa" : "Pendiente"}</Badge></p>
        <p className="flex flex-wrap items-center gap-2">Registro de otras personas <Badge tone={open === null ? "slate" : open ? "amber" : "green"}>{open === null ? "Sin comprobar" : open ? "Abierto" : "Cerrado"}</Badge></p>
        {open && (
          <Notice tone="amber">
            Otra persona podría crear una cuenta, aunque la app no la dejaría entrar ni ver nada: solo tu correo está autorizado. Ciérralo en Supabase →
            Authentication → Sign In / Providers → apaga <strong>Allow new users to sign up</strong>.
          </Notice>
        )}
        {idle !== null && (
          <Field label="Cerrar la sesión si no uso la app durante" hint="Se guarda solo en este dispositivo. En uno compartido, elige 30 minutos.">
            <Select value={idle} onChange={(e) => { const m = Number(e.target.value); setIdleMinutes(m); setIdle(m); }}>
              {IDLE_OPTIONS.map((o) => <option key={o.minutes} value={o.minutes}>{o.label}</option>)}
            </Select>
          </Field>
        )}
        <p className="text-slate-500">La app no pide ni guarda claves bancarias, de exchanges ni de trading. Las claves de los servicios viven solo en el servidor.</p>
        <Button variant="secondary" onClick={signOut}>Cerrar sesión en todos los dispositivos</Button>
        <div>
          <Button variant="ghost" className="-ml-4" onClick={() => setShowActivity(!showActivity)}>{showActivity ? "Ocultar actividad" : "Ver actividad reciente"}</Button>
          {showActivity && <Activity />}
        </div>
      </div>
    </Card>
  );
}
