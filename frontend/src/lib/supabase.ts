"use client";
// Supabase se usa SOLO para autenticación (contraseña + MFA). Los datos nunca se leen desde aquí:
// todas las consultas pasan por el backend, que valida el token y la allowlist.
import { createClient, type SupabaseClient } from "@supabase/supabase-js";

let client: SupabaseClient | null = null;

export function supabaseConfigured(): boolean {
  return Boolean(process.env.NEXT_PUBLIC_SUPABASE_URL && process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY);
}

/** ¿Supabase deja crear cuentas nuevas? `null` si no se pudo comprobar. */
export async function signupsOpen(): Promise<boolean | null> {
  try {
    const res = await fetch(`${process.env.NEXT_PUBLIC_SUPABASE_URL}/auth/v1/settings`, { headers: { apikey: process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY || "" } });
    const body = (await res.json()) as { disable_signup?: boolean };
    return typeof body.disable_signup === "boolean" ? !body.disable_signup : null;
  } catch {
    return null;
  }
}

export function getSupabase(): SupabaseClient {
  if (!client) {
    client = createClient(
      process.env.NEXT_PUBLIC_SUPABASE_URL || "https://sin-configurar.supabase.co",
      process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY || "sin-configurar",
      { auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: false } },
    );
  }
  return client;
}
