"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Button, ErrorBox, Field, Loading, TextInput } from "@/components/ui";
import { signOut, useAuth } from "@/lib/auth";
import { getSupabase } from "@/lib/supabase";

type Mode = { kind: "loading" } | { kind: "verify"; factorId: string } | { kind: "enroll"; factorId: string; qr: string; secret: string };

export default function MfaPage() {
  const router = useRouter();
  const { state, refresh } = useAuth();
  const [mode, setMode] = useState<Mode>({ kind: "loading" });
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ message: string } | null>(null);

  useEffect(() => {
    if (state === "signed_out") router.replace("/login");
    if (state === "ready") router.replace("/");
  }, [state, router]);

  useEffect(() => {
    if (state !== "needs_mfa") return;
    (async () => {
      const sb = getSupabase();
      const { data, error } = await sb.auth.mfa.listFactors();
      if (error) return setError({ message: "No pudimos consultar tu verificación en dos pasos." });
      const verified = data.totp.find((f) => f.status === "verified");
      if (verified) return setMode({ kind: "verify", factorId: verified.id });
      // Limpia intentos de inscripción sin terminar antes de crear uno nuevo.
      for (const f of data.all.filter((f) => f.status === "unverified")) await sb.auth.mfa.unenroll({ factorId: f.id });
      const enrolled = await sb.auth.mfa.enroll({ factorType: "totp", friendlyName: "App autenticadora" });
      if (enrolled.error) return setError({ message: "No pudimos iniciar la configuración de la verificación en dos pasos." });
      setMode({ kind: "enroll", factorId: enrolled.data.id, qr: enrolled.data.totp.qr_code, secret: enrolled.data.totp.secret });
    })();
  }, [state]);

  async function verify(e: React.FormEvent) {
    e.preventDefault();
    if (mode.kind === "loading") return;
    setBusy(true);
    setError(null);
    const { error } = await getSupabase().auth.mfa.challengeAndVerify({ factorId: mode.factorId, code: code.trim() });
    setBusy(false);
    if (error) return setError({ message: "El código no es válido o ya venció. Intenta con el código actual." });
    await refresh();
    router.replace("/");
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-5 p-6">
      <h1 className="text-xl font-semibold text-teal-900">Verificación en dos pasos</h1>
      {mode.kind === "loading" && !error && <Loading />}
      {mode.kind === "enroll" && (
        <div className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 text-sm text-slate-700">
          <p>
            Para proteger tu información, esta app exige un código de una app autenticadora (por ejemplo, Google Authenticator,
            Microsoft Authenticator o 1Password).
          </p>
          <ol className="list-decimal space-y-1 pl-5">
            <li>Abre tu app autenticadora y escanea este código QR.</li>
            <li>Escribe el código de 6 dígitos que aparece.</li>
          </ol>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={mode.qr} alt="Código QR para la app autenticadora" className="mx-auto h-48 w-48" />
          <p className="break-all text-xs text-slate-500">¿No puedes escanear? Escribe esta clave: {mode.secret}</p>
        </div>
      )}
      {mode.kind !== "loading" && (
        <form onSubmit={verify} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5">
          <Field label="Código de 6 dígitos">
            <TextInput
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="[0-9]{6}"
              maxLength={6}
              required
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
            />
          </Field>
          <ErrorBox error={error} />
          <Button type="submit" disabled={busy || code.length !== 6} className="w-full">
            {busy ? "Verificando…" : "Verificar"}
          </Button>
        </form>
      )}
      {mode.kind === "loading" && <ErrorBox error={error} />}
      <button onClick={signOut} className="text-sm text-slate-500 underline">
        Salir
      </button>
    </main>
  );
}
