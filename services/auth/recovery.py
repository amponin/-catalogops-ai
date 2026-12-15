"""Local password recovery for a locked-out administrator.

This module is intentionally not imported by the Streamlit app. It is for
operators with filesystem access to the database, not an application feature.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from services.audit.repository import record_event
from services.auth.service import AuthError, hash_password, normalize_email
from services.db.models import User


def reset_local_password(
    session: Session,
    *,
    email: str,
    password: str,
) -> User:
    """Reset a local user's password and write an audit event."""
    normalized_email = normalize_email(email)
    user = session.scalar(
        select(User).where(User.email == normalized_email)
    )
    if user is None:
        raise AuthError(f"No user found for {normalized_email}")

    user.password_hash = hash_password(password)
    record_event(
        session,
        event_type="auth.password_reset",
        actor_type="system",
        actor_id="local-recovery",
        payload={"user_id": user.id, "email": user.email},
    )
    session.flush()
    return user
