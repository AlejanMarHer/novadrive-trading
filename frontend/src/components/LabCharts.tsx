"use client";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { formatDate, formatDateTime, formatPct, formatUSD } from "@/lib/format";
import type { LabChart, LabTest } from "@/lib/types";

const UP = "#257de0", DOWN = "#e34948", HOLD = "#eb6834", INK = "#666666", GRID = "#e7e7e7"; // pares validados para daltonismo sobre blanco
const LEFT = 8, RIGHT = 62, TOP = 10, BOTTOM = 22;

function niceTicks(lo: number, hi: number, n = 4): number[] {
  const raw = (hi - lo) / n, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw)!;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) out.push(v);
  return out;
}

const number = (v: number) => v.toLocaleString("es-CO", { maximumFractionDigits: v < 100 ? 2 : 0 });

/** Marco común: ancho adaptable, lectura con dedo, mouse o flechas, y globo con los datos del punto. */
function Frame({ n, height, label, children, tip }: { n: number; height: number; label: string; children: (w: number, x: (i: number) => number, at: number | null) => ReactNode; tip: (i: number) => ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(600);
  const [at, setAt] = useState<number | null>(null);
  useEffect(() => {
    if (!box.current) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(260, e.contentRect.width)));
    ro.observe(box.current);
    return () => ro.disconnect();
  }, []);
  const slot = (w - LEFT - RIGHT) / n;
  const x = (i: number) => LEFT + (i + 0.5) * slot;
  const clamp = (i: number) => Math.min(n - 1, Math.max(0, i));
  const pick = (clientX: number) => setAt(clamp(Math.floor((clientX - box.current!.getBoundingClientRect().left - LEFT) / slot)));
  const now = at === null ? null : clamp(at);
  return (
    <div
      ref={box}
      className="relative touch-pan-y select-none"
      tabIndex={0}
      role="group"
      aria-label={`Gráfica: ${label}. Usa las flechas para recorrerla.`}
      onPointerMove={(e) => pick(e.clientX)}
      onPointerDown={(e) => pick(e.clientX)}
      onPointerLeave={() => setAt(null)}
      onBlur={() => setAt(null)}
      onKeyDown={(e) => {
        const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
        if (step) {
          e.preventDefault();
          setAt((i) => clamp((i ?? n - 1) + step));
        }
      }}
    >
      <svg width={w} height={height} className="block" aria-hidden>{children(w, x, now)}</svg>
      {now !== null && (
        <div className="pointer-events-none absolute top-0 rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs text-slate-700 shadow" style={x(now) > w / 2 ? { right: w - x(now) + 12 } : { left: x(now) + 12 }} role="status">
          {tip(now)}
        </div>
      )}
    </div>
  );
}

function Axis({ w, h, ticks, y, format }: { w: number; h: number; ticks: number[]; y: (v: number) => number; format: (v: number) => string }) {
  return <>{ticks.filter((t) => y(t) > 4 && y(t) < h).map((t) => (
    <g key={t}>
      <line x1={LEFT} x2={w - RIGHT} y1={y(t)} y2={y(t)} stroke={GRID} />
      <text x={w - RIGHT + 6} y={y(t) + 4} fontSize="11" fill={INK}>{format(t)}</text>
    </g>
  ))}</>;
}

function Key({ color, children, dash }: { color: string; children: ReactNode; dash?: string }) {
  return <span className="inline-flex items-center gap-1.5"><svg width="16" height="8" aria-hidden><line x1="0" x2="16" y1="4" y2="4" stroke={color} strokeWidth="2" strokeDasharray={dash} /></svg>{children}</span>;
}

function dateLabels(times: number[], w: number, intraday: boolean) {
  const n = Math.max(2, Math.floor((w - LEFT - RIGHT) / 90));
  const short = times[times.length - 1] - times[0] < 370 * 86400;
  return Array.from({ length: n }, (_, k) => Math.round(((k + 0.5) / n) * (times.length - 1))).map((i) => {
    const d = new Date(times[i] * 1000);
    return { i, text: intraday ? d.toLocaleString("es-CO", { day: "numeric", month: "short", hour: "numeric" }) : d.toLocaleDateString("es-CO", short ? { day: "numeric", month: "short" } : { month: "short", year: "2-digit" }) };
  });
}

export function CandleChart({ data }: { data: LabChart }) {
  const all = data.candles;
  const [narrow, setNarrow] = useState(false);
  useEffect(() => setNarrow(window.innerWidth < 640), []);
  const cut = narrow ? Math.max(0, all.length - 70) : Math.max(0, all.length - 140); // en pantallas pequeñas las velas serían ilegibles
  const c = all.slice(cut);
  if (c.length < 2) return null;
  const e50 = data.lines.ema50?.slice(cut) ?? [], e200 = data.lines.ema200?.slice(cut) ?? [];
  const values = [...c.flatMap((k) => [k[2], k[3]]), ...[...e50, ...e200].filter((v): v is number => v !== null)];
  const lo = Math.min(...values), hi = Math.max(...values), H = 280;
  const y = (v: number) => TOP + ((hi - v) / (hi - lo || 1)) * (H - TOP - BOTTOM);
  const line = (vals: (number | null)[], x: (i: number) => number) => vals.map((v, i) => (v === null ? "" : `${i && vals[i - 1] !== null ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`)).join("");
  const intraday = data.timeframe !== "1d" && data.timeframe !== "4h";
  return (
    <figure>
      <figcaption className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
        <span className="inline-flex items-center gap-1.5"><span className="inline-block h-3 w-2 border-2" style={{ borderColor: UP }} aria-hidden />Subió (vela vacía)</span>
        <span className="inline-flex items-center gap-1.5"><span className="inline-block h-3 w-2" style={{ background: DOWN }} aria-hidden />Bajó (vela llena)</span>
        {e200.length > 0 && <><Key color={INK} dash="4 3">Promedio de 50 velas</Key><Key color={INK}>Promedio de 200 velas</Key></>}
      </figcaption>
      <Frame
        n={c.length}
        height={H}
        label={`precio de ${data.symbol} en dólares, velas de ${data.label}`}
        tip={(i) => {
          const [t, o, h, l, cl] = c[i];
          return <><strong className="block text-sm tabular-nums text-slate-900">Cerró en {formatUSD(cl)}</strong><span className="block">{data.timeframe === "1d" ? formatDate(new Date(t * 1000).toISOString()) : formatDateTime(new Date(t * 1000).toISOString())}</span><span className="block tabular-nums">Abrió en {number(o)}</span><span className="block tabular-nums">Entre {number(l)} y {number(h)}</span></>;
        }}
      >
        {(w, x, at) => {
          const body = Math.max(2, Math.min(10, ((w - LEFT - RIGHT) / c.length) * 0.65));
          return (
            <>
              <Axis w={w} h={H - BOTTOM} ticks={niceTicks(lo, hi)} y={y} format={number} />
              {dateLabels(c.map((k) => k[0]), w, intraday).map((d) => <text key={d.i} x={x(d.i)} y={H - 6} textAnchor="middle" fontSize="11" fill={INK}>{d.text}</text>)}
              {at !== null && <line x1={x(at)} x2={x(at)} y1={TOP} y2={H - BOTTOM} stroke={INK} />}
              {c.map(([t, o, h, l, cl], i) => {
                const up = cl >= o, top = y(Math.max(o, cl)), size = Math.max(1, Math.abs(y(o) - y(cl)));
                return (
                  <g key={t} stroke={up ? UP : DOWN}>
                    <line x1={x(i)} x2={x(i)} y1={y(h)} y2={y(l)} />
                    <rect x={x(i) - body / 2} y={top} width={body} height={size} fill={up ? "#ffffff" : DOWN} />
                  </g>
                );
              })}
              <path d={line(e50, x)} fill="none" stroke={INK} strokeWidth="1.5" strokeDasharray="4 3" />
              <path d={line(e200, x)} fill="none" stroke={INK} strokeWidth="1.5" />
            </>
          );
        }}
      </Frame>
      <details className="mt-1 text-sm text-slate-700">
        <summary className="min-h-8 cursor-pointer text-teal-800">Ver como tabla (últimas 10 velas)</summary>
        <div className="overflow-x-auto">
          <table className="mt-1 w-full text-right text-xs tabular-nums">
            <thead><tr className="text-slate-500"><th className="py-1 text-left font-normal">Abrió el</th><th className="font-normal">Apertura</th><th className="font-normal">Máximo</th><th className="font-normal">Mínimo</th><th className="font-normal">Cierre</th></tr></thead>
            <tbody>{c.slice(-10).reverse().map((k) => <tr key={k[0]} className="border-t border-slate-100"><td className="py-1 text-left">{formatDateTime(new Date(k[0] * 1000).toISOString())}</td>{k.slice(1, 5).map((v, i) => <td key={i}>{number(v)}</td>)}</tr>)}</tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}

/** Cuánto habrían quedado 100 dólares: la estrategia frente a no hacer nada. */
export function TestChart({ test }: { test: LabTest }) {
  const c = test.curve, H = 200;
  const hi = Math.max(...c.flatMap((k) => [k[1], k[2]])) * 100;
  const y = (v: number) => TOP + (1 - (v * 100) / hi) * (H - TOP - BOTTOM);
  const path = (k: 1 | 2, x: (i: number) => number) => c.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[k]).toFixed(1)}`).join("");
  const yearly = c.filter((p, i) => i === c.length - 1 || new Date(c[i + 1][0] * 1000).getUTCFullYear() !== new Date(p[0] * 1000).getUTCFullYear());
  return (
    <figure>
      <figcaption className="mb-1 text-sm text-slate-700">Cuánto habrían quedado US$ 100
        <span className="mt-1 flex flex-wrap gap-x-4 text-xs text-slate-600"><Key color={UP}>Siguiendo la estrategia</Key><Key color={HOLD}>Comprando una vez y esperando</Key></span>
      </figcaption>
      <Frame
        n={c.length}
        height={H}
        label={`${test.name} comparada con esperar`}
        tip={(i) => <><span className="block">{formatDate(new Date(c[i][0] * 1000).toISOString())}</span><span className="block">Estrategia: <strong className="tabular-nums text-slate-900">US$ {number(c[i][1] * 100)}</strong></span><span className="block">Esperar: <strong className="tabular-nums text-slate-900">US$ {number(c[i][2] * 100)}</strong></span></>}
      >
        {(w, x, at) => (
          <>
            <Axis w={w} h={H - BOTTOM + 1} ticks={niceTicks(0, hi, 3)} y={(v) => y(v / 100)} format={(v) => `$${number(v)}`} />
            {dateLabels(c.map((k) => k[0]), w, false).map((d) => <text key={d.i} x={x(d.i)} y={H - 6} textAnchor="middle" fontSize="11" fill={INK}>{d.text}</text>)}
            <path d={path(2, x)} fill="none" stroke={HOLD} strokeWidth="2" strokeLinejoin="round" />
            <path d={path(1, x)} fill="none" stroke={UP} strokeWidth="2" strokeLinejoin="round" />
            {at !== null && <><line x1={x(at)} x2={x(at)} y1={TOP} y2={H - BOTTOM} stroke={INK} />{([[1, UP], [2, HOLD]] as const).map(([k, color]) => <circle key={k} cx={x(at)} cy={y(c[at][k])} r="4" fill={color} stroke="#ffffff" strokeWidth="2" />)}</>}
          </>
        )}
      </Frame>
      <details className="mt-1 text-sm text-slate-700">
        <summary className="min-h-8 cursor-pointer text-teal-800">Ver como tabla (cierre de cada año)</summary>
        <table className="mt-1 w-full max-w-sm text-right text-xs tabular-nums">
          <thead><tr className="text-slate-500"><th className="py-1 text-left font-normal">Fecha</th><th className="font-normal">Estrategia</th><th className="font-normal">Esperar</th></tr></thead>
          <tbody>{yearly.map((p) => <tr key={p[0]} className="border-t border-slate-100"><td className="py-1 text-left">{formatDate(new Date(p[0] * 1000).toISOString())}</td><td>US$ {number(p[1] * 100)}</td><td>US$ {number(p[2] * 100)}</td></tr>)}</tbody>
        </table>
      </details>
    </figure>
  );
}

export const signed = (v: number | null | undefined, decimals = 1) => (v === null || v === undefined ? "—" : `${v > 0 ? "+" : ""}${formatPct(v, decimals)}`);
