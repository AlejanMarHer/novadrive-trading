# ADR 0004 — Supabase solo para autenticación y base de datos; el navegador no lee la base

Fecha: 2026-12-15 · Estado: aceptada

## Contexto
Supabase expone una API automática (PostgREST) que el navegador podría usar con la clave pública. Eso movería la lógica de seguridad a políticas RLS por usuario y permitiría consultas que la app no controla.

## Decisión
- El frontend usa `@supabase/supabase-js` solo para iniciar sesión y para el MFA.
- Todos los datos pasan por la API FastAPI, que valida el JWT (firma con JWKS, audiencia `authenticated`, emisor del proyecto, correo en la lista permitida, `aal2`).
- La API se conecta con `app_api`, miembro de `app_backend` (sin `BYPASSRLS`). La clave `service_role` no se usa en ningún lado.
- Las migraciones quitan todos los permisos a `anon` y `authenticated` y activan RLS: aunque alguien use la clave pública, la API automática de Supabase no devuelve nada. Se recomienda además desactivar la Data API del proyecto.

## Consecuencias
- Hay que mantener la API, pero la seguridad queda en un solo lugar y se prueba automáticamente.
