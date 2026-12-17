from dataclasses import dataclass
from typing import Any

import structlog
from clerk_backend_api import AuthenticateRequestOptions, authenticate_request
from fastapi import HTTPException, Request, status

from app.core.config import get_settings

logger = structlog.get_logger(__name__)


@dataclass(slots=True)
class UserContext:
    id: str
    email: str | None = None
    full_name: str | None = None
    avatar_url: str | None = None


def _demo_user() -> UserContext:
    return UserContext(
        id="demo-user",
        email="demo@nexora.ai",
        full_name="Demo Candidate",
        avatar_url=None,
    )


def _verified_claims(request: Request) -> dict[str, Any]:
    settings = get_settings()
    secret_key = settings.clerk_secret_key
    jwt_key = settings.clerk_jwt_key
    if not secret_key and not jwt_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is not configured",
        )

    options = AuthenticateRequestOptions(
        secret_key=secret_key,
        # Prefer Clerk's JWKS-backed verification when a secret key is configured so key
        # rotation is handled by the SDK cache and refresh logic.
        jwt_key=None if secret_key else (jwt_key or None),
        audience=settings.clerk_audience or None,
        authorized_parties=settings.authorized_parties or None,
        accepts_token=["session_token"],
    )
    try:
        state = authenticate_request(request, options)
    except Exception as exc:
        logger.error("clerk_authentication_unavailable", error_type=type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service unavailable",
        ) from exc

    if not state.is_signed_in or not state.payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token")

    claims = state.payload
    expected_issuer = settings.clerk_jwt_issuer
    if not expected_issuer or claims.get("iss") != expected_issuer:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token")

    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token")
    return claims


async def get_current_user(
    request: Request,
) -> UserContext:
    settings = get_settings()

    has_token = bool(request.headers.get("authorization") or request.cookies.get("__session"))
    if not has_token:
        if settings.allow_anonymous_demo and settings.app_env in {"development", "test"}:
            return _demo_user()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")

    claims = _verified_claims(request)

    return UserContext(
        id=claims["sub"],
        email=claims.get("email") or claims.get("primary_email_address"),
        full_name=claims.get("name") or claims.get("full_name"),
        avatar_url=claims.get("picture") or claims.get("image_url"),
    )
