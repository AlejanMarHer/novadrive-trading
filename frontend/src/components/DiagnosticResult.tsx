"use client";
import Link from "next/link";
import { ExplainSimple } from "@/components/ExplainSimple";
import { Term } from "@/components/Term";
import { Badge, Card, lightPanel, LightBadge, Money, Notice } from "@/components/ui";
import { formatDate, formatPct } from "@/lib/format";
import { DEBT_LABELS, PROFILE_LABELS, type Diagnostic } from "@/lib/types";

const BUCKET_LABELS = {
  corto: { title: "Corto plazo", sub: "menos de 1 año" },
  mediano: { title: "Mediano plazo", sub: "1 a 5 años" },
  largo: { title: "Largo plazo", sub: "más de 5 años" },
} as const;

export function DiagnosticResultView({ d, advanced }: { d: Diagnostic; advanced: boolean }) {
  const r = d.result;
  const tx = d.texts;
  const panel = lightPanel(r.traffic_light);
  const fundPct = r.emergency_fund.target > 0 ? Math.min(100, (r.emergency_fund.current / r.emergency_fund.target) * 100) : 100;

  return (
    <div className="space-y-4">
      <section className={`rounded-2xl border p-5 ${panel.bg}`}>
        <LightBadge light={r.traffic_light} />
        <h2 className={`mt-3 text-xl font-semibold ${panel.text}`}>{tx.traffic_light.title}</h2>
        <p className={`mt-1 ${panel.text}`}>{tx.traffic_light.text}</p>
        <ul className={`mt-3 list-disc space-y-1 pl-5 text-sm ${panel.text}`}>
          {tx.reasons.map((x) => (
            <li key={x}>{x}</li>
          ))}
        </ul>
      </section>

      <ExplainSimple kind="diagnostico" />

      <Card title="Tu siguiente paso">
        <p className="font-medium text-slate-900">{tx.primary_action.title}</p>
        <p className="mt-1 text-sm text-slate-700">{tx.primary_action.text}</p>
      </Card>

      <Card title={<Term k="capital_invertible">Capital realmente invertible</Term>}>
        <p className="text-3xl font-semibold">
          <Money value={r.investable_capital} />
        </p>
        <p className="mt-1 text-sm text-slate-600">
          De tus <Money value={r.available_savings} /> disponibles, primero apartamos lo que necesitas para estar tranquilo:
        </p>
        <ul className="mt-3 divide-y divide-slate-100 text-sm">
          {r.waterfall.map((w) => (
            <li key={w.code} className="flex items-start justify-between gap-3 py-2">
              <span className="text-slate-700">
                {tx.waterfall[w.code]}
                {w.missing > 0 && (
                  <span className="block text-xs text-amber-800">
                    Aún faltarían <Money value={w.missing} /> (con ahorros futuros)
                  </span>
                )}
              </span>
              <span className="text-right font-medium text-slate-900">
                − <Money value={w.assigned} />
              </span>
            </li>
          ))}
        </ul>
      </Card>

      <Card title={<Term k="fondo_emergencia">Fondo de emergencia</Term>}>
        <div className="h-3 w-full overflow-hidden rounded-full bg-slate-100" aria-hidden>
          <div className={`h-3 ${fundPct >= 100 ? "bg-emerald-500" : "bg-amber-400"}`} style={{ width: `${fundPct}%` }} />
        </div>
        <p className="mt-2 text-sm text-slate-700">
          Tienes <Money value={r.emergency_fund.current} /> de <Money value={r.emergency_fund.target} /> ({r.emergency_fund.months_target} meses de gastos
          esenciales).
          {r.emergency_fund.months_covered !== null && <> Hoy cubre {String(r.emergency_fund.months_covered).replace(".", ",")} meses.</>}
        </p>
        {r.emergency_fund.gap > 0 && (
          <p className="mt-1 text-sm font-medium text-amber-900">
            Faltan <Money value={r.emergency_fund.gap} />.
          </p>
        )}
      </Card>

      {r.debts.length > 0 && (
        <Card title="Tus deudas frente a invertir">
          <ul className="space-y-3">
            {r.debts.map((debt) => (
              <li key={debt.id} className="rounded-xl border border-slate-200 p-3 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium">
                    {debt.name} <span className="text-slate-500">· {DEBT_LABELS[debt.kind] ?? debt.kind}</span>
                  </span>
                  {debt.is_expensive === true && <Badge tone="rose">Conviene pagarla primero</Badge>}
                  {debt.is_expensive === false && <Badge tone="green">No es cara frente a invertir</Badge>}
                  {debt.is_expensive === null && <Badge tone="amber">Sin tasa de referencia para comparar</Badge>}
                </div>
                <p className="mt-1 text-slate-700">
                  Saldo <Money value={debt.balance} /> a {formatPct(debt.rate_ea)} <Term k="tasa_ea">EA</Term>: te cuesta unos{" "}
                  <Money value={debt.annual_interest_cost} /> al año.
                </p>
                {debt.annual_reference_return !== null && (
                  <p className="text-slate-700">
                    Ese mismo dinero en un CDT de referencia rendiría unos <Money value={debt.annual_reference_return} />. Diferencia:{" "}
                    <strong>
                      <Money value={debt.annual_difference} />
                    </strong>{" "}
                    al año.
                  </p>
                )}
              </li>
            ))}
          </ul>
          {r.debt_rule.reference_rate_ea === null ? (
            <Notice tone="amber">
              Para comparar necesitamos la tasa de referencia de CDT con su fuente y fecha.{" "}
              <Link href="/configuracion#parametros" className="underline">
                Registrarla
              </Link>
            </Notice>
          ) : (
            <p className="mt-2 text-xs text-slate-500">
              Regla: una deuda es cara si su tasa supera la tasa de referencia de CDT ({formatPct(r.debt_rule.reference_rate_ea)}) más un margen de{" "}
              {formatPct(r.debt_rule.margin)}. Cálculo anual aproximado con el saldo actual.
            </p>
          )}
        </Card>
      )}

      <Card title="Propuesta por horizontes (para revisar)">
        <p className="mb-3 text-sm text-slate-600">
          Es una propuesta para que la revises con calma, no una orden. Tu perfil efectivo es{" "}
          <strong>{PROFILE_LABELS[r.profile.effective]}</strong>: {tx.profile_description}
        </p>
        <div className="grid gap-3 sm:grid-cols-3">
          {(["corto", "mediano", "largo"] as const).map((k) => {
            const b = r.buckets[k];
            return (
              <div key={k} className="rounded-xl border border-slate-200 p-3">
                <p className="text-sm font-semibold">{BUCKET_LABELS[k].title}</p>
                <p className="text-xs text-slate-500">{BUCKET_LABELS[k].sub}</p>
                <p className="mt-2 text-xl font-semibold">
                  <Money value={b.amount} />
                </p>
                <p className="mt-1 text-xs text-slate-600">{tx.vehicles[k]}</p>
                {b.goals.filter((g) => g.assigned > 0).map((g) => (
                  <p key={g.id} className="mt-1 text-xs text-slate-700">
                    • {g.name}: <Money value={g.assigned} /> de <Money value={g.need} />
                  </p>
                ))}
                {k === "corto" && r.buckets.corto.unassigned > 0 && (
                  <p className="mt-1 text-xs text-slate-700">
                    • Sin objetivo asignado: <Money value={r.buckets.corto.unassigned} /> (define un objetivo para decidir su plazo)
                  </p>
                )}
                {k === "largo" && r.buckets.largo.etf_pct_range[1] > 0 && (
                  <p className="mt-2 text-xs text-slate-700">
                    Parte en <Term k="etf">ETF</Term> amplios: entre {formatPct(r.buckets.largo.etf_pct_range[0], 0)} y{" "}
                    {formatPct(r.buckets.largo.etf_pct_range[1], 0)} (<Money value={r.buckets.largo.etf_amount_range[0]} /> a{" "}
                    <Money value={r.buckets.largo.etf_amount_range[1]} />).
                  </p>
                )}
              </div>
            );
          })}
        </div>
        <p className="mt-3 text-xs text-slate-500">
          Ninguna inversión se hace sin la guía paso a paso (llega en la Fase 2 para CDT y fondos de liquidez).
        </p>
      </Card>

      {tx.warnings.length > 0 && (
        <Card title="Para tener en cuenta">
          <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">
            {tx.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </Card>
      )}

      {advanced && (
        <Card title="Detalle técnico">
          <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
            <dt className="text-slate-500">Ingreso mensual</dt>
            <dd><Money value={r.cash_flow.income} /></dd>
            <dt className="text-slate-500">Gastos esenciales</dt>
            <dd><Money value={r.cash_flow.essential_expenses} /></dd>
            <dt className="text-slate-500">Cuotas de deudas</dt>
            <dd><Money value={r.cash_flow.debt_payments} /></dd>
            <dt className="text-slate-500">Excedente mensual</dt>
            <dd><Money value={r.cash_flow.monthly_surplus} /></dd>
            <dt className="text-slate-500">Gastos próximos 12 meses</dt>
            <dd><Money value={r.upcoming_expenses_12m} /></dd>
            <dt className="text-slate-500">Umbral de deuda cara</dt>
            <dd>{formatPct(r.debt_rule.threshold_ea)}</dd>
            <dt className="text-slate-500">Origen del perfil</dt>
            <dd>{r.profile.source.replaceAll("_", " ")}</dd>
          </dl>
        </Card>
      )}

      <p className="text-sm text-slate-600">
        Calculado el {formatDate(r.computed_on)}. Te recordaremos repetirlo el {formatDate(r.next_review)} o antes si cambia algo importante
        (empleo, una deuda o un gasto grande).
      </p>
    </div>
  );
}
