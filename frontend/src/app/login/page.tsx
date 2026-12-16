"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Disclaimer } from "@/components/AppShell";
import { Button, ErrorBox, Field, TextInput } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { getSupabase, supabaseConfigured } from "@/lib/supabase";

export default function LoginPage() {
  const router = useRouter();
  const { state, refresh } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ message: string } | null>(null);

  useEffect(() => {
    if (state === "ready") router.replace("/");
    if (state === "needs_mfa") router.replace("/mfa");
  }, [state, router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const { error } = await getSupabase().auth.signInWithPassword({ email: email.trim(), password });
    setBusy(false);
    if (error) {
      // Mensaje genérico: no revelamos si el correo existe.
      setError({ message: "No pudimos iniciar sesión. Revisa tu correo y contraseña." });
      return;
    }
    await refresh();
    router.replace("/mfa");
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-6 p-6">
      <div>
        <h1 className="text-2xl font-semibold text-teal-900">Investment Intelligence</h1>
        <p className="mt-1 text-slate-600">Tu asistente personal para decidir con calma. Acceso privado.</p>
      </div>
      {!supabaseConfigured() && (
        <ErrorBox error={{ message: "La autenticación no está configurada (faltan las variables de Supabase)." }} />
      )}
      <form onSubmit={submit} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <Field label="Correo">
          <TextInput type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label="Contraseña">
          <TextInput type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <ErrorBox error={error} />
        <Button type="submit" disabled={busy} className="w-full">
          {busy ? "Entrando…" : "Entrar"}
        </Button>
        <p className="text-xs text-slate-500">
          No hay registro público. Después de la contraseña te pediremos el código de tu app autenticadora.
        </p>
      </form>
      <Disclaimer />
    </main>
  );
}
