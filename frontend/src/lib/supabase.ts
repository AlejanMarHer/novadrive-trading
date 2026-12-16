"use client";
// Supabase se usa SOLO para autenticación (contraseña + MFA). Los datos nunca se leen desde aquí:
// todas las consultas pasan por el backend, que valida el token y la allowlist.
import { createClient, type SupabaseClient } from "@supabase/supabase-js";

let client: SupabaseClient | null = null;

export function supabaseConfigured(): boolean {
  return Boolean(process.env.NEXT_PUBLIC_SUPABASE_URL && process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY);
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
