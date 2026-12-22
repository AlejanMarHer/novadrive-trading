"use client";
import { Button } from "@/components/ui";

export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <main className="mx-auto max-w-md space-y-3 p-6">
      <h1 className="text-xl font-semibold">Algo falló al mostrar esta página</h1>
      <p className="text-slate-600">Tus datos guardados no se perdieron. Intenta de nuevo; si sigue igual, vuelve al inicio.</p>
      <div className="flex flex-wrap items-center gap-3">
        <Button onClick={reset}>Intentar de nuevo</Button>
        {/* Carga completa a propósito: si la app quedó en mal estado, empieza de cero. */}
        <a href="/" className="inline-flex min-h-11 items-center text-teal-800 underline">Ir al inicio</a>
      </div>
    </main>
  );
}
