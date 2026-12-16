# ADR 0001 — Alembic es la única fuente del esquema, incluido el RLS

Fecha: 2026-12-15 · Estado: aceptada

## Contexto
Supabase permite crear tablas y políticas desde el panel. Si se mezclan cambios manuales con migraciones, el esquema real deja de coincidir con el código y una política de seguridad puede desaparecer sin que nadie lo note.

## Decisión
Todo el esquema (tablas, restricciones, índices, semillas, RLS, `REVOKE` a `anon`/`authenticated`, rol `app_backend` y sus permisos) vive en `backend/alembic/versions`. Lo único que se hace a mano es crear el rol de conexión `app_api` con su contraseña, porque una contraseña no debe estar en el repositorio.

## Consecuencias
- Las pruebas crean una base vacía, corren `alembic upgrade head` y comprueban RLS y permisos: si una migración olvida el RLS, las pruebas fallan.
- No se usa el editor de tablas de Supabase para cambiar el esquema.
