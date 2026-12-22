"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ApiError, post, useApi } from "@/lib/api";
import { formatDate } from "@/lib/format";
import type { Goal, Guide } from "@/lib/types";
import { Button, ErrorBox, Field, MoneyInput, Select } from "./ui";

/** Empieza la guía de 10 pasos para una oferta de CDT o un fondo. */
export function StartGuide({ offerId, fundId, amount: initial, onCancel }: { offerId?: string; fundId?: number; amount: number | null; onCancel: () => void }) {
  const router = useRouter();
  const goals = useApi<Goal[]>("/goals");
  const [amount, setAmount] = useState<number | null>(initial);
  const [goal, setGoal] = useState("");
  const [days, setDays] = useState(180);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const g = await post<Guide>("/guides", {
        product_type: offerId ? "cdt" : "fondo_liquidez",
        amount,
        offer_id: offerId ?? null,
        fund_id: fundId ?? null,
        goal_id: goal || null,
        horizon_days: days,
      });
      router.push(`/guia?id=${g.id}`);
    } catch (e) {
      setError(e as ApiError);
      setBusy(false);
    }
  }

  return (
    <div className="mt-3 grid gap-3 rounded-xl bg-slate-50 p-3 sm:grid-cols-2">
      <Field label="¿Cuánto piensas invertir?">
        <MoneyInput value={amount} onChange={setAmount} />
      </Field>
      <Field label="¿Para qué objetivo? (opcional)" hint="Así revisamos que el dinero vuelva a tiempo.">
        <Select value={goal} onChange={(e) => setGoal(e.target.value)}>
          <option value="">Sin objetivo</option>
          {(goals.data ?? []).map((g) => (
            <option key={g.id} value={g.id}>
              {g.name} ({formatDate(g.target_date)})
            </option>
          ))}
        </Select>
      </Field>
      {fundId !== undefined && (
        <Field label="¿Cuánto tiempo piensas dejarlo?">
          <Select value={days} onChange={(e) => setDays(Number(e.target.value))}>
            <option value={30}>1 mes</option>
            <option value={90}>3 meses</option>
            <option value={180}>6 meses</option>
            <option value={365}>1 año</option>
          </Select>
        </Field>
      )}
      <div className="flex flex-wrap gap-2 sm:col-span-2">
        <Button onClick={start} disabled={busy || !amount}>
          {busy ? "Preparando…" : "Empezar la guía"}
        </Button>
        <Button variant="secondary" onClick={onCancel}>
          Cancelar
        </Button>
      </div>
      <div className="sm:col-span-2">
        <ErrorBox error={error} />
      </div>
    </div>
  );
}
