"""Role-based access: who may release money.

A signed token carries the role; the server checks the signature and the role on
every approval. The dashboard hiding a button is a courtesy, not the control.

  viewer   -> read only
  operator -> approve incentives up to OPERATOR_LIMIT_PAISE
  owner    -> approve anything the policy engine already allowed

The public demo lets a visitor pick a role (`demo_login`), so they can feel the
difference. With real Razorpay keys configured, that door is closed and tokens
must be signed with SALVAGE_AUTH_SECRET.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from enum import Enum

from fastapi import Header, HTTPException

from .config import settings

OPERATOR_LIMIT_PAISE = 15_000  # Rs 150
TOKEN_TTL_SECONDS = 3600


class Role(str, Enum):
    VIEWER = "viewer"
    OPERATOR = "operator"
    OWNER = "owner"


def _secret() -> bytes:
    secret = os.getenv("SALVAGE_AUTH_SECRET", "")
    if secret:
        return secret.encode()
    if settings.use_real_gateway:
        raise HTTPException(status_code=503, detail="SALVAGE_AUTH_SECRET is not configured")
    # Demo only: any visitor may pick any role, so this value protects nothing.
    return b"salvage-public-demo"


def _sign(body: str) -> str:
    return hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()


def issue(role: Role, now: float | None = None) -> str:
    claims = {"role": role.value, "exp": int((now or time.time()) + TOKEN_TTL_SECONDS)}
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode()
    return f"{body}.{_sign(body)}"


def demo_login(role: Role) -> str:
    if settings.use_real_gateway:
        raise HTTPException(status_code=403, detail="demo sign-in is off when real keys are configured")
    return issue(role)


def current_role(authorization: str = Header(default="")) -> Role:
    """FastAPI dependency. No token means viewer; a bad token is an error."""
    if not authorization:
        return Role.VIEWER
    body, _, sig = authorization.removeprefix("Bearer ").partition(".")
    # Compare bytes: compare_digest raises on non-ASCII text.
    if not hmac.compare_digest(sig.encode(), _sign(body).encode()):
        raise HTTPException(status_code=401, detail="invalid token")
    claims = json.loads(base64.urlsafe_b64decode(body))
    if claims["exp"] < time.time():
        raise HTTPException(status_code=401, detail="token expired")
    return Role(claims["role"])


def check_can_approve(role: Role, incentive_paise: int) -> None:
    if role == Role.VIEWER:
        raise HTTPException(status_code=403, detail="viewers cannot approve spending")
    if role == Role.OPERATOR and incentive_paise > OPERATOR_LIMIT_PAISE:
        raise HTTPException(
            status_code=403,
            detail=f"operators can approve up to Rs {OPERATOR_LIMIT_PAISE / 100:.0f}; ask an owner",
        )
