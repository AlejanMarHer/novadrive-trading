/** Política de contenido: el navegador solo puede hablar con el backend propio y con Supabase Auth. */
export function contentSecurityPolicy(nonce: string, o: { api: string; supabase: string; dev?: boolean }): string {
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${o.dev ? " 'unsafe-eval'" : ""}`,
    "style-src 'self' 'unsafe-inline'", // anchos de barras y gráficas; no permite ejecutar código
    "img-src 'self' data: blob:",
    "font-src 'self'",
    `connect-src ${["'self'", o.api, o.supabase].filter(Boolean).join(" ")}`,
    "object-src 'none'",
    "frame-ancestors 'none'",
    "base-uri 'none'",
    "form-action 'self'",
  ].join("; ");
}
