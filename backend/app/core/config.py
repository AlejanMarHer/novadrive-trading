"""Configuración de la aplicación, leída solo de variables de entorno.

Ningún secreto tiene valor por defecto. Ver `.env.example` en la raíz del repositorio.
"""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = Field(default="development", description="development | test | production")

    # Base de datos: el backend se conecta con un rol de privilegios mínimos (app_api → app_backend).
    database_url: str = ""
    # Solo para migraciones (rol dueño de las tablas). Nunca se usa en peticiones.
    migrations_database_url: str = ""

    # Supabase Auth. Se valida el JWT en cada petición.
    supabase_url: str = ""  # https://<ref>.supabase.co
    supabase_jwks_url: str = ""  # por defecto {supabase_url}/auth/v1/.well-known/jwks.json
    supabase_jwks_json: str = ""  # alternativa: claves públicas copiadas (JSON de un JWKS)
    supabase_jwt_secret: str = ""  # solo proyectos con secreto compartido (HS256) heredado
    jwt_audience: str = "authenticated"

    # Allowlist de un solo usuario (o pocos). Correos separados por comas.
    allowed_emails: str = ""
    require_mfa: bool = True

    # CORS: solo el dominio del frontend.
    frontend_origin: str = "http://localhost:3000"

    rate_limit_per_minute: int = 300

    # Tareas programadas: Vercel envía este secreto en cada llamada a /internal/tick.
    cron_secret: str = ""
    # Telegram (opcional): solo se envía a este chat.
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    # Copias de seguridad (opcional): 32 bytes en base64. Sin esta clave no se guarda ninguna copia.
    backup_encryption_key: str = ""

    # Precios de ETF y acciones (opcional). Sin clave, esa sección queda en espera y el resto funciona igual.
    alpha_vantage_api_key: str = ""
    # IA para «Explícamelo simple» (opcional). Debe ser de un proyecto con facturación. Sin clave se usan plantillas.
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    # Reportes de empresas (opcional). La SEC pide un nombre y un contacto; lo escribe la persona en el servidor.
    sec_edgar_user_agent: str = ""
    # CoinGecko (opcional): clave gratuita «Demo». Sin clave se usa el acceso público, con un cupo compartido por IP.
    coingecko_api_key: str = ""

    @field_validator("environment")
    @classmethod
    def _env(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in {"development", "test", "production"}:
            raise ValueError("ENVIRONMENT debe ser development, test o production")
        return v

    @property
    def allowed_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.allowed_emails.split(",") if e.strip()}

    @property
    def jwt_issuer(self) -> str:
        return f"{self.supabase_url.rstrip('/')}/auth/v1" if self.supabase_url else ""

    @property
    def effective_jwks_url(self) -> str:
        if self.supabase_jwks_url:
            return self.supabase_jwks_url
        return f"{self.jwt_issuer}/.well-known/jwks.json" if self.supabase_url else ""

    @property
    def app_url(self) -> str:
        """Dirección pública de la app, para los enlaces de los mensajes."""
        return self.frontend_origin.split(",")[0].strip().rstrip("/")

    @property
    def telegram_ready(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)

    def problems(self) -> list[str]:
        """Errores de configuración que impiden operar de forma segura."""
        out: list[str] = []
        if not self.database_url:
            out.append("Falta DATABASE_URL")
        if not self.allowed_email_set:
            out.append("Falta ALLOWED_EMAILS: nadie podría entrar")
        if not (self.supabase_jwks_json or self.supabase_jwt_secret or self.supabase_url):
            out.append("Falta SUPABASE_URL (o SUPABASE_JWKS_JSON / SUPABASE_JWT_SECRET)")
        if self.environment == "production":
            if not self.require_mfa:
                out.append("En producción REQUIRE_MFA debe ser true")
            if "localhost" in self.frontend_origin:
                out.append("En producción FRONTEND_ORIGIN no puede ser localhost")
            if not all(o.strip().startswith("https://") for o in self.frontend_origin.split(",") if o.strip()):
                out.append("En producción FRONTEND_ORIGIN debe empezar por https://")
            if self.cron_secret and len(self.cron_secret) < 16:
                out.append("CRON_SECRET es demasiado corto: usa un valor aleatorio largo")
        return out


@lru_cache
def get_settings() -> Settings:
    return Settings()
