"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { ExplainSimple } from "@/components/ExplainSimple";
import { GrowthChart } from "@/components/GrowthChart";
import { FreshBadge, SourceLine } from "@/components/market";
import { StartGuide } from "@/components/StartGuide";
import { Term } from "@/components/Term";
import { Badge, Button, Card, ErrorBox, Field, Loading, MoneyInput, Notice, Select, TextInput } from "@/components/ui";
import { ApiError, del, post, useApi } from "@/lib/api";
import { formatCOP, formatDate, formatPct, formatUSD } from "@/lib/format";
import type { AssetDetail, Me, Opportunities, OpportunityItem, Score } from "@/lib/types";

const TONE: Record<Score["category"], "green" | "teal" | "amber" | "slate"> = { prioritaria: "green", interesante: "teal", en_observacion: "amber", no_prioritaria: "slate" };
const HORIZON = { corto: "Menos de 1 año", mediano: "1 a 5 años", largo: "5 años o más" };
const RISK = { bajo: "Riesgo bajo", medio: "Riesgo medio", alto: "Riesgo alto" };

function ScoreView({ s, advanced }: { s: Score; advanced: boolean }) {
  return (
    <div className="space-y-1">
      <p className="flex flex-wrap items-center gap-2">
        <Badge tone={TONE[s.category]}>{s.label}</Badge>
        <span className="text-xs text-slate-500">{s.total} de 100 puntos</span>
      </p>
      <p className="text-sm text-slate-800">{s.phrase}</p>
      <p className="text-xs text-slate-500">{s.confidence_text} Los puntos ordenan opciones parecidas: no son una probabilidad de ganar.{s.compared_text && ` ${s.compared_text}`}</p>
      {advanced && (
        <ul className="grid gap-x-6 pt-1 text-sm text-slate-700 sm:grid-cols-2">
          {s.criteria.map((c) => (
            <li key={c.key} className="flex justify-between gap-3 border-t border-slate-100 py-1">
              <span>{c.label}</span>
              <span className="tabular-nums">{c.points === null ? "sin dato" : Math.round(c.points)}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Item({ o, advanced }: { o: OpportunityItem; advanced: boolean }) {
  const href = o.symbol ? `/oportunidades?activo=${encodeURIComponent(o.symbol)}` : "/renta-fija";
  return (
    <li className="space-y-2 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="font-medium">{o.name}</p>
          <p className="text-sm text-slate-600">{o.symbol && `${o.symbol} · `}{o.category_label}</p>
        </div>
        <span className="flex flex-wrap gap-1"><Badge>{RISK[o.risk]}</Badge><Badge>{HORIZON[o.horizon]}</Badge></span>
      </div>
      {o.score ? <ScoreView s={o.score} advanced={advanced} /> : <ul className="space-y-1 text-sm text-slate-600">{o.excluded.map((x) => <li key={x.code}>{x.text}</li>)}</ul>}
      {o.price && <p className="text-xs text-slate-500">{formatUSD(o.price.close)} · cierre del {formatDate(o.price.as_of)} · {o.price.source}</p>}
      {o.metrics && <p className="text-xs text-slate-500">Datos desde {o.metrics.from.slice(0, 4)}{o.crisis && ": no incluyen completa la crisis de 2008"}</p>}
      {o.rate_ea !== undefined && <p className="text-xs text-slate-500">{formatPct(o.rate_ea, 2)} EA · registrada el {formatDate(o.observed_at)}</p>}
      <Link href={href} className="inline-flex min-h-11 items-center text-sm font-medium text-teal-800 underline">{o.symbol ? "Ver detalle" : "Ver en Renta fija"}</Link>
    </li>
  );
}

function FollowStock({ onDone }: { onDone: () => void }) {
  const [symbol, setSymbol] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  return (
    <form
      className="flex flex-wrap items-end gap-2 rounded-xl bg-slate-50 p-3"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        setError(null);
        setMsg("");
        try {
          const r = await post<{ name: string }>("/assets", { symbol: symbol.trim() });
          setMsg(`Ahora sigues a ${r.name}. Sus datos llegan en las próximas horas.`);
          setSymbol("");
          onDone();
        } catch (x) {
          setError(x as ApiError);
        } finally {
          setBusy(false);
        }
      }}
    >
      <div className="min-w-40 flex-1"><Field label="Seguir una acción de Estados Unidos" hint="Escribe su símbolo, por ejemplo KO. Es solo para aprender."><TextInput value={symbol} maxLength={10} autoCapitalize="characters" onChange={(e) => setSymbol(e.target.value)} /></Field></div>
      <Button type="submit" variant="secondary" disabled={busy || !symbol.trim()}>{busy ? "Buscando…" : "Seguir"}</Button>
      <p role="status" className="w-full text-sm text-emerald-800">{msg}</p>
      {error && <div className="w-full"><ErrorBox error={error} /></div>}
    </form>
  );
}

function List({ me }: { me: Me }) {
  const q = useApi<Opportunities>("/opportunities");
  const [kind, setKind] = useState(""), [horizon, setHorizon] = useState(""), [risk, setRisk] = useState("");
  const d = q.data;
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold">Oportunidades</h1>
        <p className="text-sm text-slate-600">Opciones ordenadas dentro de su propia clase. Mirar no te compromete a nada, y no hacer nada también es una decisión válida.</p>
      </div>
      <ErrorBox error={q.error} onRetry={q.reload} />
      {!d && q.loading && <Loading />}
      {d && (
        <>
          {d.traffic_light === null && <Notice tone="teal">Completa tu <Link href="/diagnostico" className="underline">diagnóstico</Link> para saber qué encaja contigo. Mientras tanto puedes explorar.</Notice>}
          {d.traffic_light && d.traffic_light !== "verde" && (
            <Notice tone="amber">Tu semáforo está en {d.traffic_light}. Por eso los ETF y las acciones aparecen sin puntuación: puedes explorarlos para aprender, y se activan cuando tu base esté lista. <Link href="/diagnostico?paso=resultado" className="underline">Ver qué falta</Link></Notice>
          )}
          {!d.market_ready && <Notice>Los precios de ETF y acciones aún no están conectados. Los pasos están en <Link href="/configuracion#servicios" className="underline">Ajustes</Link>.</Notice>}
          {d.inflation_status !== "vigente" && <Notice tone="amber">Falta una inflación vigente para medir la ganancia real. Escríbela en <Link href="/configuracion#parametros" className="underline">Ajustes</Link>.</Notice>}
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Tipo"><Select value={kind} onChange={(e) => setKind(e.target.value)}><option value="">Todos</option>{d.classes.map((c) => <option key={c.key} value={c.key}>{c.title}</option>)}</Select></Field>
            <Field label="Plazo"><Select value={horizon} onChange={(e) => setHorizon(e.target.value)}><option value="">Todos</option>{Object.entries(HORIZON).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
            <Field label="Riesgo"><Select value={risk} onChange={(e) => setRisk(e.target.value)}><option value="">Todos</option>{Object.entries(RISK).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
          </div>
          {d.classes.filter((c) => !kind || c.key === kind).map((c) => {
            const items = c.items.filter((o) => (!horizon || o.horizon === horizon) && (!risk || o.risk === risk));
            return (
              <section key={c.key} className="space-y-3" aria-labelledby={`clase-${c.key}`}>
                <h2 id={`clase-${c.key}`} className="pt-2 text-base font-semibold text-slate-800">{c.title}</h2>
                {c.key === "accion" && <Notice>Una acción depende de una sola empresa y puede perder casi todo su valor. Aquí se muestran para aprender: no tienen guía para invertir.</Notice>}
                {items.length === 0 && (
                  <p className="text-sm text-slate-600">
                    {c.items.length ? "Nada coincide con los filtros." : c.key === "cdt" ? <>Aún no has registrado ofertas. Hazlo en <Link href="/renta-fija" className="text-teal-800 underline">Renta fija</Link>.</> : "Nada por ahora."}
                  </p>
                )}
                <ul className="grid gap-3 lg:grid-cols-2">{items.map((o) => <Item key={o.id} o={o} advanced={me.profile.detail_mode === "avanzado"} />)}</ul>
                {c.key === "accion" && <FollowStock onDone={q.reload} />}
              </section>
            );
          })}
        </>
      )}
      <Card title="Laboratorio especulativo">
        <p className="mb-3"><Badge tone="rose">ALTO RIESGO – solo simulación</Badge></p>
        <p className="text-sm text-slate-700">Un lugar aparte para aprender cómo se mueven Bitcoin y Ethereum, con dinero ficticio. No forma parte de tus oportunidades.</p>
        <Link href="/laboratorio" className="mt-2 inline-flex min-h-11 items-center text-sm text-teal-800 underline">Entrar al laboratorio</Link>
      </Card>
    </div>
  );
}

const CASE = { pesimista: "Si va mal", base: "Lo normal", optimista: "Si va bien" };

function Facts({ rows }: { rows: [React.ReactNode, string][] }) {
  return (
    <dl className="grid gap-x-6 text-sm sm:grid-cols-2">
      {rows.map(([k, v], i) => <div key={i} className="flex justify-between gap-3 border-t border-slate-100 py-2"><dt className="text-slate-600">{k}</dt><dd className="text-right font-medium tabular-nums">{v}</dd></div>)}
    </dl>
  );
}

function Detail({ symbol, me }: { symbol: string; me: Me }) {
  const router = useRouter();
  const [amount, setAmount] = useState<number | null>(null);
  const [applied, setApplied] = useState<number | null>(null);
  const [guide, setGuide] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const q = useApi<AssetDetail>(`/assets/${encodeURIComponent(symbol)}${applied ? `?amount=${applied}` : ""}`);
  const d = q.data;
  const advanced = me.profile.detail_mode === "avanzado";
  const back = <Link href="/oportunidades" className="text-sm text-teal-800 underline">Todas las oportunidades</Link>;
  if (!d) return <div className="space-y-3">{back}{q.error ? <ErrorBox error={q.error} onRetry={q.reload} /> : <Loading />}</div>;
  const m = d.metrics;
  const f = d.fundamentals;
  const pct = (v: number | null | undefined) => (v === null || v === undefined ? "Sin dato" : formatPct(v));

  return (
    <div className="space-y-4">
      <div>
        {back}
        <h1 className="mt-1 text-xl font-semibold">{d.name}</h1>
        <p className="text-sm text-slate-600">{d.symbol} · {d.category_label} · en dólares</p>
      </div>

      <Card title="En pocas palabras">
        {d.score ? <ScoreView s={d.score} advanced={advanced} /> : <ul className="space-y-1 text-slate-800">{d.excluded.map((x) => <li key={x.code}>{x.text}</li>)}</ul>}
        {d.price && (
          <div className="mt-3 border-t border-slate-100 pt-3">
            <p className="flex flex-wrap items-center gap-2 text-sm">Último cierre: <strong>{formatUSD(d.price.close)}</strong> <FreshBadge status={d.price.status} /></p>
            <SourceLine source={d.price.source} asOf={d.price.as_of} />
            <p className="text-xs text-slate-500">Es el precio de cierre del mercado, no el del momento.</p>
          </div>
        )}
      </Card>

      {m && d.scenarios.length > 0 && (
        <>
          <Card title={`¿Qué habría pasado con ${formatCOP(d.amount)} en ${d.window_years} años?`}>
            <div className="mb-3 flex flex-wrap items-end gap-2">
              <div className="min-w-44 flex-1"><Field label="Probar con otro monto"><MoneyInput value={amount} onChange={setAmount} placeholder={formatCOP(d.amount)} /></Field></div>
              <Button variant="secondary" disabled={!amount} onClick={() => setApplied(amount)}>Calcular</Button>
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              {d.scenarios.map((s) => (
                <div key={s.key} className={`rounded-xl border p-3 text-sm ${s.key === "base" ? "border-teal-300 bg-teal-50" : "border-slate-200"}`}>
                  <p className="font-medium">{CASE[s.key]}</p>
                  <p className="text-lg font-semibold tabular-nums">{formatCOP(s.final_amount)}</p>
                  <p className={s.net_gain < 0 ? "text-rose-700" : "text-slate-700"}>{s.net_gain < 0 ? "Pérdida" : "Ganancia"} de {formatCOP(Math.abs(s.net_gain))}</p>
                  {s.real_gain !== null && <p className="text-xs text-slate-600">En poder de compra: {s.real_gain > 0 ? "+" : ""}{formatCOP(s.real_gain)}</p>}
                </div>
              ))}
            </div>
            <p className="mt-3 text-sm text-slate-600">
              Es lo que ya pasó en períodos de {d.window_years} años, entre {m.from.slice(0, 4)} y {m.to.slice(0, 4)}, en pesos: el peor 5 %, lo normal y el mejor 5 %. No es un pronóstico. Descuenta impuestos estimados, pero no lo que cobre tu plataforma.
            </p>
            <Notice tone="amber"><strong className="block">Su peor momento</strong>Llegó a caer {formatPct(Math.abs(m.max_drawdown))} en pesos. Con ese monto habrías visto {formatCOP(Math.abs(d.worst_amount ?? 0))} menos.{d.crisis && <span className="mt-2 block">{d.crisis.text}</span>}</Notice>
          </Card>

          <ExplainSimple kind="activo" refId={d.symbol!} />

          <Card title="Su historia en pesos">
            <GrowthChart data={d.chart} label="Valor de $1.000.000 puesto al comienzo, con dividendos y en pesos" />
            <div className="mt-2"><SourceLine source={d.source} url={d.source_url} asOf={d.evaluated_on} /></div>
          </Card>

          <Card title="Datos clave">
            <Facts rows={[
              [<Term key="1" k="maxima_caida">Mayor caída</Term>, formatPct(Math.abs(m.max_drawdown))],
              [`Períodos de ${d.window_years} años con pérdida, desde ${m.from.slice(0, 4)}`, formatPct(m.losing_share)],
              ["Datos desde", `${m.from.slice(0, 4)} (${Math.round(m.years)} años)`],
              ...(d.expense ? ([["Costo anual del ETF", d.expense.ratio === null ? "Sin dato verificado" : formatPct(d.expense.ratio, 2)]] as [string, string][]) : []),
              ...(advanced ? ([
                [<Term key="2" k="volatilidad">Volatilidad anual</Term>, formatPct(m.volatility)],
                ["Último año, en pesos", pct(m.return_1y)], ["Último año, en dólares", pct(m.return_1y_usd)],
                ["Mayor caída en dólares", formatPct(Math.abs(m.max_drawdown_usd))], ["Dividendos al año", formatPct(m.dividend_yield, 2)],
                ["Distancia a su punto más alto", formatPct(m.current_drawdown)], ["Se negocia al día", `US$ ${Math.round((m.traded_usd ?? 0) / 1e6)} millones`],
              ] as [React.ReactNode, string][]) : []),
            ]} />
            {d.expense?.source && <SourceLine prefix="Costo anual según" source={d.expense.source} url={d.expense.url} asOf={d.expense.as_of} />}
          </Card>
        </>
      )}

      {f && (
        <Card title="Cuentas de la empresa">
          <Facts rows={[
            ["Crecimiento de ventas al año (3 años)", pct(f.revenue_growth_3y)], ["De cada venta, queda como ganancia", pct(f.net_margin)],
            ["Deuda frente a lo propio", f.debt_to_equity === null || f.debt_to_equity === undefined ? "Sin dato" : `${f.debt_to_equity.toFixed(1).replace(".", ",")} veces`],
            ["Precio frente a la ganancia anual", f.price_to_earnings === null ? "Sin dato" : `${f.price_to_earnings.toFixed(1).replace(".", ",")} veces`],
          ]} />
          <SourceLine source={f.source} url={f.source_url} asOf={f.as_of} />
        </Card>
      )}

      {d.has_guide ? (
        <Card title="Guía para invertir">
          <p className="text-sm text-slate-700">Diez pasos para revisar si encaja contigo antes de decidir. La app nunca invierte por ti.</p>
          {guide ? <StartGuide assetId={d.id} amount={applied} onCancel={() => setGuide(false)} /> : <div className="mt-3"><Button onClick={() => setGuide(true)}>Ver guía paso a paso</Button></div>}
        </Card>
      ) : (
        <Notice>{d.class === "accion" ? "Las acciones individuales" : "Los ETF concentrados en un solo sector"} no tienen guía para invertir en esta app: dependen de muy pocas cosas para alguien que empieza.</Notice>
      )}
      {d.own && (
        <div>
          <Button variant="danger" onClick={async () => {
            if (!confirm(`¿Dejar de seguir ${d.symbol}?`)) return;
            try {
              await del(`/assets/${encodeURIComponent(symbol)}`);
              router.push("/oportunidades");
            } catch (e) {
              setError(e as ApiError);
            }
          }}>Dejar de seguir</Button>
          <ErrorBox error={error} />
        </div>
      )}
    </div>
  );
}

function Router() {
  const symbol = useSearchParams().get("activo");
  const me = useApi<Me>("/me");
  if (!me.data) return me.error ? <ErrorBox error={me.error} onRetry={me.reload} /> : <Loading />;
  return symbol ? <Detail key={symbol} symbol={symbol} me={me.data} /> : <List me={me.data} />;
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
