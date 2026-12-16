# Despliegue (Supabase + Render + Vercel)

Todo se hace desde tus cuentas. Ningún secreto se pega en el repositorio ni en un chat: solo en el panel de cada servicio.

## 1. Supabase

1. Crea un proyecto en la región **Central EU (Frankfurt)**. Guarda la contraseña de la base en tu gestor de contraseñas.
2. **Authentication → Sign In / Providers → Email**: desactiva *Allow new users to sign up*. Así nadie puede crearse una cuenta.
3. **Authentication → Users → Add user**: crea tu usuario con tu correo y una contraseña larga (marca *Auto confirm*).
4. **Authentication → Multi-Factor**: deja activado **TOTP**. La app te pedirá registrar el código (Google Authenticator, Authy, 1Password…) la primera vez que entres.
5. **Project Settings → JWT Keys / Signing keys**: usa claves asimétricas (ES256/RS256). La API las lee de `https://<ref>.supabase.co/auth/v1/.well-known/jwks.json`.
6. Recomendado: **Project Settings → Data API**: desactívala. La app no la usa, y aunque estuviera activa, las migraciones dejan a `anon` y `authenticated` sin permisos.

## 2. Migraciones (desde tu computador)

Con el usuario dueño y el *Session pooler* (puerto 5432, funciona con IPv4). Copia la cadena de **Connect → Session pooler**:

```bash
cd backend && MIGRATIONS_DATABASE_URL='postgresql://postgres.<ref>:<clave-db>@aws-0-<region>.pooler.supabase.com:5432/postgres' alembic upgrade head
```

Después, en **SQL Editor**, crea el rol de la API con una clave nueva y larga (no la del usuario postgres):

```sql
CREATE ROLE app_api LOGIN PASSWORD '<clave-larga-nueva>';
GRANT app_backend TO app_api;
```

Comprueba que RLS está activo en todas las tablas:

```sql
SELECT relname, relrowsecurity FROM pg_class
WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' ORDER BY 1;
```

Todas deben decir `true`.

## 3. Render (API)

1. **New → Blueprint** y elige este repositorio. Render lee `render.yaml` y crea `iia-api` en Frankfurt.
2. Llena las variables marcadas como secretas:
   - `DATABASE_URL`: *Transaction pooler* (puerto 6543) con el usuario `app_api.<ref>`: `postgresql://app_api.<ref>:<clave-app_api>@aws-0-<region>.pooler.supabase.com:6543/postgres`
   - `SUPABASE_URL`: `https://<ref>.supabase.co`
   - `ALLOWED_EMAILS`: tu correo
   - `FRONTEND_ORIGIN`: la URL de Vercel del paso 4 (puedes volver a cambiarla)
3. Al terminar, abre `https://<tu-api>.onrender.com/health`: debe decir `{"status":"ok"}`. Si la configuración es insegura (sin MFA, sin correo permitido, origen localhost), la API no arranca y el registro de Render dice por qué.

## 4. Vercel (frontend)

1. **Add New → Project**, importa el repositorio y en **Root Directory** pon `frontend`.
2. Variables de entorno: `NEXT_PUBLIC_API_URL` (URL de Render), `NEXT_PUBLIC_SUPABASE_URL` y `NEXT_PUBLIC_SUPABASE_ANON_KEY` (Supabase → Project Settings → API).
3. Despliega. Copia la URL final a `FRONTEND_ORIGIN` en Render.
4. En Supabase → **Authentication → URL Configuration**, pon la URL de Vercel como *Site URL*.

## 5. Verificación

1. Entra a la URL de Vercel, inicia sesión y registra el TOTP.
2. Completa el diagnóstico. En Ajustes, registra la tasa de referencia de CDT con su fuente y fecha.
3. Desde otra cuenta de Supabase o sin MFA, la API debe responder 403. Sin token, 401.
4. Con la clave pública: `curl 'https://<ref>.supabase.co/rest/v1/investor_profiles' -H 'apikey: <anon>'` no debe devolver datos (error de permisos o Data API desactivada).

## Operación

- **Primera carga lenta:** la API gratuita de Render se duerme; la app muestra «El servidor está despertando…».
- **Supabase pausado:** si no usas la app por una semana, reanuda el proyecto desde el panel.
- **Nuevas migraciones:** cada vez que cambie `backend/alembic/versions`, repite el paso 2 (solo `alembic upgrade head`) antes o justo después del despliegue.
