"""
GuardNexa-safety - Bearer Token Authentication & Guardian Authorization
Provides HMAC-SHA256 signed session tokens and role/guardian access checks
using Python's standard library (zero external crypto dependencies).
"""
import os
import hmac
import json
import time
import base64
import hashlib
import logging
from typing import Dict, Any, Optional
from fastapi import Depends, HTTPException, Header

from .database import get_db_connection
from .audit_engine import verify_guardian_access

logger = logging.getLogger(__name__)

_DEFAULT_DEV_SECRET = "safegrid_dev_fallback_secret_change_in_prod"
TOKEN_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days


def _get_signing_secret() -> bytes:
    secret = os.getenv("JWT_SECRET_KEY", "").strip()
    if not secret:
        secret = _DEFAULT_DEV_SECRET
    return secret.encode("utf-8")


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + pad).encode("ascii"))


def create_access_token(user_id: str, role: str, full_name: str = "") -> str:
    """Issue a signed HS256 JWT-compatible bearer token."""
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user_id,
        "role": role,
        "name": full_name,
        "iat": now,
        "exp": now + TOKEN_TTL_SECONDS,
    }
    h_enc = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_enc = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_enc}.{p_enc}".encode("ascii")
    sig = hmac.new(_get_signing_secret(), signing_input, hashlib.sha256).digest()
    return f"{h_enc}.{p_enc}.{_b64url_encode(sig)}"


def verify_access_token(token: str) -> Dict[str, Any]:
    """Validate signature and expiration of a bearer token."""
    try:
        parts = token.strip().split(".")
        if len(parts) != 3:
            raise ValueError("Malformed token")
        h_enc, p_enc, s_enc = parts
        signing_input = f"{h_enc}.{p_enc}".encode("ascii")
        expected_sig = hmac.new(_get_signing_secret(), signing_input, hashlib.sha256).digest()
        actual_sig = _b64url_decode(s_enc)
        if not hmac.compare_digest(expected_sig, actual_sig):
            raise ValueError("Invalid signature")
        payload = json.loads(_b64url_decode(p_enc).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("Token expired")
        if not payload.get("sub"):
            raise ValueError("Missing subject")
        return payload
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"Invalid or expired session token: {exc}")


async def get_current_user_optional(
    authorization: Optional[str] = Header(default=None),
) -> Optional[Dict[str, Any]]:
    """Return decoded token payload when Authorization Bearer header is provided."""
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="Invalid Authorization header format")
    return verify_access_token(token)


async def require_authenticated_user(
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Enforce a valid Bearer token on protected routes."""
    if not authorization:
        raise HTTPException(status_code=401, detail="Authentication required. Please sign in with OTP.")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="Invalid Authorization header format")
    return verify_access_token(token)


def ensure_user_or_guardian_access(actor: Dict[str, Any], target_user_id: str) -> None:
    """
    Verify that the authenticated user is either the target user themselves,
    an ADMIN, or an approved PARENT/GUARDIAN linked to target_user_id.
    """
    actor_id = actor.get("sub", "")
    actor_role = str(actor.get("role", "")).upper()
    if actor_id == target_user_id or actor_role == "ADMIN":
        return
    if actor_role in ("PARENT", "GUARDIAN") and verify_guardian_access(actor_id, target_user_id):
        return
    raise HTTPException(
        status_code=403,
        detail="Forbidden: You do not have approved access to this user's safety data.",
    )
