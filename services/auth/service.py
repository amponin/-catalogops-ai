"""Local authentication, roles and service-layer permissions."""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import secrets

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from services.audit.repository import record_event
from services.db.models import User, utcnow

logger = logging.getLogger(__name__)

ROLES = ("OPERATOR", "REVIEWER", "ADMIN")

ROLE_LABELS = {
    "OPERATOR": "Operator",
    "REVIEWER": "Reviewer / lead",
    "ADMIN": "Administrator",
}

_OPERATOR_PERMISSIONS = frozenset(
    {
        "case.view",
        "case.edit",
        "case.transition",
        "case.analyze",
        "proposal.decide_safe",
        "proposal.decide_review",
        "draft.generate",
        "knowledge.view",
        "knowledge.edit",
        "metrics.view",
        "skill.propose",
    }
)
_REVIEWER_PERMISSIONS = _OPERATOR_PERMISSIONS | frozenset(
    {
        "proposal.decide_restricted",
        "skill.approve",
        "skill.reject",
    }
)
_ADMIN_PERMISSIONS = _REVIEWER_PERMISSIONS | frozenset({"user.manage"})

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "OPERATOR": _OPERATOR_PERMISSIONS,
    "REVIEWER": _REVIEWER_PERMISSIONS,
    "ADMIN": _ADMIN_PERMISSIONS,
}

RISK_PERMISSIONS = {
    "safe": "proposal.decide_safe",
    "review": "proposal.decide_review",
    "restricted": "proposal.decide_restricted",
}

_PASSWORD_SCHEME = "scrypt"
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 64


class AuthError(ValueError):
    """Raised when authentication or user management input is invalid."""


class PermissionDenied(AuthError):
    """Raised when an authenticated user lacks a required permission."""


def normalize_email(email: str) -> str:
    """Normalize and lightly validate an email address."""
    normalized = email.strip().lower()
    if normalized.count("@") != 1:
        raise AuthError("Enter a valid email address")
    local, domain = normalized.split("@")
    if not local or "." not in domain or domain.startswith("."):
        raise AuthError("Enter a valid email address")
    return normalized


def validate_password(password: str) -> None:
    """Enforce a minimal password policy."""
    if len(password) < 8:
        raise AuthError("Password must be at least 8 characters")
    if len(password) > 256:
        raise AuthError("Password must be at most 256 characters")


def hash_password(password: str) -> str:
    """Hash a password with scrypt and return a portable encoded string."""
    validate_password(password)
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return "$".join(
        [
            _PASSWORD_SCHEME,
            str(_SCRYPT_N),
            str(_SCRYPT_R),
            str(_SCRYPT_P),
            _encoded(salt),
            _encoded(digest),
        ]
    )


def verify_password(password: str, encoded: str) -> bool:
    """Compare a password against an encoded scrypt hash."""
    try:
        scheme, n, r, p, salt_text, digest_text = encoded.split("$")
        if scheme != _PASSWORD_SCHEME:
            return False
        salt = _decoded(salt_text)
        expected = _decoded(digest_text)
        candidate = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(candidate, expected)


def can(user: User | None, permission: str) -> bool:
    """Return whether an active user has a permission."""
    if user is None or not user.is_active:
        return False
    return permission in ROLE_PERMISSIONS.get(user.role, frozenset())


def require_permission(user: User | None, permission: str) -> None:
    """Raise when an active user lacks a permission."""
    if user is None or not user.is_active:
        raise PermissionDenied("An active user is required")
    if not can(user, permission):
        raise PermissionDenied(
            f"Role {user.role} cannot perform {permission}"
        )


def permission_for_risk(risk: str) -> str | None:
    """Return the approval permission needed for an enforced risk tier."""
    return RISK_PERMISSIONS.get(risk)


def count_users(session: Session) -> int:
    """Return the number of local users."""
    return int(session.scalar(select(func.count()).select_from(User)) or 0)


def get_user(session: Session, user_id: int) -> User | None:
    """Load a user by primary key."""
    return session.get(User, user_id)


def create_user(
    session: Session,
    *,
    email: str,
    display_name: str,
    password: str,
    role: str = "OPERATOR",
    actor: User | None = None,
) -> User:
    """Create a user. The first account must be an administrator."""
    role = role.strip().upper()
    if role not in ROLES:
        raise AuthError(f"Unknown role: {role}")

    if actor is None:
        if count_users(session) > 0:
            raise PermissionDenied(
                "Only an administrator can create additional users"
            )
        if role != "ADMIN":
            raise AuthError("The first user must be an administrator")
    else:
        require_permission(actor, "user.manage")

    normalized_email = normalize_email(email)
    name = display_name.strip()
    if not name:
        raise AuthError("Display name is required")

    existing = session.scalar(
        select(User).where(User.email == normalized_email)
    )
    if existing is not None:
        raise AuthError("A user with this email already exists")

    user = User(
        email=normalized_email,
        display_name=name,
        password_hash=hash_password(password),
        role=role,
        is_active=True,
    )
    session.add(user)
    session.flush()

    record_event(
        session,
        event_type="auth.user_created",
        actor_type="human" if actor is not None else "system",
        actor_id=actor.email if actor is not None else "bootstrap",
        payload={
            "user_id": user.id,
            "email": user.email,
            "role": user.role,
        },
    )
    return user


def authenticate(
    session: Session,
    *,
    email: str,
    password: str,
) -> User | None:
    """Authenticate an active user and record a successful login."""
    try:
        normalized_email = normalize_email(email)
    except AuthError:
        return None

    user = session.scalar(
        select(User).where(User.email == normalized_email)
    )
    if user is None or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None

    user.last_login_at = utcnow()
    record_event(
        session,
        event_type="auth.login",
        actor_type="human",
        actor_id=user.email,
        payload={"user_id": user.id, "role": user.role},
    )
    session.flush()
    return user


def list_users(session: Session, *, actor: User) -> list[User]:
    """List all users. Administrator only."""
    require_permission(actor, "user.manage")
    return list(session.scalars(select(User).order_by(User.id)))


def update_user_role(
    session: Session,
    *,
    user_id: int,
    role: str,
    actor: User,
) -> User:
    """Change a user's role while protecting the last administrator."""
    require_permission(actor, "user.manage")
    role = role.strip().upper()
    if role not in ROLES:
        raise AuthError(f"Unknown role: {role}")

    target = _require_user(session, user_id)
    if target.role == role:
        return target
    if (
        target.role == "ADMIN"
        and role != "ADMIN"
        and _active_admin_count(session) <= 1
    ):
        raise AuthError("Cannot demote the last active administrator")

    previous_role = target.role
    target.role = role
    record_event(
        session,
        event_type="auth.role_changed",
        actor_type="human",
        actor_id=actor.email,
        payload={
            "user_id": target.id,
            "email": target.email,
            "from": previous_role,
            "to": role,
        },
    )
    session.flush()
    return target


def set_user_active(
    session: Session,
    *,
    user_id: int,
    is_active: bool,
    actor: User,
) -> User:
    """Activate or deactivate a user without allowing self-lockout."""
    require_permission(actor, "user.manage")
    target = _require_user(session, user_id)

    if not is_active and target.id == actor.id:
        raise AuthError("You cannot deactivate your own account")
    if (
        not is_active
        and target.role == "ADMIN"
        and _active_admin_count(session) <= 1
    ):
        raise AuthError("Cannot deactivate the last active administrator")

    if target.is_active == is_active:
        return target

    target.is_active = is_active
    record_event(
        session,
        event_type="auth.user_activated" if is_active else "auth.user_deactivated",
        actor_type="human",
        actor_id=actor.email,
        payload={"user_id": target.id, "email": target.email},
    )
    session.flush()
    return target


def reset_password(
    session: Session,
    *,
    user_id: int,
    password: str,
    actor: User,
) -> User:
    """Set a new password for a user. Administrator only."""
    require_permission(actor, "user.manage")
    target = _require_user(session, user_id)
    target.password_hash = hash_password(password)
    record_event(
        session,
        event_type="auth.password_reset",
        actor_type="human",
        actor_id=actor.email,
        payload={"user_id": target.id, "email": target.email},
    )
    session.flush()
    return target


def ensure_bootstrap_admin(session: Session) -> User | None:
    """Create the first admin from environment variables when configured."""
    if count_users(session) > 0:
        return None

    email = os.getenv("CATALOPS_BOOTSTRAP_ADMIN_EMAIL", "").strip()
    password = os.getenv("CATALOPS_BOOTSTRAP_ADMIN_PASSWORD", "")
    name = os.getenv(
        "CATALOPS_BOOTSTRAP_ADMIN_NAME",
        "Administrator",
    ).strip()
    if not email or not password:
        return None

    try:
        return create_user(
            session,
            email=email,
            display_name=name or "Administrator",
            password=password,
            role="ADMIN",
            actor=None,
        )
    except AuthError as exc:
        logger.warning("Bootstrap administrator was not created: %s", exc)
        return None


def _require_user(session: Session, user_id: int) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise AuthError("User not found")
    return user


def _active_admin_count(session: Session) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(User)
            .where(User.role == "ADMIN", User.is_active.is_(True))
        )
        or 0
    )


def _encoded(value: bytes) -> str:
    return base64.b64encode(value).decode("ascii")


def _decoded(value: str) -> bytes:
    return base64.b64decode(value.encode("ascii"), validate=True)
