# ADR 0007 — Límite de peticiones en memoria y creación de perfil idempotente

Fecha: 2026-12-15 · Estado: aceptada

## Decisión
- Límite de 300 peticiones por minuto por IP en memoria (una sola instancia, un solo usuario). Es una defensa secundaria: la principal es el JWT con MFA y la lista de correos. La IP se toma de `X-Forwarded-For`, que un atacante puede falsear; endurecerlo con la cabecera de confianza de Render queda para la Fase 5.
- El perfil del usuario se crea con `INSERT … ON CONFLICT DO NOTHING` porque el frontend hace varias peticiones en paralelo al entrar por primera vez y, sin eso, una de ellas fallaba con un error de clave duplicada (hay una prueba de concurrencia).
