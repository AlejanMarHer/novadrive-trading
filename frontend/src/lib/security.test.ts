import assert from "node:assert/strict";
import { test } from "node:test";
import { contentSecurityPolicy } from "./csp.ts";
import { DEFAULT_IDLE, idleMinutes, isIdle } from "./idle.ts";

test("la política solo deja ejecutar scripts con el código de la página", () => {
  const csp = contentSecurityPolicy("abc", { api: "https://api.ejemplo.com", supabase: "https://x.supabase.co" });
  const script = csp.split("; ").find((d) => d.startsWith("script-src"))!;
  assert.match(script, /'nonce-abc'/);
  assert.doesNotMatch(script, /unsafe/);
  assert.match(csp, /connect-src 'self' https:\/\/api\.ejemplo\.com https:\/\/x\.supabase\.co/);
  assert.match(csp, /frame-ancestors 'none'/);
});

test("la sesión se cierra solo cuando pasa el tiempo elegido", () => {
  const now = 1_000_000_000;
  assert.equal(isIdle(String(now - 29 * 60_000), 30, now), false);
  assert.equal(isIdle(String(now - 31 * 60_000), 30, now), true);
  assert.equal(isIdle(null, 30, now), false); // recién entró: aún no hay actividad anotada
  assert.equal(isIdle("dañado", 30, now), false);
});

test("una preferencia desconocida usa el valor inicial", () => {
  for (const raw of [null, "", "0", "99999999", "x"]) assert.equal(idleMinutes(raw), DEFAULT_IDLE);
  assert.equal(idleMinutes("30"), 30);
});
