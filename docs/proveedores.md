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
| **Alpha Vantage** (precios de ETF y acciones) | Clave gratuita: **25 consultas al día**. Licencia para uso **personal y no comercial**, que incluye análisis y seguimiento privados. Usamos `TIME_SERIES_WEEKLY_ADJUSTED` (más de 20 años), `GLOBAL_QUOTE` (cierre del día) y `SPLITS`, todas gratuitas. La historia diaria completa es de pago y no se usa. Ojo: considera comercial el uso de quien trabaja para un banco, comisionista, aseguradora o asesor financiero | [Términos](https://www.alphavantage.co/terms_of_service/), [Documentación](https://www.alphavantage.co/documentation/), [Soporte](https://www.alphavantage.co/support/) | `providers/alphavantage.py`. Tope propio de 22 consultas al día (ADR 0010) |
| **SEC EDGAR** (cuentas de empresas) | Datos públicos y gratuitos, máximo 10 consultas por segundo. **Exige identificarse** con un contacto en el `User-Agent`; sin él responde 403 | [Acceso a datos](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) | `providers/edgar.py`, solo reportes anuales 10-K. Apagado hasta que registres `SEC_EDGAR_USER_AGENT` |
| **Binance – datos públicos** | `data-api.binance.vision/api/v3/klines`: velas públicas, sin cuenta ni clave, máximo 1.000 por consulta y 6.000 puntos de peso por minuto. Verificado con datos reales desde 2017 | [Datos públicos](https://github.com/binance/binance-spot-api-docs/blob/master/faqs/market_data_only.md) | `providers/binance.py`, solo lectura (ADR 0012) |
| **CoinGecko** | `/coins/markets`: precio, tamaño y puesto. Plan Demo: 100 consultas por minuto y 10.000 al mes. Exige mostrar «Data provided by CoinGecko» con enlace. Verificado sin clave el 2026-12-22: 0,16 % de diferencia con Binance | [Precios](https://www.coingecko.com/en/api/pricing), [Atribución](https://brand.coingecko.com/resources/attribution-guide), [Términos](https://www.coingecko.com/en/api_terms) | `providers/coingecko.py`, segunda fuente |
| **Criptoactivos en Colombia** | La Superintendencia Financiera no vigila las plataformas ni autoriza a sus entidades vigiladas a custodiar, invertir o intermediar con criptoactivos. Se deben declarar, y desde 2026 las plataformas reportan a la DIAN (Resolución 000240 de 2025) | [Superintendencia Financiera](https://www.superfinanciera.gov.co/publicaciones/10115324/que-son-los-activos-digitales-o-criptoactivos-10115324), [Oficio DIAN 3546 de 2026](https://normograma.dian.gov.co/dian/compilacion/docs/oficio_dian_3546_2026.htm) | Textos del laboratorio y de la guía |
| **Google Gemini** (`gemini-3.5-flash-lite`) | USD 0,30 por millón de tokens de entrada y USD 2,50 de salida (los de razonamiento cuentan como salida). **En el nivel gratuito Google puede usar y revisar lo enviado; en un proyecto con facturación, no.** Mayores de 18 años | [Precios](https://aistudio.google.com/docs/pricing), [Términos](https://ai.google.dev/gemini-api/terms) | «Explícamelo simple», opcional y con tope mensual (ADR 0011) |
| **Costo anual de los ETF** | VT 0,06 %, VTI 0,03 %, VOO 0,03 %, VXUS 0,05 %, BND 0,03 % (Vanguard); IVV 0,03 %, EEM 0,72 % (iShares). QQQ queda «sin dato verificado» | Fichas de [Vanguard](https://investor.vanguard.com/) e [iShares](https://www.ishares.com/us), con la fecha de cada una en la app | Tabla `assets` |

## Pendiente de verificar (marcado así en la app)

| Dato | Estado | Por qué | Qué hacer |
|---|---|---|---|
| **Retención en la fuente de CDT/CDAT** (`withholding_rate_cdt` = 4 %) | `pendiente_verificar` | El [Decreto 572 de 2025](https://normograma.dian.gov.co/dian/compilacion/docs/decreto_0572_2025.htm), art. 1, fijó 4 %; la DIAN comunicó la suspensión provisional de los arts. 2 a 8 de ese decreto. La tarifa vigente puede depender de la fecha y del tipo de rendimiento | Confirmar con un contador o con la entidad antes de usar el rendimiento neto para decidir |
| **GMF (4 × 1.000)** (`gmf_rate`) | `pendiente_verificar` | Tarifa del Estatuto Tributario, art. 872; hay exenciones (por ejemplo, una cuenta marcada) que dependen de cada persona | Confirmar si tu cuenta está marcada como exenta |
| **Tasa de referencia de CDT** (`cdt_reference_rate_ea`) | `sin_valor` | Cambia cada semana | Se actualiza sola con el promedio oficial a 360 días (estado `automatico`), salvo que tú registres una |
| **Inflación 12 meses** (`inflation_12m`) | `pendiente_verificar` | Cambia cada mes. Dato inicial: 6,62 % a noviembre de 2026 (DANE) | Regístrala cada mes en Renta fija → Datos y CSV |
| **Ganancia ocasional** (`capital_gains_tax_rate` = 15 %) | `pendiente_verificar` | Estatuto Tributario, art. 314 (Ley 2277 de 2022), para lo vendido después de 2 años. Coinciden varias fuentes secundarias, pero no se pudo abrir el texto oficial | Confirmar con un contador |
| **Retención de EE. UU. sobre dividendos** (`us_dividend_withholding` = 30 %) | `pendiente_verificar` | Es la tarifa general del [IRS](https://www.irs.gov/individuals/international-taxpayers/federal-income-tax-withholding-and-reporting-on-other-kinds-of-us-source-income-paid-to-nonresident-aliens) para no residentes sin tratado. Falta confirmar en su lista que Colombia no tiene uno | Confirmar con la entidad donde inviertas |
| **Impuesto al vender criptoactivos** | sin valor | No se confirmó en una fuente oficial si aplica como ganancia ocasional tras 2 años. La guía dice «Sin contar» y no estima una cifra | Confirmar con un contador |
| **Comisión en el laboratorio** (`lab_commission` = 0,1 %) | sugerido | Es un supuesto para simular, no la tarifa de una plataforma | Ajustarla a la de tu plataforma en Ajustes → Parámetros |
| **Retención en fondos** (`withholding_rate_fund` = 7 %) | `pendiente_verificar` | Depende del origen del rendimiento | Confirmar con la fiduciaria |

## Por verificar al programar su adaptador

No se usan todavía. Antes de escribir cada adaptador se revisarán términos, límites, formato y disponibilidad desde Frankfurt, y se agregarán aquí con fecha.

| Proveedor | Fase | Para qué |
|---|---|---|
| Ninguno por ahora | — | — |

## Descartado por ahora

| Proveedor | Motivo |
|---|---|
| **Banco de la República** (servicio de series) | Su sitio bloquea las consultas automáticas. No se intenta evadir ese bloqueo: la tasa de política y la DTF se cargan a mano o por CSV |
| **DANE** (IPC) | Publica boletines en PDF y Excel, sin un servicio estable de consulta. La inflación se registra a mano o por CSV una vez al mes |
| **Twelve Data** | Era la opción prevista, pero su [plan gratuito](https://twelvedata.com/pricing) es solo para pruebas internas: no permite mostrar los datos en una app. El plan que lo permite cuesta USD 99 al mes |
| **Tiingo** | Su plan gratuito prohíbe guardar los datos o los resultados calculados con ellos, y la app necesita guardarlos |
| **Páginas de los bancos** | No se extraen tasas de sitios web (sus términos no lo permiten). Las ofertas las registras tú |
