"""Autenticación: valida el JWT de Supabase Auth, la allowlist y el nivel MFA (aal2).

El frontend nunca habla con la base de datos: todas las peticiones pasan por aquí.
"""
from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, Request, status

from app.core.config import Settings, get_settings

log = logging.getLogger(__name__)

ASYMMETRIC_ALGS = ["ES256", "RS256", "EdDSA"]


@dataclass(frozen=True)
class CurrentUser:
    id: uuid.UUID
    email: str
    aal: str


class AuthError(HTTPException):
    def __init__(self, code: str, message: str, http_status: int = status.HTTP_401_UNAUTHORIZED):
        super().__init__(status_code=http_status, detail={"code": code, "message": message})


@lru_cache
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, cache_keys=True, lifespan=3600, timeout=10)


@lru_cache
def _inline_jwks(raw: str) -> jwt.PyJWKSet:
    return jwt.PyJWKSet.from_dict(json.loads(raw))


def _signing_key(token: str, settings: Settings):
    header = jwt.get_unverified_header(token)
    alg = header.get("alg")
    if alg == "HS256":
        if not settings.supabase_jwt_secret:
            raise AuthError("invalid_token", "Algoritmo de firma no admitido")
        return settings.supabase_jwt_secret, ["HS256"]
    if alg not in ASYMMETRIC_ALGS:
        raise AuthError("invalid_token", "Algoritmo de firma no admitido")
    kid = header.get("kid")
    if settings.supabase_jwks_json:
        keyset = _inline_jwks(settings.supabase_jwks_json)
        for k in keyset.keys:
            if k.key_id == kid:
                return k.key, [alg]
        raise AuthError("invalid_token", "Clave de firma desconocida")
    url = settings.effective_jwks_url
    if not url:
        raise AuthError("auth_not_configured", "Autenticación no configurada", status.HTTP_503_SERVICE_UNAVAILABLE)
    try:
        return _jwks_client(url).get_signing_key_from_jwt(token).key, [alg]
    except jwt.PyJWKClientError as exc:
        log.warning("No se pudo obtener la clave de firma: %s", type(exc).__name__)
        raise AuthError("invalid_token", "No se pudo verificar la firma") from exc


def verify_token(token: str, settings: Settings) -> CurrentUser:
    try:
        key, algs = _signing_key(token, settings)
        options = {"require": ["exp", "sub", "aud"]}
        claims = jwt.decode(
            token,
            key=key,
            algorithms=algs,
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer or None,
            options=options,
            leeway=10,
        )
    except AuthError:
        raise
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("token_expired", "La sesión expiró. Vuelve a entrar.") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthError("invalid_token", "Token inválido") from exc

    email = str(claims.get("email") or "").strip().lower()
    if not email or email not in settings.allowed_email_set:
        # No revelamos qué correos están permitidos.
        raise AuthError("not_allowed", "Esta cuenta no tiene acceso a la aplicación", status.HTTP_403_FORBIDDEN)
    try:
        user_id = uuid.UUID(str(claims["sub"]))
    except ValueError as exc:
        raise AuthError("invalid_token", "Token inválido") from exc
    aal = str(claims.get("aal") or "aal1")
    if settings.require_mfa and aal != "aal2":
        raise AuthError(
            "mfa_required",
            "Debes completar la verificación en dos pasos (código de tu app autenticadora).",
            status.HTTP_403_FORBIDDEN,
        )
    return CurrentUser(id=user_id, email=email, aal=aal)


def get_current_user(request: Request, settings: Settings = Depends(get_settings)) -> CurrentUser:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise AuthError("missing_token", "Debes iniciar sesión")
    return verify_token(token.strip(), settings)
