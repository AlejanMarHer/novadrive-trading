# Instalación local

Requisitos: Python 3.13, Node.js 22.6 o superior, PostgreSQL 16 (local o en Docker).

## 1. Base de datos local

Con Docker:

```bash
docker run -d --name iia-pg -e POSTGRES_PASSWORD=postgres-local -p 5432:5432 postgres:16
```

## 2. Backend

```bash
cd backend
python -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
```

Pruebas (crean y borran su propia base `iia_pytest`, con los roles `anon`, `authenticated` y `app_api`):

```bash
TEST_ADMIN_DATABASE_URL=postgresql://postgres:postgres-local@127.0.0.1:5432/postgres pytest -q
```

Si no hay PostgreSQL, las pruebas que lo necesitan se saltan (en CI se exige con `REQUIRE_TEST_DB=1`).

### Correr la API en local

1. Crea una base y migra con el rol dueño:

```bash
psql postgresql://postgres:postgres-local@127.0.0.1:5432/postgres -c "CREATE DATABASE iia_dev"
```

```bash
MIGRATIONS_DATABASE_URL=postgresql://postgres:postgres-local@127.0.0.1:5432/iia_dev alembic upgrade head
```

2. Crea el rol de la API (con una clave tuya):

```bash
psql postgresql://postgres:postgres-local@127.0.0.1:5432/iia_dev -c "CREATE ROLE app_api LOGIN PASSWORD 'cambia-esta-clave'; GRANT app_backend TO app_api;"
```

3. Crea `backend/.env` a partir de `.env.example` con al menos `ENVIRONMENT=development`, `DATABASE_URL=postgresql://app_api:cambia-esta-clave@127.0.0.1:5432/iia_dev`, `SUPABASE_URL` de tu proyecto, `ALLOWED_EMAILS` con tu correo, `REQUIRE_MFA=true` y `FRONTEND_ORIGIN=http://localhost:3000`.

4. Arranca:

```bash
uvicorn app.main:app --reload --port 8000
```

`http://localhost:8000/health` debe responder `{"status":"ok"}`. La documentación interactiva está en `/docs` (solo fuera de producción).

## 3. Frontend

```bash
cd frontend
npm ci
```

Crea `frontend/.env.local` con `NEXT_PUBLIC_API_URL=http://localhost:8000`, `NEXT_PUBLIC_SUPABASE_URL` y `NEXT_PUBLIC_SUPABASE_ANON_KEY` de tu proyecto de Supabase.

```bash
npm run dev
```

Abre `http://localhost:3000`. Para iniciar sesión necesitas un usuario creado en tu proyecto de Supabase (ver docs/despliegue.md, paso 1).

Comprobaciones:

```bash
npm run typecheck && npm test && npm run build
```
