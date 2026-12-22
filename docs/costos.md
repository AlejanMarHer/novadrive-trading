# Costos

Verificado el 2026-12-15 (ver enlaces en docs/proveedores.md). Los precios de los planes pagos cambian; confírmalos en la página de cada proveedor antes de contratar.

## Fases 1 y 2: USD 0 al mes

| Servicio | Plan | Límite que importa |
|---|---|---|
| Vercel (frontend) | Hobby, gratis | Solo uso personal y no comercial |
| Vercel (API, funciones Python) | Hobby, gratis | Mismo plan del frontend; arranques en frío de pocos segundos |
| Supabase (Auth + Postgres) | Free | Se pausa tras una semana de poca actividad. Se reactiva desde el panel sin perder datos. 500 MB |
| Vercel Schedules (tareas cada 30 min) | Hobby, gratis | Mínimo permitido en Hobby: cada 15 min |
| Vercel Blob privado (copias cifradas) | Hobby, gratis | Una copia semanal de pocos KB; muy por debajo del cupo gratuito |
| Telegram Bot API | Gratis | — |
| datos.gov.co (Superintendencia Financiera, Fogafín, TRM) | Datos abiertos, gratis | Licencia CC BY-SA 4.0; se consulta como máximo una vez al día |
| GitHub (código y CI) | Gratis | — |

**Riesgo del plan gratuito:** si no usas la app por más de una semana, Supabase pausa el proyecto y debes reanudarlo en el panel. Las tareas automáticas consultan la base cada 30 minutos, lo que debería mantenerla activa. El plan gratuito de Supabase no incluye copias descargables; por eso la app guarda las suyas.

## Opcional

| Servicio | Por qué |
|---|---|
| Supabase Pro | Evita la pausa por inactividad y agrega copias diarias propias de Supabase |

## Fase 3

| Servicio | Costo |
|---|---|
| Twelve Data Basic | Gratis (8 créditos/min, 800/día) |
| SEC EDGAR | Gratis |
| Gemini (nivel pago) | Por uso (tokens). Se pondrá un tope mensual en la configuración antes de activarlo |

Antes de activar cualquier servicio pago se te pedirá confirmación y se anotará aquí el precio verificado con su fecha.
