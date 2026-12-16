# ADR 0003 — API y worker en Render, región Frankfurt

Fecha: 2026-12-15 · Estado: aceptada

## Contexto
La Fase 4 consultará datos públicos de Binance. Binance bloquea conexiones desde algunas jurisdicciones (entre ellas, Estados Unidos). Render ofrece regiones en EE. UU., Europa y Asia.

## Decisión
API y worker en Frankfurt. La base de datos de Supabase se crea también en Europa (Frankfurt) para reducir la latencia entre la API y la base.

## Consecuencias
- Unos 150–250 ms más de latencia desde Colombia que una región en EE. UU. Para una app de consulta personal es aceptable.
- Antes de la Fase 4 se debe volver a verificar que Binance responde desde esa región (ver docs/proveedores.md).
