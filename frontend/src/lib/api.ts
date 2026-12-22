"use client";
// Cliente del backend. El frontend NUNCA llama a proveedores financieros: solo a esta API.
import { useCallback, useEffect, useRef, useState } from "react";
import { getSupabase } from "./supabase";

const BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "") + "/api/v1";

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details?: unknown) {
    super(message);
  }
}

type Listener = (waking: boolean) => void;
const wakeListeners = new Set<Listener>();
export function onWaking(l: Listener) {
  wakeListeners.add(l);
  return () => wakeListeners.delete(l);
}
function setWaking(v: boolean) {
  wakeListeners.forEach((l) => l(v));
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function messageFrom(body: unknown, status: number): { code: string; message: string } {
  const detail = (body as { detail?: unknown })?.detail;
  if (detail && typeof detail === "object" && !Array.isArray(detail)) {
    const d = detail as { code?: string; message?: string };
    return { code: d.code || String(status), message: d.message || "Error" };
  }
  if (Array.isArray(detail)) {
    // Errores de validación de Pydantic
    const first = detail[0] as { loc?: string[]; msg?: string };
    return { code: "validation", message: `Revisa el campo «${first?.loc?.slice(-1)[0] ?? "?"}»: ${first?.msg ?? "valor inválido"}` };
  }
  return { code: String(status), message: "No se pudo completar la acción" };
}

/**
 * Llama al backend con el token de la sesión. Si el servidor gratuito está dormido, reintenta
 * con espera creciente (hasta ~90 s) y avisa a la interfaz para mostrar "despertando".
 */
async function sessionToken(): Promise<string> {
  const { data } = await getSupabase().auth.getSession();
  const token = data.session?.access_token;
  if (!token) throw new ApiError(401, "missing_token", "Debes iniciar sesión");
  return token;
}

export async function api<T = unknown>(path: string, init: RequestInit = {}): Promise<T> {
  const token = await sessionToken();

  // Solo se repiten las consultas: repetir un registro podría guardarlo dos veces.
  const delays = !init.method || init.method === "GET" ? [0, 2000, 4000, 8000, 15000, 25000, 35000] : [0];
  let lastErr: unknown;
  for (let i = 0; i < delays.length; i++) {
    if (delays[i]) await sleep(delays[i]);
    try {
      const res = await fetch(BASE + path, {
        ...init,
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}`, ...(init.headers || {}) },
      });
      const body = res.status === 204 ? undefined : await res.json().catch(() => null);
      // Un 503 con código propio es una respuesta de la app (por ejemplo, una fuente caída), no un servidor dormido.
      const own = Boolean((body as { detail?: { code?: string } } | null)?.detail?.code);
      if (!own && (res.status === 502 || res.status === 503 || res.status === 504)) {
        setWaking(true);
        lastErr = new ApiError(res.status, "waking", "El servidor no respondió. Revisa si el cambio quedó guardado antes de repetirlo.");
        continue;
      }
      setWaking(false);
      if (!res.ok) {
        const { code, message } = messageFrom(body, res.status);
        if (code === "mfa_required" && typeof window !== "undefined") window.location.href = "/mfa";
        throw new ApiError(res.status, code, message, body);
      }
      return body as T;
    } catch (e) {
      if (e instanceof ApiError) throw e;
      // Error de red: típico de una instancia gratuita que se está iniciando.
      setWaking(true);
      lastErr = e;
    }
  }
  setWaking(false);
  throw lastErr instanceof ApiError ? lastErr : new ApiError(0, "unreachable", "No se pudo contactar al servidor. Intenta de nuevo en un momento.");
}

export const post = <T,>(path: string, body: unknown) => api<T>(path, { method: "POST", body: JSON.stringify(body) });
export const put = <T,>(path: string, body: unknown) => api<T>(path, { method: "PUT", body: JSON.stringify(body) });
export const del = (path: string) => api<void>(path, { method: "DELETE" });

/** Descarga un archivo del backend con la sesión actual. */
export async function download(path: string, filename: string): Promise<void> {
  const res = await fetch(BASE + path, { headers: { Authorization: `Bearer ${await sessionToken()}` } });
  if (!res.ok) {
    const { code, message } = messageFrom(await res.json().catch(() => null), res.status);
    throw new ApiError(res.status, code, message);
  }
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState<boolean>(Boolean(path));
  const seq = useRef(0);

  const reload = useCallback(async () => {
    if (!path) return;
    const id = ++seq.current;
    setLoading(true);
    try {
      const d = await api<T>(path);
      if (id === seq.current) {
        setData(d);
        setError(null);
      }
    } catch (e) {
      if (id === seq.current) setError(e as ApiError);
    } finally {
      if (id === seq.current) setLoading(false);
    }
  }, [path]);

  useEffect(() => {
    reload();
  }, [reload]);

  return { data, error, loading, reload, setData };
}
