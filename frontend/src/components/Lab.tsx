"use client";
import { useState } from "react";
import { ApiError, post, put, useApi } from "@/lib/api";
import { formatCOP, formatDate, formatDateTime, formatPct, formatUSD, parseMoney } from "@/lib/format";
import type { Coin, Frame, LabChart, LabCoin, LabLock, LabPractice, LabPractices, LabSignal, LabSignals, LabTest, LabTests } from "@/lib/types";
import { CandleChart, signed, TestChart } from "./LabCharts";
import { SourceLine } from "./market";
import { Badge, Button, Card, ErrorBox, Field, Loading, MoneyInput, Notice, TextArea, TextInput } from "./ui";

const RESULT = { objetivo: "Llegó al objetivo", salida: "Tocó la salida", tiempo: "Se acabó el tiempo", manual: "La terminaste tú", abierta: "Abierta" };
const FRAMES: [Frame, string][] = [["5m", "5 min"], ["15m", "15 min"], ["1h", "1 hora"], ["4h", "4 horas"], ["1d", "1 día"]];

/** Requisitos que faltan o ya se cumplieron. */
export function LockList({ lock }: { lock: LabLock }) {
  return (
    <ul className="mt-2 space-y-2 text-sm">
      {lock.requirements.map((r) => (
        <li key={r.key} className="flex gap-3">
          <span className={`mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs font-bold ${r.done ? "bg-emerald-100 text-emerald-800" : "bg-slate-200 text-slate-700"}`} role="img" aria-label={r.done ? "Listo" : "Falta"}>{r.done ? "✓" : "–"}</span>
          <span>{r.text}{r.need !== null && !r.done && <> (llevas {r.have})</>}{!r.done && r.link && <> · <a className="text-teal-800 underline" href={r.link}>Ir</a></>}</span>
        </li>
      ))}
    </ul>
  );
}

export function Choice<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: [T, string][]; onChange: (v: T) => void }) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-1 rounded-xl bg-slate-100 p-1">
      {options.map(([k, text]) => <button key={k} type="button" aria-pressed={k === value} onClick={() => onChange(k)} className={`min-h-10 flex-1 whitespace-nowrap rounded-lg px-3 text-sm ${k === value ? "bg-white font-medium text-teal-900 shadow-sm" : "text-slate-600"}`}>{text}</button>)}
    </div>
  );
}

function Row({ k, v }: { k: React.ReactNode; v: React.ReactNode }) {
  return <div className="flex justify-between gap-3 border-t border-slate-100 py-1.5"><dt className="text-slate-600">{k}</dt><dd className="text-right font-medium tabular-nums">{v}</dd></div>;
}

// ---------- Mercado ----------
export function MarketView({ coin, advanced }: { coin: LabCoin; advanced: boolean }) {
  const [frame, setFrame] = useState<Frame>("1d");
  const q = useApi<LabChart>(`/lab/chart?symbol=${coin.symbol}&timeframe=${frame}`);
  const d = q.data?.timeframe === frame && q.data.symbol === coin.symbol ? q.data : null;
  const r = d?.reading;
  return (
    <div className="space-y-4">
      <Card title="Cómo viene en cada plazo">
        <ul className="grid gap-x-6 text-sm sm:grid-cols-2">{coin.timeframes.map((t) => <li key={t.key} className="flex justify-between gap-3 border-t border-slate-100 py-2"><span className="text-slate-600">Velas de {t.label}</span><span className="font-medium">{t.direction_label}</span></li>)}</ul>
        <p className="mt-2 text-xs text-slate-500">Es normal que se contradigan. Describe lo que ya pasó, no lo que viene.</p>
      </Card>
      <Card title={`Precio de ${coin.name}`}>
        <Choice label="Tamaño de la vela" value={frame} options={FRAMES} onChange={setFrame} />
        <p className="my-3 text-sm text-slate-600">{d?.note ?? " "}</p>
        <ErrorBox error={q.error} onRetry={q.reload} />
        {!d && q.loading && <Loading />}
        {d && d.candles.length < 2 && <Notice>Todavía estamos trayendo estos datos.</Notice>}
        {d?.stale && d.candles.length > 1 && <div className="mb-3"><Notice tone="amber">Estos datos llegan solo hasta el {formatDateTime(d.as_of)}. {d.reading ? "Pulsa «Actualizar» arriba." : "Falta traer el resto, así que todavía no damos una lectura."}</Notice></div>}
        {d && <CandleChart key={`${coin.symbol}${frame}`} data={d} />}
        {d && <div className="mt-2"><SourceLine source={d.source} url={d.source_url} asOf={d.as_of} /></div>}
      </Card>
      {d && r && (
        <Card title={`Lectura de las velas de ${d.label}`}>
          <p className="font-medium">{r.text.label}</p>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-700">{r.text.lines.map((t) => <li key={t}>{t}</li>)}</ul>
          <div className="mt-3"><Notice>{r.text.conclusion}</Notice></div>
          {(r.support.length > 0 || r.resistance.length > 0) && (
            <dl className="mt-3 text-sm">
              {r.resistance.map((l) => <Row key={l.price} k={`Por encima se ha frenado ${l.touches} veces cerca de`} v={formatUSD(l.price)} />)}
              {r.support.map((l) => <Row key={l.price} k={`Por debajo ha rebotado ${l.touches} veces cerca de`} v={formatUSD(l.price)} />)}
            </dl>
          )}
          {advanced && (
            <dl className="mt-3 grid gap-x-6 text-sm sm:grid-cols-2">
              <Row k="RSI (14)" v={r.rsi.toFixed(1)} /><Row k="ADX (14)" v={r.adx.toFixed(1)} /><Row k="ATR (14)" v={formatPct(r.atr_pct, 2)} />
              <Row k="MACD / señal" v={`${r.macd.toFixed(1)} / ${r.macd_signal.toFixed(1)}`} /><Row k="EMA 20" v={formatUSD(r.ema20)} /><Row k="EMA 50" v={formatUSD(r.ema50)} /><Row k="EMA 200" v={formatUSD(r.ema200)} />
              <Row k="SMA 20" v={formatUSD(r.sma20)} /><Row k="Bandas de Bollinger" v={`${formatUSD(r.band_low)} – ${formatUSD(r.band_high)}`} /><Row k="Volumen frente al promedio" v={r.volume_ratio === null ? "—" : `${r.volume_ratio.toFixed(2)} veces`} />
            </dl>
          )}
        </Card>
      )}
    </div>
  );
}

// ---------- Señales ----------
function SignalCard({ s, onPractice }: { s: LabSignal; onPractice?: (s: LabSignal) => void }) {
  return (
    <li className="rounded-xl border border-slate-200 p-3 text-sm">
      <p className="flex flex-wrap items-center gap-2"><strong>{s.symbol} · {s.strategy_name}</strong><Badge>Velas de {s.timeframe_label}</Badge><Badge tone="amber">Simulación</Badge></p>
      <p className="mt-1 text-slate-700">{s.why}</p>
      <dl className="mt-2">
        <Row k="Precio al emitirla" v={formatUSD(s.price)} /><Row k="Zona de entrada" v={`${formatUSD(s.zone_low)} – ${formatUSD(s.zone_high)}`} />
        <Row k="Salida si falla" v={<>{formatUSD(s.stop)} (-{formatPct(s.risk_pct)})</>} /><Row k="Primer objetivo" v={formatUSD(s.first_target)} /><Row k="Segundo objetivo" v={formatUSD(s.target)} />
        <Row k="Se busca ganar por cada $1 en riesgo" v={`$${s.reward_risk.toFixed(1).replace(".", ",")}`} /><Row k="Emitida" v={formatDateTime(s.emitted_at)} /><Row k="Vigente hasta" v={formatDateTime(s.valid_until)} />
      </dl>
      <p className="mt-2"><strong>{s.backtest.label}.</strong> {s.backtest.text}</p>
      <ul className="mt-1 list-disc pl-5 text-slate-700">{s.risks.map((r) => <li key={r}>{r}</li>)}</ul>
      {s.active && onPractice ? <Button className="mt-3" variant="secondary" onClick={() => onPractice(s)}>Practicar con dinero ficticio</Button> : <p className="mt-2 text-xs text-slate-500">La zona de entrada ya no está vigente. Seguimos su resultado para el historial.</p>}
    </li>
  );
}

export function SignalsView({ onPractice }: { onPractice: (s: LabSignal) => void }) {
  const q = useApi<LabSignals>("/lab/signals");
  const d = q.data;
  if (!d) return q.error ? <ErrorBox error={q.error} onRetry={q.reload} /> : <Loading />;
  const h = d.history;
  return (
    <div className="space-y-4">
      <Card title="Señales abiertas">
        <p className="mb-3 text-sm text-slate-600">Son reglas fijas aplicadas al precio para ver si funcionan. No son una recomendación de comprar.</p>
        {d.open.length === 0 ? <p className="text-sm text-slate-700">No hay ninguna. Es lo más común: la mayor parte del tiempo no hay nada que hacer.</p> : <ul className="grid grid-cols-1 gap-3 lg:grid-cols-2">{d.open.map((s) => <SignalCard key={s.id} s={s} onPractice={onPractice} />)}</ul>}
      </Card>
      <Card title="Historial hacia adelante">
        <p className="text-sm text-slate-700">
          {h.since ? <>Desde el {formatDate(h.since)} han terminado {h.closed} señales.</> : "Todavía no se ha emitido ninguna señal."} Cada una se guarda al emitirse y después no se puede cambiar, así que las que fallan también quedan.
        </p>
        {h.closed < h.needed && <div className="mt-3"><Notice tone="amber">Con menos de {h.needed} señales terminadas no se puede concluir nada, ni bueno ni malo.</Notice></div>}
        <ul className="mt-3 space-y-3 text-sm">
          {h.strategies.map((s) => (
            <li key={s.key} className="rounded-xl border border-slate-200 p-3">
              <p className="flex flex-wrap items-center gap-2 font-medium">{s.name} {!s.enough && <Badge>Pocos casos</Badge>}</p>
              <p className="text-slate-600">{s.text}</p>
              {s.trades > 0 && <p className="mt-1 tabular-nums">{s.trades} terminadas · {formatPct(s.win_rate, 0)} ganaron · resultado promedio {signed(s.expectancy, 2)} por señal, después de costos</p>}
            </li>
          ))}
        </ul>
        {d.closed.length > 0 && (
          <details className="mt-3 text-sm"><summary className="min-h-8 cursor-pointer text-teal-800">Ver las terminadas ({d.closed.length})</summary>
            <ul>{d.closed.map((s) => <li key={s.id} className="flex justify-between gap-3 border-t border-slate-100 py-2"><span>{s.symbol} · {s.strategy_name} · {s.timeframe_label}<span className="block text-xs text-slate-500">{formatDateTime(s.emitted_at)} · {RESULT[s.status]}</span></span><strong className={`tabular-nums ${(s.result ?? 0) < 0 ? "text-rose-700" : "text-emerald-800"}`}>{signed(s.result, 2)}</strong></li>)}</ul>
          </details>
        )}
      </Card>
    </div>
  );
}

// ---------- Práctica ----------
interface Draft { signal?: LabSignal }

function PracticeForm({ coin, draft, free, onDone, onCancel }: { coin: LabCoin; draft: Draft; free: number; onDone: () => void; onCancel: () => void }) {
  const s = draft.signal;
  const symbol: Coin = s?.symbol ?? coin.symbol;
  const [amount, setAmount] = useState<number | null>(null);
  const [stop, setStop] = useState(""), [target, setTarget] = useState(""), [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const stopValue = s ? s.stop : parseMoney(stop);
  const reference = s?.price ?? coin.price;
  const risk = stopValue && reference && stopValue < reference ? 1 - stopValue / reference : null;
  return (
    <form
      className="space-y-3 rounded-xl bg-slate-50 p-3"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        setError(null);
        try {
          await post("/lab/practices", { symbol, amount, reason, signal_id: s?.id ?? null, stop: s ? null : stopValue, target: s ? null : parseMoney(target) });
          onDone();
        } catch (x) {
          setError(x as ApiError);
          setBusy(false);
        }
      }}
    >
      <p className="text-sm font-medium">{s ? `Practicar la señal «${s.strategy_name}» en ${symbol}` : `Nueva práctica con ${coin.name}`}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Dinero ficticio" hint={`Disponible: ${formatCOP(free)}`}><MoneyInput value={amount} onChange={setAmount} /></Field>
        {s ? <p className="self-center text-sm text-slate-700">Salida si falla: <strong>{formatUSD(s.stop)}</strong><br />Objetivo: <strong>{formatUSD(s.target)}</strong></p> : (
          <>
            <Field label="Saldría si baja a (dólares)" hint={reference ? `Ahora está cerca de ${formatUSD(reference)}.` : undefined}><TextInput required inputMode="decimal" value={stop} onChange={(e) => setStop(e.target.value)} /></Field>
            <Field label="Objetivo (dólares, opcional)"><TextInput inputMode="decimal" value={target} onChange={(e) => setTarget(e.target.value)} /></Field>
          </>
        )}
      </div>
      <Field label="¿Por qué entrarías?" hint="Escríbelo antes. Es lo que más enseña cuando lo lees después."><TextArea required minLength={5} maxLength={1000} value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
      {risk !== null && amount !== null && <p className="text-sm text-slate-700">Si toca la salida perderías cerca de {formatCOP(amount * risk)} ficticios, más los costos.</p>}
      <div className="flex flex-wrap gap-2"><Button type="submit" disabled={busy || !amount || !stopValue || reason.trim().length < 5}>{busy ? "Guardando…" : "Empezar práctica"}</Button><Button type="button" variant="secondary" onClick={onCancel}>Cancelar</Button></div>
      <ErrorBox error={error} />
    </form>
  );
}

function PracticeRow({ p, reload }: { p: LabPractice; reload: () => void }) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  const run = async (f: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try { await f(); reload(); } catch (x) { setError(x as ApiError); } finally { setBusy(false); }
  };
  const open = p.status === "abierta";
  const cop = open ? p.now?.result_cop : p.result_cop;
  return (
    <li className="space-y-2 rounded-xl border border-slate-200 p-3 text-sm">
      <p className="flex flex-wrap items-center gap-2"><strong>{p.symbol} · {formatCOP(p.amount)}</strong><Badge tone={open ? "teal" : "slate"}>{RESULT[p.status]}</Badge>
        {cop !== null && cop !== undefined && <strong className={`ml-auto tabular-nums ${cop < 0 ? "text-rose-700" : "text-emerald-800"}`}>{cop > 0 ? "+" : ""}{formatCOP(cop)}</strong>}</p>
      <p className="text-slate-700">«{p.reason}»</p>
      <p className="text-xs text-slate-600">Entró en {formatUSD(p.entry_price)} el {formatDateTime(p.opened_at)} · Salida: {formatUSD(p.stop)}{p.target && <> · Objetivo: {formatUSD(p.target)}</>}{p.exit_price && <> · Terminó en {formatUSD(p.exit_price)}</>}{p.now && <> · Último precio: {formatUSD(p.now.price)} ({formatDateTime(p.now.as_of)})</>}</p>
      {open && <Button variant="secondary" disabled={busy} onClick={() => run(() => post(`/lab/practices/${p.id}/close`, {}))}>Terminar práctica</Button>}
      {!open && (p.lesson ? <p><strong>Lo que aprendí:</strong> {p.lesson}</p> : (
        <div className="flex flex-wrap items-end gap-2"><div className="min-w-48 flex-1"><Field label="¿Qué aprendiste?"><TextInput value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} /></Field></div><Button variant="secondary" disabled={busy || note.trim().length < 3} onClick={() => run(() => put(`/lab/practices/${p.id}/note`, { lesson: note }))}>Guardar</Button></div>
      ))}
      <ErrorBox error={error} />
    </li>
  );
}

export function PracticeView({ coin, draft, setDraft, onChange }: { coin: LabCoin; draft: Draft | null; setDraft: (d: Draft | null) => void; onChange: () => void }) {
  const q = useApi<LabPractices>("/lab/practices");
  const d = q.data;
  const reload = () => { q.reload(); onChange(); };
  if (!d) return q.error ? <ErrorBox error={q.error} onRetry={q.reload} /> : <Loading />;
  return (
    <div className="space-y-4">
      <Card title="Tu dinero ficticio">
        <p className="text-2xl font-semibold tabular-nums">{formatCOP(d.balance.start + d.balance.result)}</p>
        <p className="text-sm text-slate-600">Empezaste con {formatCOP(d.balance.start)}. En prácticas abiertas: {formatCOP(d.balance.in_use)}. Libre: {formatCOP(d.balance.free)}.</p>
        <p className="mt-1 text-xs text-slate-500">Se cuentan la comisión, el deslizamiento y el cambio del dólar. No hace parte de tu portafolio.</p>
        <div className="mt-3">{draft ? <PracticeForm key={draft.signal?.id ?? coin.symbol} coin={coin} draft={draft} free={d.balance.free} onDone={() => { setDraft(null); reload(); }} onCancel={() => setDraft(null)} /> : <Button onClick={() => setDraft({})}>Nueva práctica con {coin.name}</Button>}</div>
      </Card>
      <Card title="Mis prácticas">
        {d.items.length === 0 ? <p className="text-sm text-slate-700">Aún no has practicado.</p> : <ul className="space-y-3">{d.items.map((p) => <PracticeRow key={p.id} p={p} reload={reload} />)}</ul>}
      </Card>
    </div>
  );
}

// ---------- Pruebas con historia ----------
const VERDICT_TONE: Record<string, "slate" | "rose" | "amber" | "teal"> = { insuficiente: "slate", perdio: "rose", peor_que_mantener: "amber", gano_menos_con_menos_susto: "teal", gano_mas: "teal" };

function TestCard({ t, advanced }: { t: LabTest; advanced: boolean }) {
  const m = t.metrics, h = t.hold;
  return (
    <li className="space-y-3 rounded-xl border border-slate-200 p-3 text-sm">
      <p className="flex flex-wrap items-center gap-2"><strong>{t.name}</strong><Badge tone={VERDICT_TONE[t.verdict]}>{t.verdict_label}</Badge></p>
      <p className="text-slate-700">{t.verdict_text}</p>
      <div className="overflow-x-auto">
        <table className="w-full text-right tabular-nums">
          <thead><tr className="text-xs text-slate-500"><th className="py-1 text-left font-normal">{formatDate(t.from)} a {formatDate(t.to)}</th><th className="font-normal">Estrategia</th><th className="pl-3 font-normal">Esperar</th></tr></thead>
          <tbody>
            <tr className="border-t border-slate-100"><td className="py-1 text-left">Resultado en dólares</td><td>{signed(m.total_return, 0)}</td><td>{signed(h.total_return, 0)}</td></tr>
            {t.cop && <tr className="border-t border-slate-100"><td className="py-1 text-left">Resultado en pesos</td><td>{signed(t.cop.strategy, 0)}</td><td>{signed(t.cop.hold, 0)}</td></tr>}
            <tr className="border-t border-slate-100"><td className="py-1 text-left">Peor caída</td><td>-{formatPct(m.max_drawdown, 0)}</td><td>-{formatPct(h.max_drawdown, 0)}</td></tr>
          </tbody>
        </table>
      </div>
      {t.cop?.cdt != null && <p className="text-xs text-slate-600">Un CDT a la tasa de hoy ({formatPct(t.cop.cdt_rate)} EA, {formatDate(t.cop.cdt_as_of)}) habría dado cerca de {signed(t.cop.cdt, 0)} en {String(t.cop.years).replace(".", ",")} años, antes de impuestos. Es una aproximación: en esos años las tasas cambiaron.</p>}
      <p className="text-slate-700">{m.trades} operaciones{m.trades > 0 && <>, {formatPct(m.win_rate, 0)} ganaron. La peor perdió {formatPct(Math.abs(m.worst_trade))}</>}. Ganó en {t.positive_folds} de {t.folds} tramos.</p>
      <TestChart test={t} />
      {advanced && (
        <dl className="grid gap-x-6 sm:grid-cols-2">
          <Row k="Rendimiento anual (USD)" v={`${signed(m.cagr)} / esperar ${signed(h.cagr)}`} /><Row k="Sharpe" v={`${m.sharpe ?? "—"} / esperar ${h.sharpe ?? "—"}`} /><Row k="Sortino" v={m.sortino ?? "—"} />
          <Row k="Factor de ganancia" v={m.profit_factor ?? "—"} /><Row k="Resultado promedio por operación" v={signed(m.expectancy, 2)} /><Row k="Tiempo invertido" v={formatPct(m.exposure, 0)} />
          <Row k="Comisión y deslizamiento" v={`${formatPct(t.costs.commission, 2)} y ${formatPct(t.costs.slippage, 2)}`} />
        </dl>
      )}
    </li>
  );
}

export function TestsView({ coin, advanced }: { coin: LabCoin; advanced: boolean }) {
  const [frame, setFrame] = useState<Frame>("4h");
  const q = useApi<LabTests>(`/lab/backtests?symbol=${coin.symbol}`);
  const d = q.data?.symbol === coin.symbol ? q.data : null;
  if (!d) return q.error ? <ErrorBox error={q.error} onRetry={q.reload} /> : <Loading />;
  const f = d.timeframes.find((x) => x.key === frame) ?? d.timeframes[0];
  return (
    <Card title={`¿Habrían funcionado con ${coin.name}?`}>
      <Choice label="Tamaño de la vela" value={f.key} options={d.timeframes.map((x) => [x.key, x.label])} onChange={setFrame} />
      <p className="mt-3 text-sm text-slate-700">{d.note}</p>
      <p className="mt-1 text-xs text-slate-500">Cada tramo escoge sus reglas con {f.train_days} días y las prueba en los {f.test_days} siguientes. {f.note}</p>
      {f.items.length === 0 ? <div className="mt-3"><Notice>Las pruebas se hacen solas cuando termina de llegar la historia. Vuelve más tarde.</Notice></div> : <ul className="mt-3 grid grid-cols-1 gap-3 lg:grid-cols-2">{f.items.map((t) => <TestCard key={t.strategy} t={t} advanced={advanced} />)}</ul>}
      <div className="mt-3"><SourceLine source={d.source} url={d.source_url} asOf={f.items[0]?.to} /></div>
    </Card>
  );
}
