# Despliegue (Supabase + Vercel)

Estado actual y cómo rehacerlo. Ningún secreto va en el repositorio ni en un chat: solo en el panel de cada servicio.

## Qué está desplegado

| Pieza | Dónde | URL |
|---|---|---|
| Frontend (Next.js) | Vercel, proyecto `investment-intelligence-ai`, carpeta `frontend` | https://investment-intelligence-ai.vercel.app |
| API (FastAPI) | Vercel, proyecto `investment-intelligence-api`, carpeta `backend`, región Estocolmo (`arn1`) | https://investment-intelligence-api-rose.vercel.app (`/health`) |
| Base de datos y acceso | Supabase, proyecto `TradingBot` (eu-north-1) | — |

Ambos proyectos de Vercel despliegan solos con cada push a `main`. Las vistas previas están desactivadas y protegidas.

## 1. Supabase (acceso)

1. **Authentication → Sign In / Providers → Email**: desactiva *Allow new users to sign up*.
2. **Authentication → Users → Add user**: crea tu usuario con el correo autorizado y una contraseña larga (marca *Auto confirm*).
3. **Authentication → Multi-Factor**: deja activado **TOTP**. La app te pide registrarlo la primera vez.
4. **Authentication → URL Configuration**: *Site URL* = `https://investment-intelligence-ai.vercel.app`.
5. La API valida los tokens con las claves públicas (JWKS, ES256) de `https://<ref>.supabase.co/auth/v1/.well-known/jwks.json`.
6. Recomendado: **Project Settings → Data API**: desactívala. La app no la usa; aun activa, `anon` y `authenticated` no tienen permisos.

## 2. Migraciones

Alembic es la única fuente del esquema. Dos formas:

- **Desde tu computador**, con el usuario dueño y el *Session pooler* (puerto 5432):
  ```bash
  cd backend && MIGRATIONS_DATABASE_URL='postgresql://postgres.<ref>:<clave-db>@aws-0-<region>.pooler.supabase.com:5432/postgres' alembic upgrade head
  ```
- **Sin conexión directa**: genera el SQL y pégalo en el SQL Editor de Supabase (es el mismo esquema; las pruebas lo verifican):
  ```bash
  cd backend && MIGRATIONS_DATABASE_URL=postgresql://x@localhost/x alembic upgrade <actual>:head --sql
  ```

El rol de la API (`app_api`, con clave propia, nunca la del usuario postgres) se crea una sola vez:

```sql
CREATE ROLE app_api LOGIN PASSWORD '<clave-larga-nueva>';
GRANT app_backend TO app_api;
ALTER ROLE app_api SET statement_timeout = '15s';
```

Comprobación de RLS (todas deben decir `true`):

```sql
SELECT relname, relrowsecurity FROM pg_class
WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' ORDER BY 1;
```

## 3. API en Vercel

Proyecto con *Root Directory* `backend`, sin framework (lo define `backend/vercel.json`). Variables de producción:

| Variable | Valor |
|---|---|
| `ENVIRONMENT` | `production` |
| `DATABASE_URL` | *Transaction pooler* (6543) con `app_api.<ref>` — sensible |
| `SUPABASE_URL` | `https://<ref>.supabase.co` |
| `ALLOWED_EMAILS` | tu correo — sensible |
| `REQUIRE_MFA` | `true` |
| `FRONTEND_ORIGIN` | `https://investment-intelligence-ai.vercel.app` |
| `CRON_SECRET` | valor aleatorio largo — sensible. Autoriza las tareas automáticas |
| `BACKUP_ENCRYPTION_KEY` | 32 bytes en base64. **Guárdala también en tu gestor de contraseñas** |
| `BLOB_READ_WRITE_TOKEN` | la crea Vercel al conectar el almacén Blob **privado** |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | opcionales — sensibles. Pasos en Ajustes → Telegram |
| `ALPHA_VANTAGE_API_KEY` | sensible. Precios de ETF y acciones. Clave gratuita en [alphavantage.co/support](https://www.alphavantage.co/support/#api-key) |
| `COINGECKO_API_KEY` | opcional — sensible. Clave Demo gratuita de CoinGecko, segunda fuente del laboratorio. Sin ella se consulta igual, con un límite más bajo |
| `SEC_EDGAR_USER_AGENT` | opcional — sensible. Un nombre y un correo de contacto tuyos: la SEC lo exige y lo recibe en cada consulta. Solo hace falta para seguir acciones |
| `GEMINI_API_KEY` | opcional — sensible. De un proyecto de Google **con facturación activa** y límite de gasto. Luego se activa en Ajustes |

Después de cambiar una variable hay que volver a desplegar (*Deployments → ⋯ → Redeploy*).

Si la configuración es insegura (sin MFA, sin correo, origen localhost), la API no arranca y el registro de Vercel dice por qué. `/docs` y `/openapi.json` están apagados en producción.

## 4. Frontend en Vercel

Proyecto con *Root Directory* `frontend`, Node 22. Variables: `NEXT_PUBLIC_API_URL` (URL de la API), `NEXT_PUBLIC_SUPABASE_URL` y `NEXT_PUBLIC_SUPABASE_ANON_KEY` (clave *publishable*, pública por diseño). La política CSP solo permite conectarse a esas dos direcciones.

## 5. Verificación

1. `GET /health` de la API → `{"status":"ok"}`. `GET /api/v1/me` sin token → 401.
2. Entra al frontend, inicia sesión y registra el TOTP.
3. Completa el diagnóstico. En Ajustes, registra la tasa de referencia de CDT con su fuente y fecha.
4. Con otra cuenta o sin MFA, la API responde 403.

5. Ajustes → Estado del sistema: «Tareas automáticas: Funcionando». Ajustes → Fuentes: cada una con su fecha.
6. Ajustes → Copias → *Hacer una copia ahora*: debe decir «Copia creada y comprobada».

## Restaurar una copia

Solo sobre una base **vacía y recién migrada** (nunca encima de la actual; la herramienta se niega si ya hay datos):

```bash
cd backend && MIGRATIONS_DATABASE_URL='<base nueva>' alembic upgrade head
```

```bash
cd backend && BACKUP_ENCRYPTION_KEY='<tu clave>' MIGRATIONS_DATABASE_URL='<base nueva>' python -m app.tools.restore_backup copia.iia
```

El archivo se descarga en Ajustes → Copias (o en Vercel → Storage). Después, apunta `DATABASE_URL` a la base nueva.

## Operación

- **Supabase pausado:** si no usas la app por una semana, reanuda el proyecto desde el panel.
- **Nuevas migraciones:** aplícalas (paso 2) antes de hacer push del código que las necesita.
- **Alternativa:** `render.yaml` describe cómo correr la API en Render si algún día se prefiere (ADR 0008).
