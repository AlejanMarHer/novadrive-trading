import { NextResponse, type NextRequest } from "next/server";
import { contentSecurityPolicy } from "@/lib/csp";

/** Cada página lleva un código de un solo uso: el navegador solo ejecuta los scripts que lo tengan. */
export function middleware(request: NextRequest) {
  const nonce = btoa(crypto.randomUUID());
  const csp = contentSecurityPolicy(nonce, {
    api: process.env.NEXT_PUBLIC_API_URL || "",
    supabase: process.env.NEXT_PUBLIC_SUPABASE_URL || "",
    dev: process.env.NODE_ENV === "development",
  });
  const headers = new Headers(request.headers);
  headers.set("Content-Security-Policy", csp); // de aquí toma Next.js el código para sus propios scripts
  const response = NextResponse.next({ request: { headers } });
  response.headers.set("Content-Security-Policy", csp);
  return response;
}

export const config = { matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"] };
