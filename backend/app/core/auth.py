import os
from dataclasses import dataclass
from typing import Optional

from fastapi import Header, HTTPException, Query

from app.core.rbac import DEFAULT_ROLE, normalize_role
from app.database.chat_history_db import get_user_role


@dataclass(frozen=True)
class UserContext:
    email: str
    role: str
    is_demo_mode: bool


def is_auth_required() -> bool:
    return os.getenv("AUTH_REQUIRED", "false").strip().lower() in ("1", "true", "yes")


def is_demo_mode_enabled() -> bool:
    """Demo role switching is strictly disabled whenever AUTH_REQUIRED=true."""
    if is_auth_required():
        return False
    return os.getenv("DEMO_MODE", "true").strip().lower() in ("1", "true", "yes")


def _verify_clerk_bearer_token(token: str) -> tuple[str, Optional[str]]:
    """
    Verify a Clerk-issued JWT using PyJWT + JWKS or CLERK_JWT_KEY when configured.
    Returns (identity_email_or_sub, optional_role_claim).
    """
    try:
        import jwt  # type: ignore
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="Backend JWT verification requires PyJWT[crypto] to be installed.",
        ) from exc

    pem_key = os.getenv("CLERK_JWT_KEY")
    jwks_url = os.getenv("CLERK_JWKS_URL")
    issuer = os.getenv("CLERK_ISSUER")
    audience = os.getenv("CLERK_AUDIENCE")

    options = {"verify_aud": bool(audience)}
    kwargs = {"algorithms": ["RS256"], "options": options}
    if issuer:
        kwargs["issuer"] = issuer
    if audience:
        kwargs["audience"] = audience

    try:
        if pem_key:
            normalized_key = pem_key.replace("\\n", "\n")
            claims = jwt.decode(token, normalized_key, **kwargs)
        elif jwks_url:
            jwks_client = jwt.PyJWKClient(jwks_url)
            signing_key = jwks_client.get_signing_key_from_jwt(token)
            claims = jwt.decode(token, signing_key.key, **kwargs)
        else:
            raise HTTPException(
                status_code=503,
                detail="AUTH_REQUIRED is enabled, but neither CLERK_JWT_KEY nor CLERK_JWKS_URL is configured.",
            )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"Invalid authentication token: {exc}") from exc

    identity = claims.get("email") or claims.get("sub")
    if not identity or not isinstance(identity, str):
        raise HTTPException(status_code=401, detail="Authenticated token missing email/sub claim.")

    metadata = claims.get("public_metadata") or claims.get("metadata") or {}
    role_claim = claims.get("role") or (metadata.get("role") if isinstance(metadata, dict) else None)
    return identity, str(role_claim) if role_claim else None


def resolve_user_identity(
    authorization: Optional[str] = Header(default=None),
    user_email: Optional[str] = Query(default=None),
    fallback_email: Optional[str] = None,
) -> str:
    return resolve_user_context(
        authorization=authorization,
        user_email=user_email,
        fallback_email=fallback_email,
    ).email


def resolve_user_context(
    authorization: Optional[str] = None,
    user_email: Optional[str] = None,
    fallback_email: Optional[str] = None,
    demo_role: Optional[str] = None,
) -> UserContext:
    """Resolve authenticated identity and effective RBAC role."""
    auth_required = is_auth_required()
    demo_mode = is_demo_mode_enabled()
    has_verifier_config = bool(os.getenv("CLERK_JWT_KEY") or os.getenv("CLERK_JWKS_URL"))

    role_from_token: Optional[str] = None
    email: Optional[str] = None

    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise HTTPException(status_code=401, detail="Malformed Authorization header.")
        if auth_required or has_verifier_config:
            email, role_from_token = _verify_clerk_bearer_token(token.strip())

    if auth_required and not email:
        raise HTTPException(status_code=401, detail="Authentication required.")

    if not email:
        candidate = (fallback_email or user_email or "guest").strip()
        email = candidate or "guest"

    if demo_mode and demo_role:
        effective_role = normalize_role(demo_role)
    elif role_from_token:
        effective_role = normalize_role(role_from_token)
    else:
        effective_role = get_user_role(email) if email != "guest" else DEFAULT_ROLE

    return UserContext(email=email, role=effective_role, is_demo_mode=demo_mode)
