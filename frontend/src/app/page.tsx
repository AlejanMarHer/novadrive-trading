"use client";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { SourceBadge } from "@/components/market";
import { Term } from "@/components/Term";
import { Card, ErrorBox, LightBadge, Loading, Money, Notice } from "@/components/ui";
import { useApi } from "@/lib/api";
import { formatDate } from "@/lib/format";
import type { AlertItem, GuideSummary, PortfolioSummary, SystemStatus, Today } from "@/lib/types";

function Home() {
  const today = useApi<Today>("/today");
  const portfolio = useApi<PortfolioSummary>("/portfolio/summary");
  const status = useApi<SystemStatus>("/system/status");
  const alerts = useApi<{ unread: number; alerts: AlertItem[] }>("/alerts");
  const guides = useApi<GuideSummary[]>("/guides");
  const openGuides = (guides.data ?? []).filter((g) => g.status === "en_curso");
  const recent = (alerts.data?.alerts ?? []).filter((a) => !a.read).slice(0, 3);

  if (today.loading && !today.data) return <Loading text="Preparando tu día…" />;
  if (today.error) return <ErrorBox error={today.error} onRetry={today.reload} />;
  const t = today.data!;
  const s = t.summary;

  return (
    <div className="space-y-4">
      <h1 className="sr-only">¿Qué hago hoy?</h1>
      <section className="rounded-2xl bg-teal-800 p-5 text-white shadow-sm sm:p-6">
        <p className="text-sm uppercase tracking-wide text-teal-100">¿Qué hago hoy?</p>
        <h2 className="mt-1 text-xl font-semibold sm:text-2xl">{t.primary_action.title}</h2>
        <p className="mt-2 text-teal-50">{t.primary_action.text}</p>
        {t.primary_action.link !== "/" && (
          <Link
            href={t.primary_action.link}
            className="mt-4 inline-flex min-h-11 items-center rounded-xl bg-white px-4 py-2 text-sm font-medium text-teal-900"
          >
            Ir ahora
          </Link>
        )}
      </section>

      <div className="grid gap-4 sm:grid-cols-2">
        <Card title="Tu semáforo">
          {s.traffic_light ? (
            <div className="space-y-2">
              <LightBadge light={s.traffic_light} />
              <p className="text-sm text-slate-600">Último diagnóstico: {formatDate(s.diagnostic_date)}</p>
              <Link href="/diagnostico?paso=resultado" className="text-sm text-teal-800 underline">
                Ver detalle
              </Link>
            </div>
          ) : (
            <p className="text-sm text-slate-600">Aún no tienes diagnóstico.</p>
          )}
        </Card>
        <Card title={<Term k="capital_invertible">Capital realmente invertible</Term>}>
          {s.investable_capital !== null ? (
            <p className="text-3xl font-semibold text-slate-900">
              <Money value={s.investable_capital} />
            </p>
          ) : (
            <p className="text-sm text-slate-600">Lo calculamos con tu diagnóstico.</p>
          )}
        </Card>
      </div>

      {openGuides.length > 0 && (
        <Card title="Guías en curso">
          <ul className="space-y-2 text-sm">
            {openGuides.slice(0, 3).map((g) => (
              <li key={g.id}>
                <Link href={`/guia?id=${g.id}`} className="text-teal-800 underline">{g.title}</Link>{" "}
                <span className="text-slate-600">· paso {g.current_step} de 10</span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {recent.length > 0 && (
        <Card title="Alertas recientes">
          <ul className="space-y-2 text-sm text-slate-700">
            {recent.map((a) => <li key={a.id}><span className="font-medium">{a.title}</span> <span className="text-slate-500">· {formatDate(a.created_at)}</span></li>)}
          </ul>
          <Link href="/alertas" className="mt-2 inline-block text-sm text-teal-800 underline">Ver todas</Link>
        </Card>
      )}

      <Card title="Tu portafolio registrado">
        {portfolio.data ? (
          portfolio.data.count + portfolio.data.usd_count === 0 ? (
            <p className="text-sm text-slate-600">
              No has registrado inversiones. Cuando inviertas fuera de la app, <Link href="/portafolio" className="text-teal-800 underline">regístralas aquí</Link> para hacerles seguimiento.
            </p>
          ) : (
            <div className="space-y-1 text-sm text-slate-700">
              <p>
                Total en pesos: <Money value={portfolio.data.total} className="font-semibold" /> en {portfolio.data.count} posición(es)
              </p>
              {portfolio.data.maturities[0] && (
                <p>
                  Próximo vencimiento: {portfolio.data.maturities[0].name} ({formatDate(portfolio.data.maturities[0].maturity_date)})
                </p>
              )}
            </div>
          )
        ) : (
          <Loading />
        )}
      </Card>

      <Card title="Estado de las fuentes">
        {status.data ? (
          <div className="space-y-2 text-sm text-slate-700">
            <p>Base de datos: {status.data.database === "ok" ? "funcionando" : "con problemas"}</p>
            <ul className="space-y-1">
              {status.data.external_sources.filter((x) => x.key !== "banrep").map((x) => (
                <li key={x.key} className="flex items-center justify-between gap-2">
                  <span>{x.label}</span>
                  <SourceBadge source={x} />
                </li>
              ))}
            </ul>
            {!status.data.worker.ok && status.data.worker.last_run_at && (
              <Notice tone="amber">
                Las tareas automáticas llevan más de 2 horas sin correr: los datos pueden estar atrasados.{" "}
                <Link href="/configuracion#sistema" className="underline">Ver qué pasa</Link>
              </Notice>
            )}
            {status.data.parameters_pending.length > 0 && (
              <Notice tone="amber">
                Hay {status.data.parameters_pending.length} parámetro(s) sin verificar o sin valor (tasas, tarifas).{" "}
                <Link href="/configuracion#parametros" className="underline">
                  Revisarlos
                </Link>
              </Notice>
            )}
          </div>
        ) : (
          <Loading />
        )}
      </Card>
    </div>
  );
}

export default function Page() {
  return (
    <AppShell>
      <Home />
    </AppShell>
  );
}
