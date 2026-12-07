"""Argon2id hashing, HS256 JWTs, and role-aware authentication dependencies."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User
from app.schemas import UserRole

_password_hash = PasswordHash.recommended()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")

_BEARER = "Bearer"
_INVALID_CREDENTIALS = "Could not validate credentials"
_VALID_ROLES = {role.value for role in UserRole}


def hash_password(password: str) -> str:
    """Return an Argon2id hash with a fresh random salt."""
    return _password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Check a plaintext password against a stored Argon2id hash."""
    try:
        return _password_hash.verify(plain_password, hashed_password)
    except PwdlibError:
        return False


def create_access_token(
    subject: int | str | Mapping[str, Any] | None = None,
    role: UserRole | str | None = None,
    *,
    expires_delta: timedelta | None = None,
    user_id: int | str | None = None,
    data: Mapping[str, Any] | None = None,
) -> str:
    """Sign an access token carrying ``sub``, ``role``, ``iat``, and ``exp``.

    ``user_id`` and ``data`` are accepted as convenience aliases so callers can
    pass either a subject/role pair or a pre-built claims mapping.
    """
    claims: Mapping[str, Any] | None = None
    if data is not None:
        claims = data
    elif isinstance(subject, Mapping):
        claims = subject

    if user_id is not None:
        raw_subject: Any = user_id
    elif claims is not None:
        raw_subject = claims.get("sub")
    else:
        raw_subject = subject

    if role is not None:
        raw_role: Any = role
    elif claims is not None:
        raw_role = claims.get("role")
    else:
        raw_role = None

    if raw_subject is None:
        raise ValueError("A token subject is required.")
    if raw_role is None:
        raise ValueError("A token role is required.")

    issued_at = datetime.now(UTC)
    expires_at = issued_at + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.access_token_expire_minutes)
    )
    payload = {
        "sub": str(raw_subject),
        "role": raw_role.value if isinstance(raw_role, UserRole) else str(raw_role),
        "iat": issued_at,
        "exp": expires_at,
    }
    return jwt.encode(
        payload,
        settings.secret_key.get_secret_value(),
        algorithm=settings.algorithm,
    )


def verify_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a bearer token, propagating ``jwt.PyJWTError``."""
    return jwt.decode(
        token,
        settings.secret_key.get_secret_value(),
        algorithms=[settings.algorithm],
    )


def _unauthorized() -> HTTPException:
    """Build a Problem-Details-compatible 401 with a Bearer challenge."""
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=_INVALID_CREDENTIALS,
        headers={"WWW-Authenticate": _BEARER},
    )


def get_current_user(
    db: Annotated[Session, Depends(get_db)],
    token: Annotated[str, Depends(oauth2_scheme)],
) -> User:
    """Resolve the authenticated user from a validated JWT subject."""
    try:
        payload = verify_access_token(token)
        raw_subject = payload.get("sub")
        user_id = int(raw_subject) if raw_subject is not None else None
        role = payload.get("role")
    except (jwt.PyJWTError, TypeError, ValueError) as exc:
        raise _unauthorized() from exc

    if user_id is None or role not in _VALID_ROLES:
        raise _unauthorized()

    user = db.get(User, user_id)
    if user is None:
        raise _unauthorized()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_agent(current_user: CurrentUser) -> User:
    """Allow only agents to proceed."""
    if current_user.role != UserRole.AGENT.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Agent role required for this operation.",
        )
    return current_user


AgentUser = Annotated[User, Depends(require_agent)]
