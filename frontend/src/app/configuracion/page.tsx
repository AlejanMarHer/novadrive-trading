"use client";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { Term } from "@/components/Term";
import { Badge, Button, Card, ErrorBox, Field, Loading, Money, MoneyInput, Notice, PctInput, Select, TextArea, TextInput } from "@/components/ui";
import { BackupsSection, ServicesSection, SourcesSection, SystemSection, TelegramSection } from "@/components/SystemSections";
import { LockList } from "@/components/Lab";
import { ApiError, put, useApi } from "@/lib/api";
import { signOut } from "@/lib/auth";
import { formatDate, formatPct, localToday } from "@/lib/format";
import { PROFILE_LABELS, type LabOverview, type Limits, type Me, type Parameter, type Profile, type QuestionnaireResult, type SystemStatus } from "@/lib/types";

const ORDER = ["conservador", "moderado_conservador", "moderado", "arriesgado"];

function ProfileSection({ me, reload }: { me: Me; reload: () => void }) {
  const q = useApi<QuestionnaireResult | null>("/questionnaire/latest");
  const [p, setP] = useState<Profile>(me.profile);
  const [ackLevel, setAckLevel] = useState(false);
  const [ackRisk, setAckRisk] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => setP(me.profile), [me.profile]);

  const moreAggressive = q.data && ORDER.indexOf(p.configured_risk_profile) > ORDER.indexOf(q.data.profile);
  const toIntermediate = p.experience_level === "intermedio" && me.profile.experience_level !== "intermedio";

  const lab = useApi<LabOverview>(toIntermediate ? "/lab" : null);

  async function save() {
    setError(null);
    setMsg(null);
    try {
      await put("/profile", {
        experience_level: p.experience_level,
        configured_risk_profile: p.configured_risk_profile,
        emergency_months: p.emergency_months,
        detail_mode: p.detail_mode,
        reference_capital_min: Number(p.reference_capital_min),
        reference_capital_max: Number(p.reference_capital_max),
        diagnostic_review_months: p.diagnostic_review_months,
        reflection_hours: p.reflection_hours,
        reflection_hours_speculative: p.reflection_hours_speculative,
        acknowledge_level_change: ackLevel,
        acknowledge_risk_override: Boolean(moreAggressive && ackRisk),
      });
      setMsg("Guardado. Repite tu diagnóstico para ver el efecto de los cambios.");
      reload();
    } catch (e) {
      setError(e as ApiError);
    }
  }

  return (
    <Card title="Perfil">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Nivel de experiencia">
          <Select value={p.experience_level} onChange={(e) => setP({ ...p, experience_level: e.target.value as Profile["experience_level"] })}>
            <option value="principiante">Principiante</option>
            <option value="intermedio">Intermedio</option>
          </Select>
        </Field>
        <Field label={<Term k="perfil_riesgo">Perfil de riesgo configurado</Term>}>
          <Select value={p.configured_risk_profile} onChange={(e) => setP({ ...p, configured_risk_profile: e.target.value })}>
            {ORDER.map((k) => (
              <option key={k} value={k}>{PROFILE_LABELS[k]}</option>
            ))}
          </Select>
        </Field>
        <Field label={<Term k="fondo_emergencia">Meses del fondo de emergencia</Term>} hint="Entre 3 y 12. Con ingresos variables o independientes, muchas personas prefieren 9 a 12.">
          <TextInput type="number" min={3} max={12} value={p.emergency_months} onChange={(e) => setP({ ...p, emergency_months: Number(e.target.value) })} />
        </Field>
        <Field label="Nivel de detalle">
          <Select value={p.detail_mode} onChange={(e) => setP({ ...p, detail_mode: e.target.value as Profile["detail_mode"] })}>
            <option value="simple">Simple (recomendado)</option>
            <option value="avanzado">Avanzado (muestra métricas técnicas)</option>
          </Select>
        </Field>
        <Field label="Capital de referencia: mínimo">
          <MoneyInput value={Number(p.reference_capital_min)} onChange={(v) => setP({ ...p, reference_capital_min: String(v ?? 0) })} />
        </Field>
        <Field label="Capital de referencia: máximo">
          <MoneyInput value={Number(p.reference_capital_max)} onChange={(v) => setP({ ...p, reference_capital_max: String(v ?? 0) })} />
        </Field>
        <Field label="Período de reflexión antes de invertir (horas)">
          <TextInput type="number" min={1} max={720} value={p.reflection_hours} onChange={(e) => setP({ ...p, reflection_hours: Number(e.target.value) })} />
        </Field>
        <Field label="Repetir diagnóstico cada (meses)">
          <TextInput type="number" min={1} max={24} value={p.diagnostic_review_months} onChange={(e) => setP({ ...p, diagnostic_review_months: Number(e.target.value) })} />
        </Field>
      </div>
      {toIntermediate && (
        <div className="mt-4">
          <Notice tone="amber">
            <label className="flex gap-2">
              <input type="checkbox" checked={ackLevel} onChange={(e) => setAckLevel(e.target.checked)} />
              Entiendo que el nivel intermedio habilita módulos de mayor riesgo y que el trading con dinero real exige antes un historial
              prospectivo en simulación.
            </label>
            {lab.data && !lab.data.locks.intermediate.open && (
              <div className="mt-3">
                <strong>Antes te falta:</strong>
                <LockList lock={lab.data.locks.intermediate} />
              </div>
            )}
          </Notice>
        </div>
      )}
      {moreAggressive && (
        <div className="mt-4">
          <Notice tone="amber">
            Tu cuestionario salió <strong>{PROFILE_LABELS[q.data!.profile]}</strong>. Mientras no confirmes, la app usará el perfil más conservador.
            <label className="mt-2 flex gap-2">
              <input type="checkbox" checked={ackRisk} onChange={(e) => setAckRisk(e.target.checked)} />
              Quiero usar conscientemente el perfil {PROFILE_LABELS[p.configured_risk_profile]}.
            </label>
          </Notice>
        </div>
      )}
      <ErrorBox error={error} />
      {msg && <p className="mt-3 text-sm text-emerald-800">{msg}</p>}
      <Button className="mt-4" onClick={save} disabled={toIntermediate && (!ackLevel || !lab.data?.locks.intermediate.open)}>
        Guardar perfil
      </Button>
    </Card>
  );
}

function LimitsSection() {
  const lim = useApi<Limits>("/limits");
  const [values, setValues] = useState<Record<string, number | null>>({});
  const [confirm, setConfirm] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => {
    if (lim.data) setValues(Object.fromEntries(lim.data.items.map((i) => [i.key, i.value])));
  }, [lim.data]);
  // Los campos leen su valor al aparecer: se espera a tenerlo para no mostrarlos vacíos.
  if (!lim.data || !Object.keys(values).length) return <Card title="Límites personales" id="limites"><Loading /></Card>;

  return (
    <Card title="Límites personales" id="limites">
      {lim.data.confirmed ? (
        <Notice tone="teal">Confirmados el {formatDate(lim.data.confirmed_at)}. Puedes ajustarlos cuando quieras.</Notice>
      ) : (
        <Notice tone="amber">
          Son valores iniciales sugeridos. La app no los usará para calcular montos hasta que los revises y confirmes.
        </Notice>
      )}
      <div className="mt-4 space-y-4">
        {lim.data.items.map((i) => (
          <div key={i.key} className="grid gap-2 sm:grid-cols-[1fr_200px] sm:items-start">
            <div>
              <p className="text-sm font-medium">{i.title}</p>
              <p className="text-xs text-slate-600">{i.explanation}</p>
              <p className="mt-1 text-xs text-slate-500">
                {lim.data!.confirmed ? "Sugerido:" : <Badge tone="amber">{lim.data!.label}</Badge>} {i.unit === "pct" ? formatPct(i.suggested ?? 0, 0) : <Money value={i.suggested} />}
              </p>
            </div>
            {i.unit === "pct" ? (
              <PctInput key={`${i.key}-${lim.data!.confirmed_at}`} value={values[i.key] ?? null} onChange={(v) => setValues({ ...values, [i.key]: v })} />
            ) : (
              <MoneyInput value={values[i.key] ?? null} onChange={(v) => setValues({ ...values, [i.key]: v })} />
            )}
          </div>
        ))}
      </div>
      <label className="mt-4 flex gap-2 text-sm">
        <input type="checkbox" checked={confirm} onChange={(e) => setConfirm(e.target.checked)} />
        Leí cada límite y confirmo que quiero usar estos valores.
      </label>
      <ErrorBox error={error} />
      <Button
        className="mt-3"
        disabled={!confirm}
        onClick={async () => {
          setError(null);
          try {
            await put("/limits", { ...values, confirm: true });
            setConfirm(false);
            lim.reload();
          } catch (e) {
            setError(e as ApiError);
          }
        }}
      >
        Confirmar límites
      </Button>
    </Card>
  );
}

const STATUS: Record<Parameter["status"], { label: string; tone: "green" | "amber" | "rose" | "slate" }> = {
  verificado: { label: "Verificado", tone: "green" },
  pendiente_verificar: { label: "Pendiente de verificar", tone: "amber" },
  sugerido: { label: "Sugerido – revísalo", tone: "amber" },
  automatico: { label: "Automático", tone: "green" },
  sin_valor: { label: "Sin valor", tone: "rose" },
};

function showValue(p: Parameter) {
  const v = p.value?.v;
  if (v === null || v === undefined) return "—";
  if (p.unit === "fraccion") return formatPct(Number(v), 2);
  if (p.unit === "cop") return <Money value={Number(v)} />;
  if (typeof v === "object") return <code className="text-xs">{JSON.stringify(v)}</code>;
  return `${v} ${p.unit ?? ""}`;
}

function ParamEditor({ p, onSaved }: { p: Parameter; onSaved: () => void }) {
  const raw = p.value?.v;
  const [num, setNum] = useState<number | null>(typeof raw === "number" ? raw : null);
  const [json, setJson] = useState(typeof raw === "object" && raw !== null ? JSON.stringify(raw) : "");
  const [source, setSource] = useState(p.status === "verificado" ? p.source ?? "" : "");
  const [url, setUrl] = useState(p.source_url ?? "");
  const [date, setDate] = useState(localToday());
  const [error, setError] = useState<ApiError | { message: string } | null>(null);
  const isJson = typeof raw === "object" && raw !== null;

  async function save() {
    setError(null);
    let value: unknown = num;
    if (isJson) {
      try {
        value = JSON.parse(json);
      } catch {
        return setError({ message: "El valor no es un JSON válido" });
      }
    }
    try {
      await put(`/parameters/${p.key}`, { value, source, source_url: url || null, verified_at: date });
      onSaved();
    } catch (e) {
      setError(e as ApiError);
    }
  }

  return (
    <div className="mt-3 grid gap-3 rounded-xl bg-slate-50 p-3 sm:grid-cols-2">
      <Field label="Valor">
        {isJson ? (
          <TextArea value={json} onChange={(e) => setJson(e.target.value)} />
        ) : p.unit === "cop" ? (
          <MoneyInput value={num} onChange={setNum} />
        ) : p.unit === "fraccion" ? (
          <PctInput value={num} onChange={setNum} />
        ) : (
          <TextInput type="number" value={num ?? ""} onChange={(e) => setNum(e.target.value === "" ? null : Number(e.target.value))} />
        )}
      </Field>
      <Field label="Fecha de verificación">
        <TextInput type="date" value={date} onChange={(e) => setDate(e.target.value)} />
      </Field>
      <Field label="Fuente" hint="Ej.: «BanRep – tasa de captación CDT 90 días, semana 49»">
        <TextInput value={source} onChange={(e) => setSource(e.target.value)} />
      </Field>
      <Field label="Enlace de la fuente (https)">
        <TextInput type="url" value={url} onChange={(e) => setUrl(e.target.value)} />
      </Field>
      <div className="sm:col-span-2">
        <ErrorBox error={error} />
        <Button onClick={save} disabled={source.length < 3}>Guardar con fuente y fecha</Button>
      </div>
    </div>
  );
}

function ParametersSection() {
  const params = useApi<Parameter[]>("/parameters");
  const [open, setOpen] = useState<string | null>(null);
  return (
    <Card title="Parámetros (tasas, tarifas y coberturas)" id="parametros">
      <p className="mb-3 text-sm text-slate-600">
        Cada valor guarda su fuente y la fecha en que se verificó. Si un parámetro no está verificado, los resultados que dependan de él se marcan
        como estimados. Confirma lo tributario con un contador.
      </p>
      {params.loading && <Loading />}
      <ul className="divide-y divide-slate-100">
        {(params.data ?? []).map((p) => (
          <li key={p.key} className="py-3 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-medium">{p.description}</span>
              <Badge tone={STATUS[p.status].tone}>{STATUS[p.status].label}</Badge>
            </div>
            <p className="mt-1 text-slate-700">Valor: {showValue(p)}</p>
            {p.source && (
              <p className="text-xs text-slate-500">
                Fuente: {p.source_url ? <a href={p.source_url} target="_blank" rel="noreferrer noopener" className="underline">{p.source}</a> : p.source}
                {p.verified_at && <> · verificado el {formatDate(p.verified_at)}</>}
              </p>
            )}
            <button className="mt-1 text-xs text-teal-800 underline" onClick={() => setOpen(open === p.key ? null : p.key)}>
              {open === p.key ? "Cerrar" : "Actualizar"}
            </button>
            {open === p.key && <ParamEditor p={p} onSaved={() => { setOpen(null); params.reload(); }} />}
          </li>
        ))}
      </ul>
    </Card>
  );
}

function Settings() {
  const me = useApi<Me>("/me");
  const status = useApi<SystemStatus>("/system/status");
  if (!me.data) return <Loading />;
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">Configuración</h1>
      <ProfileSection me={me.data} reload={me.reload} />
      <LimitsSection />
      <ParametersSection />
      <Card title="Seguridad">
        <div className="space-y-2 text-sm text-slate-700">
          <p>Sesión: {me.data.email}</p>
          <p>Verificación en dos pasos: {me.data.mfa === "aal2" ? "activa en esta sesión" : "pendiente"}</p>
          <p className="text-slate-500">
            La app no pide ni guarda claves bancarias, de exchanges ni de trading. El token de Telegram se guarda solo en el servidor.
          </p>
          <Button variant="secondary" onClick={signOut}>Cerrar sesión</Button>
        </div>
      </Card>
      <TelegramSection />
      <ServicesSection />
      <SourcesSection status={status.data} reload={status.reload} />
      <BackupsSection configured={status.data?.backups_configured ?? true} />
      <SystemSection status={status.data} error={status.error} reload={status.reload} />
    </div>
  );
}

export default function Page() {
  return (
    <AppShell>
      <Settings />
    </AppShell>
  );
}
