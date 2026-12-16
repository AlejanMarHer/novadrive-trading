# Costos

Verificado el 2026-12-15 (ver enlaces en docs/proveedores.md). Los precios de los planes pagos cambian; confírmalos en la página de cada proveedor antes de contratar.

## Fase 1: USD 0 al mes

| Servicio | Plan | Límite que importa |
|---|---|---|
| Vercel (frontend) | Hobby, gratis | Solo uso personal y no comercial |
| Render (API) | Free | Se duerme tras 15 min sin uso; la primera petición tarda ~1 min. La app lo avisa |
| Supabase (Auth + Postgres) | Free | Se pausa tras una semana de poca actividad. Se reactiva desde el panel sin perder datos. 500 MB |
| GitHub (código y CI) | Gratis | — |

**Riesgo del plan gratuito:** si no usas la app por más de una semana, Supabase pausa el proyecto y debes reanudarlo en el panel. Además, el plan gratuito de Supabase no incluye copias de seguridad descargables; por eso las copias propias llegan en la Fase 2.

## Desde la Fase 2 (estimado, confirmar al contratar)

| Servicio | Por qué cambia |
|---|---|
| Render, background worker | Render no tiene plan gratuito para workers: requiere un plan pago (el más pequeño) |
| Render, API | Opcional: un plan pago evita que se duerma |
| Supabase Pro | Opcional: evita la pausa por inactividad y agrega copias diarias |
| Telegram | Gratis |
| BanRep / SFC | Datos públicos, gratis |

## Fase 3

| Servicio | Costo |
|---|---|
| Twelve Data Basic | Gratis (8 créditos/min, 800/día) |
| SEC EDGAR | Gratis |
| Gemini (nivel pago) | Por uso (tokens). Se pondrá un tope mensual en la configuración antes de activarlo |

Antes de activar cualquier servicio pago se te pedirá confirmación y se anotará aquí el precio verificado con su fecha.
