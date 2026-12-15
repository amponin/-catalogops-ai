"""Local password recovery for locked-out users."""

import pytest
from sqlalchemy import select

from services.auth import AuthError, authenticate
from services.auth.recovery import reset_local_password
from services.db.models import AuditEvent


def test_reset_local_password_updates_login_and_audits(session, admin):
    old_hash = admin.password_hash

    reset_local_password(
        session,
        email="ADMIN@example.com ",
        password="new-admin-password",
    )

    assert admin.password_hash != old_hash
    assert authenticate(
        session,
        email=admin.email,
        password="admin-password",
    ) is None
    assert authenticate(
        session,
        email=admin.email,
        password="new-admin-password",
    ) == admin

    event = session.scalar(
        select(AuditEvent).where(
            AuditEvent.event_type == "auth.password_reset"
        )
    )
    assert event is not None
    assert event.actor_id == "local-recovery"
    assert event.payload_json["email"] == admin.email


def test_reset_local_password_rejects_unknown_user(session):
    with pytest.raises(AuthError, match="No user found"):
        reset_local_password(
            session,
            email="missing@example.com",
            password="new-password",
        )
