"use client";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { Choice, LockList, MarketView, PracticeView, SignalsView, TestsView } from "@/components/Lab";
import { signed } from "@/components/LabCharts";
import { SourceLine } from "@/components/market";
import { StartGuide } from "@/components/StartGuide";
import { Badge, Button, Card, ErrorBox, Loading, Notice } from "@/components/ui";
import { ApiError, post, put, useApi } from "@/lib/api";
import { formatDateTime, formatPct, formatUSD } from "@/lib/format";
import type { Coin, LabCoin, LabOverview, LabSignal, Me } from "@/lib/types";

type Tab = "mercado" | "senales" | "practica" | "pruebas";
const TABS: [Tab, string][] = [["mercado", "Mercado"], ["senales", "Señales"], ["practica", "Práctica"], ["pruebas", "Pruebas"]];
const TONE = { casi_en_vivo: "green", retrasada: "amber", desactualizada: "rose", sin_datos: "slate" } as const;

function Welcome({ d, onDone }: { d: LabOverview; onDone: () => void }) {
  const [ok, setOk] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  return (
    <Card title="Antes de entrar">
      <div className="space-y-3 text-slate-800">{d.intro.map((t) => <p key={t}>{t}</p>)}</div>
      <label className="mt-4 flex gap-3 rounded-xl border border-slate-200 p-3 text-sm"><input type="checkbox" className="mt-0.5 h-5 w-5 shrink-0 accent-teal-700" checked={ok} onChange={(e) => setOk(e.target.checked)} /><span>{d.accept}</span></label>
      <Button
        className="mt-3"
        disabled={!ok || busy}
        onClick={async () => {
          setBusy(true);
          setError(null);
          try { await put("/lab/settings", { enabled: true, acknowledged: true }); onDone(); } catch (e) { setError(e as ApiError); setBusy(false); }
        }}
      >
        Activar el laboratorio
      </Button>
      <div className="mt-3"><ErrorBox error={error} /></div>
    </Card>
  );
}

function PriceCard({ c, busy, onRefresh }: { c: LabCoin; busy: boolean; onRefresh: () => void }) {
  const m = c.market;
  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-sm text-slate-600">{c.name} ({c.symbol})</p>
          <p className="text-2xl font-semibold tabular-nums">{formatUSD(c.price)}</p>
          <p className="flex flex-wrap items-center gap-2 text-sm"><span className="tabular-nums">{signed(c.change_24h)} en 24 horas</span><Badge tone={TONE[c.status]}>{c.status_label}</Badge></p>
          <p className="text-xs text-slate-500">{c.as_of && <>Precio del {formatDateTime(c.as_of)}</>}</p>
        </div>
        <Button variant="secondary" disabled={busy} onClick={onRefresh}>{busy ? "Actualizando…" : "Actualizar"}</Button>
      </div>
      <div className="mt-3 border-t border-slate-100 pt-2 text-sm text-slate-700">
        {m.check === "coincide" && <p>Dos fuentes coinciden en el precio{m.divergence !== null && <> (se apartan {formatPct(m.divergence, 2)})</>}.</p>}
        {m.check === "sin_comprobar" && <p>El precio todavía no se ha podido comparar con una segunda fuente.</p>}
        {m.check === "difiere" && <Notice tone="amber">Las dos fuentes no coinciden en el precio (se apartan {formatPct(m.divergence, 1)}). Mientras tanto no se emiten señales.</Notice>}
        {m.market_cap_usd !== null && <p>Tamaño de mercado: US$ {Math.round(m.market_cap_usd / 1e9).toLocaleString("es-CO")} mil millones{m.rank && <>, puesto {m.rank} del mundo</>}.</p>}
      </div>
      <div className="mt-2"><SourceLine source={c.source} url={c.source_url} />{m.as_of && <p className="text-xs text-slate-500"><a className="underline" href={m.source_url} target="_blank" rel="noreferrer noopener">Data provided by CoinGecko</a> · {formatDateTime(m.as_of)}</p>}</div>
    </Card>
  );
}

function RealMoney({ d, coin }: { d: LabOverview; coin: LabCoin }) {
  const [guide, setGuide] = useState(false);
  const lock = d.locks.crypto_guide;
  return (
    <Card title="¿Y con dinero real?">
      {lock.open ? (
        <>
          <p className="text-sm text-slate-700">Completaste la preparación. La guía de 10 pasos revisa tu semáforo y tu límite especulativo, y te da 72 horas para pensarlo. No está hecha para seguir señales.</p>
          {guide ? <StartGuide key={coin.symbol} cryptoId={coin.asset_id} amount={null} onCancel={() => setGuide(false)} /> : <Button className="mt-3" variant="secondary" onClick={() => setGuide(true)}>Abrir la guía de {coin.name}</Button>}
        </>
      ) : (
        <>
          <p className="text-sm text-slate-700">Por ahora está bloqueado, a propósito. La guía se abre cuando completes:</p>
          <LockList lock={lock} />
        </>
      )}
    </Card>
  );
}

function Lab({ me }: { me: Me }) {
  const q = useApi<LabOverview>("/lab");
  const [symbol, setSymbol] = useState<Coin>("BTC");
  const [tab, setTab] = useState<Tab>("mercado");
  const [draft, setDraft] = useState<{ signal?: LabSignal } | null>(null);
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);
  const [error, setError] = useState<ApiError | null>(null);
  const started = useRef(false);
  const d = q.data;

  useEffect(() => {
    const read = () => {
      const h = window.location.hash.slice(1) as Tab;
      if (TABS.some(([k]) => k === h)) setTab(h);
    };
    read();
    window.addEventListener("hashchange", read);
    return () => window.removeEventListener("hashchange", read);
  }, []);
  const go = (t: Tab) => {
    setTab(t);
    window.history.replaceState(null, "", `#${t}`);
  };

  const reload = q.reload;
  const refresh = useCallback(async (coins: Coin[]) => {
    setBusy(true);
    setError(null);
    try {
      for (const c of coins) await post("/lab/refresh", { symbol: c });
    } catch (e) {
      setError(e as ApiError);
    }
    await reload();
    setVersion((v) => v + 1);
    setBusy(false);
  }, [reload]);

  // Al abrir se traen los datos que falten, una sola vez.
  useEffect(() => {
    if (!d?.enabled || started.current) return;
    started.current = true;
    const old = d.coins.filter((c) => c.status !== "casi_en_vivo" || c.loading.length).map((c) => c.symbol);
    if (old.length) refresh(old);
  }, [d, refresh]);

  if (!d) return q.error ? <ErrorBox error={q.error} onRetry={q.reload} /> : <Loading />;
  const coin = d.coins.find((c) => c.symbol === symbol);
  const advanced = me.profile.detail_mode === "avanzado";
  return (
    <div className="space-y-4">
      <div>
        <Link href="/oportunidades" className="text-sm text-teal-800 underline">Todas las oportunidades</Link>
        <h1 className="mt-1 text-xl font-semibold">{d.title}</h1>
        <p className="mt-1"><Badge tone="rose">{d.label}</Badge></p>
      </div>
      {!d.enabled && <Welcome d={d} onDone={q.reload} />}
      {coin && (
        <>
          <Choice label="Moneda" value={symbol} options={d.coins.map((c) => [c.symbol, c.name])} onChange={(s) => { setSymbol(s); setDraft(null); }} />
          <PriceCard c={coin} busy={busy} onRefresh={() => refresh([symbol])} />
          <ErrorBox error={error} />
          {busy && coin.loading.length > 0 && <Notice tone="teal">Estamos trayendo varios años de historia. La primera vez puede tardar cerca de un minuto; si sales, sigue sola.</Notice>}
          {!busy && coin.loading.length > 0 && <Notice>Falta parte de la historia. Se completa sola en la próxima tarea automática (cada 30 minutos) o si pulsas «Actualizar».</Notice>}
          <Choice label="Sección" value={tab} options={TABS} onChange={go} />
          <div key={tab === "practica" ? "practica" : version}>
            {tab === "mercado" && <MarketView coin={coin} advanced={advanced} />}
            {tab === "senales" && <SignalsView onPractice={(s) => { setSymbol(s.symbol); setDraft({ signal: s }); go("practica"); }} />}
            {tab === "practica" && <PracticeView coin={coin} draft={draft} setDraft={setDraft} onChange={q.reload} />}
            {tab === "pruebas" && <TestsView coin={coin} advanced={advanced} />}
          </div>
          <RealMoney d={d} coin={coin} />
        </>
      )}
    </div>
  );
}

function WithMe() {
  const me = useApi<Me>("/me");
  if (!me.data) return me.error ? <ErrorBox error={me.error} onRetry={me.reload} /> : <Loading />;
  return <Lab me={me.data} />;
}

export default function Page() {
  return <AppShell><WithMe /></AppShell>;
}
