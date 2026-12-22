# Arquitectura

## Vista general

```
 Navegador (celular o computador)
   │  1. Inicia sesión con correo + contraseña + código TOTP
   ▼
 Supabase Auth ──── emite JWT (aal2) ────┐
   ▲                                     │
   │ solo autenticación                  │ 2. Authorization: Bearer <JWT>
   │                                     ▼
 Frontend Next.js (Vercel) ─────────► API FastAPI (Vercel, Estocolmo)
   no llama a ningún proveedor           │ valida firma (JWKS), audiencia, emisor,
   financiero                            │ correo permitido y MFA en cada petición
                                         ▼
                              PostgreSQL de Supabase
                              rol app_api → app_backend (sin BYPASSRLS)
                              RLS activo en todas las tablas
                              anon/authenticated: sin ningún permiso

 GitHub Actions, cada 6 horas: ¿responden la página, la API y las tareas? (/health/tasks)
 Tareas: Vercel Schedules → /internal/tick → cola en Postgres → datos.gov.co, Telegram, copias
```

## Principios

1. **Decide la persona, no la app.** No hay endpoints de ejecución. La respuesta «No invertir todavía» es válida y frecuente.
2. **Nada inventado.** Cada tasa, tarifa o límite viene del usuario o de una fuente con fecha. Si falta un dato, la app lo dice y no hace la comparación (por ejemplo, sin tasa de referencia de CDT no clasifica una deuda como cara: muestra semáforo amarillo y pide el dato).
3. **Primero la base.** El motor sigue una cascada: fondo de emergencia → gastos grandes de los próximos 12 meses → deudas caras → recién ahí, capital invertible.
4. **Seguridad por capas.** MFA obligatorio, lista de un solo correo, JWT verificado en la API, rol de base de datos con privilegios mínimos, RLS con denegación por defecto, CORS a un solo origen, límite de peticiones, registros sin datos sensibles, auditoría de solo inserción.
5. **Alembic es la única fuente del esquema**, incluido el RLS y los permisos. Nada se crea a mano en el panel de Supabase salvo la contraseña del rol `app_api`.

## Backend (`backend/app`)

| Módulo | Qué hace |
|---|---|
| `core/` | Configuración por variables de entorno, verificación de JWT, conexión a BD, límite de peticiones, registros con datos ocultos |
| `quant/fixed_income.py` | Conversión de tasas (EA, nominal vencida y anticipada), tasa real, rendimiento neto con retención y GMF, costo de deuda |
| `quant/risk_profile.py` | Cuestionario de perfil de riesgo con puntaje por bandas y topes |
| `quant/diagnostics.py` | Motor del diagnóstico: flujo de caja, fondo de emergencia, regla de deudas, cascada, capital invertible, semáforo, propuesta por horizontes |
| `quant/portfolio.py` | Resumen del portafolio manual: total en COP, USD aparte, concentración por entidad frente a la cobertura de Fogafín, vencimientos |
| `content/*.yaml` | Textos en español sencillo, glosario, cuestionario y límites sugeridos, versionados con el código |
| `services/` | Casos de uso: diagnóstico, «¿Qué hago hoy?», perfil, parámetros, auditoría |
| `api/` | Rutas bajo `/api/v1`, todas con autenticación |
| `alembic/` | Migraciones: tablas, restricciones, semillas de parámetros con estado de verificación, RLS y permisos |

### Modelo de datos (Fase 1)

`investor_profiles`, `financial_diagnostics` (solo inserción: cada diagnóstico es una foto), `goals`, `debts`, `risk_questionnaire_responses`, `user_limits`, `learning_progress`, `portfolio_positions`, `decision_journal`, `app_parameters` (valor + unidad + fuente + URL + fecha + estado `verificado | pendiente_verificar | sugerido | sin_valor`), `audit_logs` (solo inserción).

## Frontend (`frontend/src`)

Next.js con App Router, todo del lado del cliente detrás de `AppShell`, que exige sesión con MFA. Páginas: Inicio («¿Qué hago hoy?»), Diagnóstico (asistente de 9 pasos con borrador local), Portafolio (posiciones y diario de decisiones), Renta fija (comparador, promedios, fondos, entidades, datos), Guía paso a paso, Alertas, Aprender (glosario) y Ajustes (perfil, límites, parámetros con fuente y fecha, seguridad, Telegram, fuentes, copias, estado del sistema). El aviso legal aparece en todas las páginas. Los términos técnicos tienen un «?» con la explicación del glosario.

La política de contenido (CSP) se arma en cada visita en `src/middleware.ts`: solo corren los scripts con el código de esa visita y solo se permite hablar con la propia app, la API y Supabase (ADR 0015). Las demás cabeceras están en `next.config.mjs`. `src/lib/idle.ts` cierra la sesión por falta de uso.

## Fases

- **Fase 2 (hecha)**: conectores de datos.gov.co en `app/providers`, renta fija y señales de fraude en `app/quant`, guía de 10 pasos (`guide_service` + `content/guides.yaml`), alertas y Telegram, copias cifradas y tareas por `/api/v1/internal/tick` con la cola `job_queue` (ADR 0009).
- **Fase 3 (hecha)**:
  - Precios con `providers/alphavantage.py` y cuentas de empresas con `providers/edgar.py`; el cupo diario se reserva en `api_usage` antes de consultar (`usage_service`).
  - Medidas en pesos con historia semanal (`quant/etf.py`) y puntuación por criterios (`quant/scoring.py`). Decisiones en la ADR 0010.
  - Guía de 10 pasos para ETF amplios dentro del mismo `guide_service`.
  - «Explícamelo simple»: `explain_service` arma los datos, `ai/gemini.py` redacta y `ai/validator.py` descarta cualquier texto con cifras que no salgan del motor (ADR 0011).
  - Ruta de aprendizaje: `content/lessons.yaml` + `education/lessons.py`.
  - Tablas nuevas: `assets`, `price_history`, `evaluations`, `fundamentals`, `api_usage`, `ai_explanations`.
- **Fase 4 (hecha)**:
  - Datos con `providers/binance.py` (velas públicas, sin clave) y `providers/coingecko.py` (segunda fuente); `lab_data` sincroniza, comprueba y limpia (ADR 0012).
  - Motor propio en `app/quant`: `indicators.py`, `strategies.py`, `backtest.py` (walk-forward) y `crypto.py` (historia en pesos para la guía).
  - `lab_service` emite señales, sigue su resultado y corre las pruebas; `practice_service` lleva la práctica y los bloqueos; `lab_view` arma las pantallas. Decisiones en la ADR 0013.
  - Tablas nuevas: `candles`, `market_quotes`, `signals`, `backtest_results`, `practice_positions`. En `signals` el rol de la app solo puede actualizar el resultado.
  - Pantalla `/laboratorio`, a la que se llega desde Explorar.
- **Fase 5 (hecha)**:
  - `health_service` revisa tareas, fuentes, copias, espacio y Telegram; alimenta Ajustes, las alertas y `/health/tasks` (ADR 0014).
  - `backup_service.rehearse` ensaya la restauración en tablas temporales; el resultado queda en `backup_files`.
  - `core/safety.py`: cabeceras de la API, tamaño máximo de las peticiones y errores inesperados sin datos.
  - `.github/workflows/vigilancia.yml`: vigilante externo y revisión semanal de librerías.
  - Revisión completa en [seguridad.md](seguridad.md); reparación y restauración en [operacion.md](operacion.md).
