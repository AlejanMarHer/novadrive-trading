# ADR 0008 — La API se publica en Vercel (funciones Python, Estocolmo) en lugar de Render

Fecha: 2026-12-22 · Estado: aceptada · Reemplaza en parte a la ADR 0003

## Contexto
- El plan original ponía la API en Render (Frankfurt). Al desplegar, la cuenta disponible era la de Vercel, donde ya vive el frontend.
- El proyecto de Supabase reutilizado está en `eu-north-1` (Estocolmo). Crear uno nuevo en Frankfurt no era posible en el plan gratuito sin pausar otro proyecto (máximo dos activos).
- El plan gratuito de Render duerme la API tras 15 minutos y tarda cerca de un minuto en despertar.

## Decisión
- API en Vercel como función Python (`backend/api/index.py` + `backend/vercel.json`), región `arn1` (Estocolmo), junto a la base de datos.
- Conexión a la base por el pooler de Supabase en modo transacción (puerto 6543) con el rol `app_api`; en Vercel el motor de SQLAlchemy no guarda conexiones entre peticiones (`NullPool`).
- `render.yaml` se conserva como alternativa documentada; el worker de la Fase 2 se decidirá entonces (Render, cron de Vercel o similar).

## Consecuencias
- Sin esperas de un minuto al abrir la app; arranques en frío de pocos segundos.
- Estocolmo sigue en la UE: lo dicho en la ADR 0003 sobre Binance se vuelve a verificar antes de la Fase 4.
- El límite de peticiones en memoria (ADR 0007) es por instancia de función: sigue siendo una defensa secundaria.
