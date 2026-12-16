"use client";
import { cloneElement, useEffect, useId, useState, type ReactElement, type ReactNode } from "react";
import { formatCOP, parseMoney, parsePct } from "@/lib/format";
import type { Light } from "@/lib/types";

export function Card({ title, children, className = "", id }: { title?: ReactNode; children: ReactNode; className?: string; id?: string }) {
  return (
    <section id={id} className={`rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5 ${className}`}>
      {title && <h2 className="mb-3 text-base font-semibold text-slate-800">{title}</h2>}
      {children}
    </section>
  );
}

export function Button({
  children,
  variant = "primary",
  className = "",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost" | "danger" }) {
  const styles = {
    primary: "bg-teal-700 text-white hover:bg-teal-800 disabled:bg-slate-300",
    secondary: "border border-slate-300 bg-white text-slate-800 hover:bg-slate-50 disabled:text-slate-400",
    ghost: "text-teal-800 hover:bg-teal-50",
    danger: "border border-rose-200 bg-white text-rose-700 hover:bg-rose-50",
  }[variant];
  return (
    <button
      {...props}
      className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed ${styles} ${className}`}
    >
      {children}
    </button>
  );
}

/**
 * Campo con etiqueta asociada por id (no envolvente): así un botón "?" del glosario dentro de la
 * etiqueta no se convierte en el control etiquetado.
 */
export function Field({ label, hint, children }: { label: ReactNode; hint?: ReactNode; children: ReactElement<{ id?: string }> }) {
  const auto = useId();
  const id = children.props.id ?? auto;
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-medium text-slate-700">
        {label}
      </label>
      {cloneElement(children, { id })}
      {hint && <span className="mt-1 block text-xs text-slate-500">{hint}</span>}
    </div>
  );
}

const inputCls =
  "w-full min-h-11 rounded-xl border border-slate-300 bg-white px-3 py-2 text-base text-slate-900 outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-100";

export function TextInput(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={`${inputCls} ${props.className ?? ""}`} />;
}

export function Select(props: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} className={`${inputCls} ${props.className ?? ""}`} />;
}

export function TextArea(props: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea rows={3} {...props} className={`${inputCls} ${props.className ?? ""}`} />;
}

/** Campo en pesos: muestra separadores de miles y entrega un número. */
export function MoneyInput({ value, onChange, placeholder = "$0", id }: { value: number | null; onChange: (v: number | null) => void; placeholder?: string; id?: string }) {
  const [text, setText] = useState(value === null ? "" : formatCOP(value));
  useEffect(() => {
    const parsed = parseMoney(text);
    if (parsed !== value) setText(value === null ? "" : formatCOP(value));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value]);
  return (
    <input
      id={id}
      inputMode="numeric"
      className={inputCls}
      placeholder={placeholder}
      value={text}
      onChange={(e) => {
        setText(e.target.value);
        const v = parseMoney(e.target.value);
        onChange(v === null ? null : Math.max(0, v));
      }}
      onBlur={() => setText(value === null ? "" : formatCOP(value))}
    />
  );
}

/** Campo de porcentaje: el usuario escribe 28,5 y se entrega 0.285. */
export function PctInput({ value, onChange, placeholder = "0", id }: { value: number | null; onChange: (v: number | null) => void; placeholder?: string; id?: string }) {
  const [text, setText] = useState(value === null ? "" : String(+(value * 100).toFixed(4)).replace(".", ","));
  return (
    <div className="relative">
      <input
        id={id}
        inputMode="decimal"
        className={`${inputCls} pr-10`}
        placeholder={placeholder}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          onChange(parsePct(e.target.value));
        }}
      />
      <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-slate-500">%</span>
    </div>
  );
}

const LIGHT_STYLES: Record<Light, { dot: string; bg: string; text: string; label: string }> = {
  rojo: { dot: "bg-rose-500", bg: "bg-rose-50 border-rose-200", text: "text-rose-900", label: "Rojo" },
  amarillo: { dot: "bg-amber-400", bg: "bg-amber-50 border-amber-200", text: "text-amber-900", label: "Amarillo" },
  verde: { dot: "bg-emerald-500", bg: "bg-emerald-50 border-emerald-200", text: "text-emerald-900", label: "Verde" },
};

export function LightBadge({ light }: { light: Light }) {
  const s = LIGHT_STYLES[light];
  return (
    <span className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-sm font-medium ${s.bg} ${s.text}`}>
      <span className={`h-3 w-3 rounded-full ${s.dot}`} aria-hidden />
      Semáforo {s.label.toLowerCase()}
    </span>
  );
}

export function lightPanel(light: Light) {
  return LIGHT_STYLES[light];
}

export function Badge({ children, tone = "slate" }: { children: ReactNode; tone?: "slate" | "green" | "amber" | "rose" | "teal" }) {
  const t = {
    slate: "bg-slate-100 text-slate-700",
    green: "bg-emerald-100 text-emerald-800",
    amber: "bg-amber-100 text-amber-900",
    rose: "bg-rose-100 text-rose-800",
    teal: "bg-teal-100 text-teal-900",
  }[tone];
  return <span className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium ${t}`}>{children}</span>;
}

export function Loading({ text = "Cargando…" }: { text?: string }) {
  return (
    <div className="flex items-center gap-3 py-6 text-slate-600" role="status">
      <span className="h-5 w-5 animate-spin rounded-full border-2 border-slate-300 border-t-teal-700" aria-hidden />
      {text}
    </div>
  );
}

export function ErrorBox({ error, onRetry }: { error: { message: string } | null; onRetry?: () => void }) {
  if (!error) return null;
  return (
    <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-900" role="alert">
      {error.message}
      {onRetry && (
        <button className="ml-3 underline" onClick={onRetry}>
          Reintentar
        </button>
      )}
    </div>
  );
}

export function Notice({ children, tone = "slate" }: { children: ReactNode; tone?: "slate" | "amber" | "teal" }) {
  const t = { slate: "bg-slate-50 border-slate-200 text-slate-700", amber: "bg-amber-50 border-amber-200 text-amber-900", teal: "bg-teal-50 border-teal-200 text-teal-900" }[tone];
  return <div className={`rounded-xl border p-3 text-sm ${t}`}>{children}</div>;
}

export function Money({ value, className = "" }: { value: number | string | null | undefined; className?: string }) {
  return <span className={`tabular-nums ${className}`}>{formatCOP(value)}</span>;
}
