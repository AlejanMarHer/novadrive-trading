# Proveedores y datos externos: qué está verificado y qué no

Regla: ningún límite, precio ni tasa se usa en el código sin fuente y fecha. Lo que no está verificado se marca así y se vuelve a revisar al programar su adaptador (cada fase).

Última revisión: **2026-12-15**.

## Verificado

| Proveedor / dato | Qué se verificó | Fuente | Uso |
|---|---|---|---|
| **Fogafín** | Cobertura del seguro de depósitos: **$50.000.000 por persona y por entidad inscrita** | [fogafin.gov.co](https://www.fogafin.gov.co/) y prensa económica de noviembre de 2026 | Parámetro `fogafin_coverage_cop` (estado `verificado`). El portafolio avisa si los depósitos en una entidad superan la cobertura |
| **Supabase Auth** | JWT firmados con claves asimétricas publicadas en `/auth/v1/.well-known/jwks.json`; reclamo `aal` (`aal1`/`aal2`) indica si se usó MFA; audiencia `authenticated` | [JWTs](https://supabase.com/docs/guides/auth/jwts), [Signing keys](https://supabase.com/docs/guides/auth/signing-keys), [JWT fields](https://supabase.com/docs/guides/auth/jwt-fields) | `backend/app/core/security.py` |
| **Supabase, plan gratuito** | Proyecto pausado tras **una semana de poca actividad** en la base; 500 MB por proyecto; 2 proyectos activos | [Project pausing](https://supabase.com/docs/guides/platform/free-project-pausing), [Pricing](https://supabase.com/pricing) | Ver docs/costos.md. Desde la Fase 2 el worker mantiene actividad diaria |
| **Render, plan gratuito** | Servicio web gratuito se duerme tras **15 min sin tráfico** y tarda **~1 min** en despertar; 750 horas gratis al mes por espacio de trabajo; **los background workers no tienen plan gratuito** | [Deploy for Free](https://render.com/docs/free) | El frontend muestra «El servidor está despertando…» y reintenta. Costo del worker en docs/costos.md |
| **Vercel Hobby** | Solo **uso personal y no comercial** | [Hobby plan](https://vercel.com/docs/plans/hobby), [Fair use](https://vercel.com/docs/limits/fair-use-guidelines) | App personal de un solo usuario: encaja. Si se volviera un servicio para otros, pasar a Pro |
| **Twelve Data (Fase 3)** | Plan Basic gratuito: **8 créditos/min, 800/día** (reinicio a medianoche UTC); WebSocket solo de prueba; uso no comercial | [Pricing](https://twelvedata.com/pricing), centro de soporte de Twelve Data | El adaptador de la Fase 3 llevará un presupuesto de créditos y caché |

## Pendiente de verificar (marcado así en la app)

| Dato | Estado | Por qué | Qué hacer |
|---|---|---|---|
| **Retención en la fuente de CDT/CDAT** (`withholding_rate_cdt` = 4 %) | `pendiente_verificar` | El [Decreto 572 de 2025](https://normograma.dian.gov.co/dian/compilacion/docs/decreto_0572_2025.htm), art. 1, fijó 4 %; la DIAN comunicó la suspensión provisional de los arts. 2 a 8 de ese decreto. La tarifa vigente puede depender de la fecha y del tipo de rendimiento | Confirmar con un contador o con la entidad antes de usar el rendimiento neto para decidir |
| **GMF (4 × 1.000)** (`gmf_rate`) | `pendiente_verificar` | Tarifa del Estatuto Tributario, art. 872; hay exenciones (por ejemplo, una cuenta marcada) que dependen de cada persona | Confirmar si tu cuenta está marcada como exenta |
| **Tasa de referencia de CDT** (`cdt_reference_rate_ea`) | `sin_valor` | Cambia cada semana | Fase 1: regístrala en Ajustes con su fuente y fecha. Fase 2: se descarga del BanRep/SFC |
| **Inflación 12 meses** (`inflation_12m`) | `sin_valor` | Cambia cada mes | Fase 1: regístrala en Ajustes. Fase 2: BanRep/DANE |

## Por verificar al programar su adaptador

No se usan todavía. Antes de escribir cada adaptador se revisarán términos, límites, formato y disponibilidad desde Frankfurt, y se agregarán aquí con fecha.

| Proveedor | Fase | Para qué |
|---|---|---|
| Banco de la República (series de tasas e IPC) | 2 | Tasa de referencia de CDT, DTF/IBR, inflación |
| Superintendencia Financiera (datos abiertos) | 2 | Tasas de captación por entidad, entidades vigiladas |
| Telegram Bot API | 2 | Recordatorios de vencimiento y resúmenes |
| SEC EDGAR | 3 | Documentos de los ETF y sus emisores (exige un User-Agent con contacto) |
| Google Gemini (nivel pago) | 3 | Explicaciones en español sencillo, siempre citando el dato y su fuente. En el nivel gratuito los datos pueden usarse para mejorar productos; por eso se exige el nivel pago |
| Binance (datos públicos, solo lectura) | 4 | Laboratorio especulativo. Verificar acceso desde Frankfurt y que la clave no tenga permisos de operar ni retirar |
