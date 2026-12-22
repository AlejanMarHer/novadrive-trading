# Costos

Verificado el 2026-12-22 (ver enlaces en docs/proveedores.md). Los precios de los planes pagos cambian; confírmalos en la página de cada proveedor antes de contratar.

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
| Alpha Vantage, clave gratuita | Gratis (25 consultas al día; la app usa máximo 22) |
| SEC EDGAR | Gratis |
| Gemini `gemini-3.5-flash-lite` (**opcional**) | Por uso: USD 0,30 por millón de tokens de entrada y USD 2,50 de salida. Una explicación gasta menos de un centavo de dólar |

La IA viene **apagada**. Solo funciona si pones tu clave y aceptas en Ajustes. La app calcula el gasto **antes** de cada consulta y deja de usar la IA al llegar al tope mensual (USD 5, lo cambias en Ajustes → Parámetros). Aun así, pon también un límite de gasto en tu proyecto de Google: es la única barrera que no depende de esta app. Sin IA, la app usa explicaciones fijas.

## Fase 4

| Servicio | Costo |
|---|---|
| Binance, datos públicos | Gratis, sin cuenta ni clave |
| CoinGecko | Gratis. Sin clave funciona con un límite bajo y compartido; la clave Demo gratuita (`COINGECKO_API_KEY`, opcional) da 100 consultas por minuto y 10.000 al mes. La app hace unas 12 al día |

El laboratorio ocupa unos 11 MB de los 500 MB gratuitos de Supabase.

## Fase 5

USD 0. El vigilante de GitHub usa unos pocos minutos al mes: es gratis en un repositorio público, y en uno privado cabe en el cupo gratuito de tu cuenta.

## Resumen

La app completa funciona con **USD 0 al mes**. Lo único que puede costar es la IA, que viene apagada y tiene tope, y los planes pagos que tú decidas contratar.
