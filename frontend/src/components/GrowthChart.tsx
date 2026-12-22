"use client";
import { useEffect, useRef, useState } from "react";
import { formatCOP, formatDate, formatShort } from "@/lib/format";

type Point = { d: string; v: number };
const H = 220, TOP = 14, BOTTOM = 24, LEFT = 46, RIGHT = 12;

function ticks(max: number): number[] {
  const raw = max / 4;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw)!;
  return Array.from({ length: Math.ceil(max / step) + 1 }, (_, i) => i * step);
}

/** Una sola serie: cómo habría cambiado $1.000.000 puesto al comienzo. Se lee con el dedo, el mouse, las flechas o la tabla. */
export function GrowthChart({ data, label }: { data: Point[]; label: string }) {
  const box = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(600);
  const [at, setAt] = useState<number | null>(null);
  useEffect(() => {
    if (!box.current) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(260, e.contentRect.width)));
    ro.observe(box.current);
    return () => ro.disconnect();
  }, []);
  if (data.length < 2) return null;

  const yt = ticks(Math.max(...data.map((p) => p.v)));
  const top = yt[yt.length - 1];
  const x = (i: number) => LEFT + (i / (data.length - 1)) * (w - LEFT - RIGHT);
  const y = (v: number) => TOP + (1 - v / top) * (H - TOP - BOTTOM);
  const path = data.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.v).toFixed(1)}`).join("");
  const first = Number(data[0].d.slice(0, 4)), last = Number(data[data.length - 1].d.slice(0, 4));
  const every = Math.max(1, Math.ceil((last - first) / Math.max(2, Math.floor((w - LEFT) / 70))));
  const years = data.map((p, i) => ({ y: Number(p.d.slice(0, 4)), i, jan: p.d.slice(5, 7) === "01" })).filter((p) => p.jan && (p.y - first) % every === 0);
  const yearly = data.filter((p, i) => i === data.length - 1 || data[i + 1].d.slice(0, 4) !== p.d.slice(0, 4));
  const pick = (clientX: number) => {
    const r = box.current!.getBoundingClientRect();
    setAt(Math.min(data.length - 1, Math.max(0, Math.round(((clientX - r.left - LEFT) / (w - LEFT - RIGHT)) * (data.length - 1)))));
  };
  const p = at === null ? null : data[at];

  return (
    <figure>
      <figcaption className="text-sm text-slate-700">{label}</figcaption>
      <div
        ref={box}
        className="relative mt-2 touch-pan-y select-none"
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
            setAt((i) => Math.min(data.length - 1, Math.max(0, (i ?? data.length - 1) + step)));
          }
        }}
      >
        <svg width={w} height={H} className="block" aria-hidden>
          {yt.map((t) => (
            <g key={t}>
              <line x1={LEFT} x2={w - RIGHT} y1={y(t)} y2={y(t)} stroke="#e7e7e7" />
              <text x={LEFT - 6} y={y(t) + 4} textAnchor="end" fontSize="11" fill="#666666">{formatShort(t)}</text>
            </g>
          ))}
          {years.map((k) => <text key={k.i} x={x(k.i)} y={H - 6} textAnchor="middle" fontSize="11" fill="#666666">{k.y}</text>)}
          <path d={path} fill="none" stroke="#257de0" strokeWidth="2" strokeLinejoin="round" />
          {p && at !== null && (
            <>
              <line x1={x(at)} x2={x(at)} y1={TOP} y2={H - BOTTOM} stroke="#666666" strokeWidth="1" />
              <circle cx={x(at)} cy={y(p.v)} r="5" fill="#257de0" stroke="#ffffff" strokeWidth="2" />
            </>
          )}
        </svg>
        {p && at !== null && (
          <div className="pointer-events-none absolute top-0 rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs shadow" style={x(at) > w / 2 ? { right: w - x(at) + 10 } : { left: x(at) + 10 }} role="status">
            <strong className="block text-sm tabular-nums text-slate-900">{formatCOP(p.v)}</strong>
            <span className="text-slate-600">{formatDate(p.d)}</span>
          </div>
        )}
      </div>
      <details className="mt-1 text-sm text-slate-700">
        <summary className="min-h-8 cursor-pointer text-teal-800">Ver como tabla (cierre de cada año)</summary>
        <table className="mt-1 w-full max-w-xs text-left">
          <tbody>{yearly.map((q) => <tr key={q.d} className="border-t border-slate-100"><td className="py-1">{formatDate(q.d)}</td><td className="py-1 text-right tabular-nums">{formatCOP(q.v)}</td></tr>)}</tbody>
        </table>
      </details>
    </figure>
  );
}
