# Proveedores y datos externos: qué está verificado y qué no

Regla: ningún límite, precio ni tasa se usa en el código sin fuente y fecha. Lo que no está verificado se marca así y se vuelve a revisar al programar su adaptador (cada fase).

Última revisión: **2026-12-22**.

## Verificado

| Proveedor / dato | Qué se verificó | Fuente | Uso |
|---|---|---|---|
| **Fogafín** | Cobertura del seguro de depósitos: **$50.000.000 por persona y por entidad inscrita** | [fogafin.gov.co](https://www.fogafin.gov.co/) y prensa económica de noviembre de 2026 | Parámetro `fogafin_coverage_cop` (estado `verificado`). El portafolio avisa si los depósitos en una entidad superan la cobertura |
| **Supabase Auth** | JWT firmados con claves asimétricas publicadas en `/auth/v1/.well-known/jwks.json`; reclamo `aal` (`aal1`/`aal2`) indica si se usó MFA; audiencia `authenticated` | [JWTs](https://supabase.com/docs/guides/auth/jwts), [Signing keys](https://supabase.com/docs/guides/auth/signing-keys), [JWT fields](https://supabase.com/docs/guides/auth/jwt-fields) | `backend/app/core/security.py` |
| **Supabase, plan gratuito** | Proyecto pausado tras **una semana de poca actividad** en la base; 500 MB por proyecto; 2 proyectos activos | [Project pausing](https://supabase.com/docs/guides/platform/free-project-pausing), [Pricing](https://supabase.com/pricing) | Ver docs/costos.md. Desde la Fase 2 el worker mantiene actividad diaria |
| **Render, plan gratuito** (ya no se usa) | Servicio web gratuito se duerme tras **15 min sin tráfico** y tarda **~1 min** en despertar; 750 horas gratis al mes por espacio de trabajo; **los background workers no tienen plan gratuito** | [Deploy for Free](https://render.com/docs/free) | El frontend muestra «El servidor está despertando…» y reintenta. Costo del worker en docs/costos.md |
| **Vercel Hobby** | Solo **uso personal y no comercial** | [Hobby plan](https://vercel.com/docs/plans/hobby), [Fair use](https://vercel.com/docs/limits/fair-use-guidelines) | App personal de un solo usuario: encaja. Si se volviera un servicio para otros, pasar a Pro |
| **Superintendencia Financiera – tasas de captación** (`axk9-g2nh`) | Montos y tasas EA de CDT por plazo y entidad. Son **promedios de lo ya captado, no ofertas**. API Socrata sin clave | [datos.gov.co](https://www.datos.gov.co/d/axk9-g2nh) | Promedio ponderado de 7 días por plazo; tasa de referencia a 360 días |
| **Superintendencia Financiera – entidades vigiladas** (`sr9n-792w`) | Listado de entidades y su tipo | [datos.gov.co](https://www.datos.gov.co/d/sr9n-792w) | Verificar si una entidad está vigilada |
| **Fogafín – entidades inscritas** (`j54b-d3i3`) | Listado y fecha de inscripción | [datos.gov.co](https://www.datos.gov.co/d/j54b-d3i3) | Verificar el seguro de depósitos |
| **Superintendencia Financiera – fondos (FIC)** (`qhpu-8ixx`) | Rentabilidad, valor e inversionistas por fondo y participación | [datos.gov.co](https://www.datos.gov.co/d/qhpu-8ixx) | Lista de fondos de liquidez y su historia |
| **TRM** (`32sa-8pi3`) | Tasa representativa diaria | [datos.gov.co](https://www.datos.gov.co/d/32sa-8pi3) | Convertir a pesos lo que tengas en dólares |
| **Telegram Bot API** | `sendMessage`, `getUpdates`; un bot solo puede escribir a quien le escribió primero | [core.telegram.org/bots/api](https://core.telegram.org/bots/api) | Avisos a un solo chat autorizado, sin montos |
| **Vercel Schedules y Blob** | Tareas programadas con `Authorization: Bearer CRON_SECRET`; almacén privado | [Documentación de Vercel](https://vercel.com/docs) | Tareas cada 30 min y copias cifradas |
| **Twelve Data (Fase 3)** | Plan Basic gratuito: **8 créditos/min, 800/día** (reinicio a medianoche UTC); WebSocket solo de prueba; uso no comercial | [Pricing](https://twelvedata.com/pricing), centro de soporte de Twelve Data | El adaptador de la Fase 3 llevará un presupuesto de créditos y caché |

## Pendiente de verificar (marcado así en la app)

| Dato | Estado | Por qué | Qué hacer |
|---|---|---|---|
| **Retención en la fuente de CDT/CDAT** (`withholding_rate_cdt` = 4 %) | `pendiente_verificar` | El [Decreto 572 de 2025](https://normograma.dian.gov.co/dian/compilacion/docs/decreto_0572_2025.htm), art. 1, fijó 4 %; la DIAN comunicó la suspensión provisional de los arts. 2 a 8 de ese decreto. La tarifa vigente puede depender de la fecha y del tipo de rendimiento | Confirmar con un contador o con la entidad antes de usar el rendimiento neto para decidir |
| **GMF (4 × 1.000)** (`gmf_rate`) | `pendiente_verificar` | Tarifa del Estatuto Tributario, art. 872; hay exenciones (por ejemplo, una cuenta marcada) que dependen de cada persona | Confirmar si tu cuenta está marcada como exenta |
| **Tasa de referencia de CDT** (`cdt_reference_rate_ea`) | `sin_valor` | Cambia cada semana | Se actualiza sola con el promedio oficial a 360 días (estado `automatico`), salvo que tú registres una |
| **Inflación 12 meses** (`inflation_12m`) | `pendiente_verificar` | Cambia cada mes. Dato inicial: 6,62 % a noviembre de 2026 (DANE) | Regístrala cada mes en Renta fija → Datos y CSV |
| **Retención en fondos** (`withholding_rate_fund` = 7 %) | `pendiente_verificar` | Depende del origen del rendimiento | Confirmar con la fiduciaria |

## Por verificar al programar su adaptador

No se usan todavía. Antes de escribir cada adaptador se revisarán términos, límites, formato y disponibilidad desde Frankfurt, y se agregarán aquí con fecha.

| Proveedor | Fase | Para qué |
|---|---|---|
| SEC EDGAR | 3 | Documentos de los ETF y sus emisores (exige un User-Agent con contacto) |
| Google Gemini (nivel pago) | 3 | Explicaciones en español sencillo, siempre citando el dato y su fuente. En el nivel gratuito los datos pueden usarse para mejorar productos; por eso se exige el nivel pago |
| Binance (datos públicos, solo lectura) | 4 | Laboratorio especulativo. Verificar acceso desde Frankfurt y que la clave no tenga permisos de operar ni retirar |

## Descartado por ahora

| Proveedor | Motivo |
|---|---|
| **Banco de la República** (servicio de series) | Su sitio bloquea las consultas automáticas. No se intenta evadir ese bloqueo: la tasa de política y la DTF se cargan a mano o por CSV |
| **DANE** (IPC) | Publica boletines en PDF y Excel, sin un servicio estable de consulta. La inflación se registra a mano o por CSV una vez al mes |
| **Páginas de los bancos** | No se extraen tasas de sitios web (sus términos no lo permiten). Las ofertas las registras tú |
